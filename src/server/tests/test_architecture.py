"""The dependency rules between the server packages (see
plans/server-vertical-slices/spec.md, S12), checked on the imports found in the
source of every file under `app/`."""

import ast
from collections.abc import Mapping
from pathlib import Path

import pytest

SERVER_ROOT = Path(__file__).resolve().parents[1]

ENTRY_POINT = "app.main"
# The packages whose modules hold the slices, and the module files that are not slices.
SLICE_ROOTS = (("app", "api", "features"), ("app", "mcp_server", "tools"))
NOT_A_SLICE = ("__init__", "router", "schemas")


def imported_names(source: str, module: str, is_package: bool) -> set[str]:
    """The absolute dotted names imported by `source`, the module `module`.
    `from a import b` yields `a.b`, whether `b` is a submodule or an attribute."""
    package = module.split(".") if is_package else module.split(".")[:-1]
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            prefix = base + (node.module.split(".") if node.module else [])
            names.update(".".join(prefix + [alias.name]) for alias in node.names)
    return names


def _is_in(name: str, package: str) -> bool:
    return name == package or name.startswith(f"{package}.")


def _slice_module(name: str) -> tuple[tuple[str, ...], str] | None:
    """The slice root and the REST or MCP module `name` belongs to, or None."""
    parts = tuple(name.split("."))
    for root in SLICE_ROOTS:
        if parts[: len(root)] == root and len(parts) > len(root):
            return root, parts[len(root)]
    return None


def _is_slice_file(module: str) -> bool:
    """Whether `module` is an endpoint or tool file."""
    owner = _slice_module(module)
    if owner is None:
        return False
    parts = module.split(".")
    return len(parts) > len(owner[0]) + 1 and parts[-1] not in NOT_A_SLICE


def _is_shared(module: str) -> bool:
    return _is_in(module, "app.api.shared") or _is_in(module, "app.mcp_server.shared")


def _is_slice_root(name: str) -> bool:
    """Whether `name` is the whole `features` or `tools` package."""
    return tuple(name.split(".")) in SLICE_ROOTS


def _is_schemas_file(module: str) -> bool:
    """Whether `module` is the `schemas` of a REST or MCP module."""
    return _slice_module(module) is not None and module.endswith(".schemas")


def broken_rules(module: str, name: str, slice_files: set[str]) -> list[str]:
    """The rules that `module` importing `name` breaks."""
    broken: list[str] = []
    if _is_in(module, "app.api") and _is_in(name, "app.mcp_server"):
        broken.append("api must not import mcp_server")
    if _is_in(module, "app.mcp_server") and _is_in(name, "app.api"):
        broken.append("mcp_server must not import api")
    if _is_in(module, "app.core") and (_is_in(name, "app.api") or _is_in(name, "app.mcp_server")):
        broken.append("core must not import api or mcp_server")
    source, target = _slice_module(module), _slice_module(name)
    # Importing the whole `features` or `tools` package reaches every module in it.
    whole_root = _is_slice_root(name)
    if _is_shared(module) and (target is not None or whole_root):
        broken.append("shared must not import features or tools")
    if _is_slice_file(module) and whole_root:
        broken.append("an endpoint or tool file must not import the whole features or tools package")
    if target is not None:
        if source is not None and source[0] == target[0] and source[1] != target[1]:
            broken.append("a module must not import another module's features or tools")
    if _is_slice_file(module):
        if any(_is_in(name, other) for other in slice_files if other != module):
            broken.append("an endpoint or tool file must not import another one")
    if _is_schemas_file(module) and any(_is_in(name, other) for other in slice_files):
        broken.append("schemas must not import an endpoint or tool file")
    return broken


def violations(files: Mapping[str, tuple[str, bool]]) -> list[str]:
    """Every forbidden import of `files`, a map of module name to its source and
    whether it is a package."""
    slice_files = {module for module, (_, is_package) in files.items() if not is_package and _is_slice_file(module)}
    found: list[str] = []
    for module, (source, is_package) in sorted(files.items()):
        names = imported_names(source, module, is_package)
        for name in sorted(names):
            found.extend(f"{module} imports {name}: {rule}" for rule in broken_rules(module, name, slice_files))
        both = all(any(_is_in(name, side) for name in names) for side in ("app.api", "app.mcp_server"))
        if both and module != ENTRY_POINT:
            found.append(f"{module} imports both app.api and app.mcp_server: only {ENTRY_POINT} may")
    return found


