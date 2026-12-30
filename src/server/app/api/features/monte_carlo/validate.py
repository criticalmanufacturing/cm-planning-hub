"""`POST /api/validate`: check the Data Input form and turn the sprint
history (Excel upload or Azure DevOps items) into the sprint summary."""

import io
import json
import math
from collections.abc import Mapping
from datetime import datetime
from typing import Any

import pandas as pd
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from starlette.datastructures import UploadFile  # what request.form() yields; fastapi.UploadFile subclasses it

from app.api.features.monte_carlo.schemas import SimulationParams, SprintSummaryRecord
from app.api.shared.monte_carlo.errors import ERROR_RESPONSES, _errors
from app.api.shared.monte_carlo.summary import SUMMARY_COLUMNS
from app.api.shared.work_item_states import COMPLETED_STATES


VALID_TARGET_TYPES = {"Items Resolved", "Story Points"}
MAX_SIMULATIONS = 20000
SPRINT_HISTORY_ITEMS_FIELD = "sprint_history_items"
MANDATORY_COLUMNS = ("State", "Iteration Path", "Resolved Date", "Story Points")


ADO_HISTORY_INVALID = "The Azure DevOps sprint history is invalid."
ADO_HISTORY_EMPTY = "The Azure DevOps sprint history has no work items."


FORM_FIELDS = (
    "target_type",
    "target_value",
    "num_simulations",
    "exclude_latest_sprints",
    "sprint_start_date",
    "sprint_length",
    "team_capacity_factor",
)


# Largest non-file form field (Starlette's default is 1 MB): the Azure DevOps
# `sprint_history_items` JSON can hold up to 20000 work items. Matches the
# client's nginx upload limit.
MAX_FORM_PART_SIZE = 20 * 1024 * 1024


class DataValidationError(Exception):
    pass


class ValidateResponse(BaseModel):
    summary: list[SprintSummaryRecord]
    params: SimulationParams


async def validate(request: Request):
    """Multipart form: the Data Input fields (`target_type`, `target_value`,
    `num_simulations`, `skip_validation`, `exclude_latest_sprints`,
    `sprint_start_date`, `sprint_length`, `team_capacity_factor`) plus the
    data source: the `sprint_history_file` upload, or `sprint_history_items`
    (the `/api/ado/sprint-history` `workItems` as a JSON string), which, when
    non-blank, replaces the file. Returns the sprint summary and the params
    to send back to /api/simulate.

    Errors in the Azure DevOps items are reported together with the
    parameter errors; an unreadable Excel file is only reported once the
    parameters are valid.

    The form is read manually rather than through FastAPI `Form()` params so
    missing/blank fields and an empty file input produce the same error
    messages as the original form handling instead of FastAPI's own 422.
    """
    form = await request.form(max_part_size=MAX_FORM_PART_SIZE)
    file = form.get("sprint_history_file")
    if not isinstance(file, UploadFile):
        file = None
    fields = {key: value for key, value in form.items() if isinstance(value, str)}

    errors = validate_parameters(fields, file)

    df = None
    if has_sprint_history_items(fields):
        try:
            df = await run_in_threadpool(parse_sprint_history_items, fields[SPRINT_HISTORY_ITEMS_FIELD])
        except DataValidationError as exc:
            errors = [str(exc)] + errors
    elif not errors:
        try:
            df = await run_in_threadpool(parse_sprint_history, file.file)
        except DataValidationError as exc:
            errors = [str(exc)]

    if errors:
        return _errors(errors)

    exclude_latest_raw = fields.get("exclude_latest_sprints", "").strip()
    exclude_latest = int(exclude_latest_raw) if exclude_latest_raw else 0
    summary = build_sprint_summary(df, exclude_latest)

    params = {key: fields[key] for key in FORM_FIELDS if key in fields}
    params["skip_validation"] = "skip_validation" in form
    return {"summary": summary_to_records(summary), "params": params}


def register(router: APIRouter) -> None:
    """Add `POST /validate` to `router`."""
    router.post("/validate", response_model=ValidateResponse, responses=ERROR_RESPONSES)(validate)


