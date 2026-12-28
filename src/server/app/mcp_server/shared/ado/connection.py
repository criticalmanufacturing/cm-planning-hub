"""The Azure DevOps connection the MCP tools build from a saved project and the
chosen scope."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class AdoConnection(BaseModel):
    """`{source, projectUrl, pat?, scopeType, scopePath}`; `ado_client` takes it
    (see `app.core.ado.http.AdoRequest`)."""

    model_config = ConfigDict(populate_by_name=True)

    source: Literal["onprem", "cloud"]
    project_url: str = Field(alias="projectUrl")
    pat: SecretStr | None = None
    scope_type: Literal["area", "iteration"] = Field(alias="scopeType")
    scope_path: str = Field(alias="scopePath")