def app_files() -> dict[str, tuple[str, bool]]:
    files = {}
    for path in (SERVER_ROOT / "app").rglob("*.py"):
        parts = list(path.relative_to(SERVER_ROOT).with_suffix("").parts)
        is_package = parts[-1] == "__init__"
        if is_package:
            parts.pop()
        files[".".join(parts)] = (path.read_text(encoding="utf-8"), is_package)
    return files


def test_app_follows_the_dependency_rules() -> None:
    files = app_files()
    # Guard against passing because nothing, or no slice, was read.
    assert ENTRY_POINT in files
    assert any(_is_slice_file(module) for module in files)
    assert violations(files) == []


def test_every_file_is_in_core_api_or_mcp_server() -> None:
    packages = ("app.core", "app.api", "app.mcp_server")
    outside = [
        module
        for module in app_files()
        if module not in ("app", ENTRY_POINT) and not any(_is_in(module, package) for package in packages)
    ]
    assert outside == []


def test_imported_names_resolves_absolute_and_relative_imports() -> None:
    source = "import os\nfrom app.api import sample\nfrom . import sibling\nfrom ..shared.errors import ErrorResponse\n"
    assert imported_names(source, "app.api.features.health.health", False) == {
        "os",
        "app.api.sample",
        "app.api.features.health.sibling",
        "app.api.features.shared.errors.ErrorResponse",
    }
    assert imported_names("from . import a", "app.core", True) == {"app.core.a"}


def _check(module: str, source: str, **others: str) -> list[str]:
    files = {module: (source, False)}
    files.update({name.replace("__", "."): (text, False) for name, text in others.items()})
    return violations(files)


def test_mcp_server_importing_api_is_reported_with_file_and_import() -> None:
    assert _check("app.mcp_server.server", "from app.api.shared import errors") == [
        "app.mcp_server.server imports app.api.shared.errors: mcp_server must not import api"
    ]


def test_each_forbidden_direction_is_reported() -> None:
    assert _check("app.api.shared.errors", "import app.mcp_server.server")
    assert _check("app.core.db", "from app.api.shared import errors")
    assert _check("app.core.db", "from app import mcp_server")
    assert _check("app.api.shared.errors", "from app.api.features.health import health")
    assert _check("app.mcp_server.shared.deps", "from ..tools.ado import ado_fetch_backlog")
    assert _check("app.api.features.health.router", "from app.api.features.monte_carlo import schemas")
    assert _check("app.mcp_server.tools.ado.schemas", "from app.mcp_server.tools.release_plan import schemas")


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("app.api.shared.errors", "from app.api import features"),
        ("app.api.shared.errors", "import app.api.features"),
        ("app.mcp_server.shared.deps", "from .. import tools"),
        ("app.api.features.health.health", "from app.api import features"),
        ("app.mcp_server.tools.ado.ado_fetch_backlog", "import app.mcp_server.tools"),
    ],
)
def test_importing_the_whole_features_or_tools_package_is_reported(module: str, source: str) -> None:
    assert len(_check(module, source)) == 1


def test_schemas_importing_an_endpoint_file_is_reported() -> None:
    found = _check(
        "app.api.features.monte_carlo.schemas",
        "from .validate import FORM_FIELDS",
        app__api__features__monte_carlo__validate="",
    )
    assert found == [
        "app.api.features.monte_carlo.schemas imports app.api.features.monte_carlo.validate.FORM_FIELDS: "
        "schemas must not import an endpoint or tool file"
    ]


def test_a_slice_file_importing_another_one_is_reported() -> None:
    found = _check(
        "app.api.features.monte_carlo.simulate",
        "from app.api.features.monte_carlo.validate import FORM_FIELDS",
        app__api__features__monte_carlo__validate="",
    )
    assert found == [
        "app.api.features.monte_carlo.simulate imports app.api.features.monte_carlo.validate.FORM_FIELDS: "
        "an endpoint or tool file must not import another one"
    ]


def test_allowed_imports_are_accepted() -> None:
    router = "from app.api.features.monte_carlo import validate"
    assert _check("app.api.features.monte_carlo.router", router, app__api__features__monte_carlo__validate="") == []
    assert _check("app.api.features.monte_carlo.validate", "from .schemas import SimulationParams") == []
    assert _check("app.main", "from app.api.shared import errors\nfrom app.mcp_server import server") == []


def test_only_the_entry_point_may_import_both_sides() -> None:
    source = "from app.api.shared import errors\nfrom app.mcp_server import server"
    assert any("imports both" in line for line in _check("app.sample.module", source))