def validate_parameters(form: Mapping[str, str], file) -> list[str]:
    """Validate the Data Input parameters per specs/data_validation.md.

    `form` is any mapping of the raw (string) form fields; `file` is the
    uploaded file object (anything with a `.filename`, e.g. a Starlette
    `UploadFile`) or None. The file is only required when the form has no
    Azure DevOps sprint history (see `has_sprint_history_items`).

    Excel *content* validation (worksheet/column checks) happens later in
    the pipeline (parse_sprint_history) since it requires
    actually reading the file; likewise for the Azure DevOps items
    (parse_sprint_history_items).
    """
    errors: list[str] = []

    if not has_sprint_history_items(form) and (file is None or file.filename == ""):
        errors.append("A Sprint History Excel file is required.")

    target_type = form.get("target_type", "")
    if target_type not in VALID_TARGET_TYPES:
        errors.append('Target Type must be either "Items Resolved" or "Story Points".')

    if _parse_positive_number(form.get("target_value")) is None:
        errors.append("Target Value must be a positive number.")

    num_simulations = _parse_positive_int(form.get("num_simulations"))
    if num_simulations is None:
        errors.append("Number of Simulations must be a positive whole number.")
    elif num_simulations > MAX_SIMULATIONS:
        errors.append(f"Number of Simulations must not exceed {MAX_SIMULATIONS}.")

    if not _is_valid_date(form.get("sprint_start_date", "")):
        errors.append("Sprint Start Date must be a valid date.")

    if _parse_positive_number(form.get("sprint_length")) is None:
        errors.append("Sprint Length must be a positive number.")

    exclude_latest = form.get("exclude_latest_sprints", "")
    if exclude_latest and _parse_non_negative_int(exclude_latest) is None:
        errors.append(
            "Exclude Latest Sprints from Sampling must be a non-negative whole number."
        )

    team_capacity_factor = form.get("team_capacity_factor", "")
    if team_capacity_factor and _parse_positive_number(team_capacity_factor) is None:
        errors.append("Team Capacity Factor must be a positive number.")

    return errors


def has_sprint_history_items(form: Mapping[str, str]) -> bool:
    """True when the form carries a non-blank `sprint_history_items` field,
    which then replaces the Excel upload as the data source."""
    raw = form.get(SPRINT_HISTORY_ITEMS_FIELD)
    return isinstance(raw, str) and bool(raw.strip())


def _parse_positive_number(raw) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _parse_positive_int(raw) -> int | None:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _parse_non_negative_int(raw) -> int | None:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _is_valid_date(raw: str) -> bool:
    if not raw:
        return False
    try:
        datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _buffer_upload(file_storage):
    """Copy a file-like upload into an in-memory, seekable BytesIO.

    pandas/openpyxl need a seekable stream; on Python < 3.11 the
    SpooledTemporaryFile behind a Starlette upload lacks `seekable()`.
    Anything without `read()` (e.g. a path) is passed through unchanged.
    """
    read = getattr(file_storage, "read", None)
    if read is None:
        return file_storage
    if hasattr(file_storage, "seek"):
        file_storage.seek(0)
    return io.BytesIO(read())


def parse_sprint_history(file_storage) -> pd.DataFrame:
    """Read and lightly clean the uploaded sprint history workbook.

    Raises DataValidationError (never a raw pandas exception) so the caller
    can always turn a bad upload into a user-facing error message.
    """
    try:
        df = pd.read_excel(_buffer_upload(file_storage), sheet_name=0)
    except Exception as exc:
        raise DataValidationError(f"Could not read Excel file: {exc}") from exc

    missing = [column for column in MANDATORY_COLUMNS if column not in df.columns]
    if missing:
        raise DataValidationError(
            f"Sprint history file is missing required column(s): {', '.join(missing)}"
        )

    df = df.copy()
    try:
        df["Story Points"] = df["Story Points"].fillna(0).astype(int)
    except (TypeError, ValueError) as exc:
        raise DataValidationError(
            f"Story Points column contains non-numeric values: {exc}"
        ) from exc

    return df


def parse_sprint_history_items(raw: str) -> pd.DataFrame:
    """Turn the Azure DevOps sprint history (the `/api/ado/sprint-history`
    `workItems`, as a JSON string) into the same DataFrame
    `parse_sprint_history` returns for an Excel extract.

    Each entry needs `state` and `iterationPath` strings, an ISO 8601
    `resolvedDate` (converted to tz-naive UTC) and a numeric or null
    `storyPoints` (null → 0, then truncated to int like the Excel path);
    other keys are ignored.

    Raises:
        DataValidationError: ADO_HISTORY_EMPTY for an empty list,
            ADO_HISTORY_INVALID for anything else that breaks those rules.
    """
    try:
        items = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise DataValidationError(ADO_HISTORY_INVALID) from exc
    if not isinstance(items, list):
        raise DataValidationError(ADO_HISTORY_INVALID)
    if not items:
        raise DataValidationError(ADO_HISTORY_EMPTY)
    if not all(_is_valid_history_item(item) for item in items):
        raise DataValidationError(ADO_HISTORY_INVALID)

    try:
        # Nanosecond resolution (pandas 3 defaults to microseconds) so dates
        # outside 1677-2262, such as ADO's 0001-01-01 "no date", are rejected.
        resolved = pd.to_datetime(
            [item["resolvedDate"].strip() for item in items], utc=True, format="ISO8601"
        ).as_unit("ns")
        story_points = pd.Series(
            [item["storyPoints"] for item in items], dtype="float64"
        ).fillna(0).astype(int)
    except (ValueError, TypeError, OverflowError) as exc:
        raise DataValidationError(ADO_HISTORY_INVALID) from exc
    if resolved.isna().any():
        raise DataValidationError(ADO_HISTORY_INVALID)

    return pd.DataFrame(
        {
            "State": [item["state"] for item in items],
            "Iteration Path": [item["iterationPath"] for item in items],
            "Resolved Date": resolved.tz_convert(None),
            "Story Points": story_points,
        }
    )


def _is_valid_history_item(item: Any) -> bool:
    """Field types of one sprint history entry (the date is parsed later).
    Strings must be UTF-8 encodable so the summary can be serialized."""
    if not isinstance(item, dict):
        return False
    texts = (item.get("state"), item.get("iterationPath"), item.get("resolvedDate"))
    if not all(isinstance(text, str) and _is_utf8(text) for text in texts):
        return False
    points = item.get("storyPoints", ...)
    if points is None:
        return True
    if isinstance(points, bool) or not isinstance(points, (int, float)):
        return False
    return isinstance(points, int) or math.isfinite(points)


def _is_utf8(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def build_sprint_summary(df: pd.DataFrame, exclude_latest: int) -> pd.DataFrame:
    """Total the completed work per sprint, named from "Iteration Path" (see
    `_sprint_name`)."""
    completed = df[df["State"].isin(COMPLETED_STATES)].copy()
    completed["Sprint"] = completed["Iteration Path"].apply(_sprint_name)

    grouped = completed.groupby("Sprint")
    summary = grouped["Story Points"].sum().reset_index()
    summary["Items Resolved"] = grouped.size().values
    summary["Last Resolved Date"] = grouped["Resolved Date"].max().values
    summary["Recency Rank"] = (
        summary["Last Resolved Date"].rank(ascending=False, method="min").astype(int)
    )
    summary["In Sampling Pool"] = summary["Recency Rank"] > exclude_latest

    return summary[list(SUMMARY_COLUMNS)]


def _sprint_name(iteration_path: object) -> str:
    """Iteration path without its project segment, which keeps sprints of
    different branches apart; a one-segment path stays whole."""
    return str(iteration_path).split("\\", 1)[-1]


def summary_to_records(summary: pd.DataFrame) -> list[dict]:
    """JSON-serializable rows (dates as ISO strings) for the confirm-page hidden field."""
    records = summary.to_dict(orient="records")
    for record in records:
        record["Last Resolved Date"] = pd.Timestamp(record["Last Resolved Date"]).date().isoformat()
    return records
