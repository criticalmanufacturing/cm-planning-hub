"""`POST /api/simulate`: run the Monte Carlo forecast for a sprint summary."""

import math
from collections import Counter
from datetime import date, datetime

import numpy as np
import pandas as pd
from fastapi import APIRouter
from pydantic import BaseModel

from app.api.features.monte_carlo.schemas import SimulationParams, SprintSummaryRecord
from app.api.shared.monte_carlo.errors import ERROR_RESPONSES, _errors
from app.api.shared.monte_carlo.summary import SUMMARY_COLUMNS


MAX_SPRINT_WINDOW = 50
NOT_REACHED_SENTINEL = MAX_SPRINT_WINDOW + 1
CONFIDENCE_LEVELS = (50, 70, 85, 95)


DEFAULT_TARGET_TYPE = "Items Resolved"


CONFIDENCE_LABELS = {
    50: "Optimistic",
    70: "Likely",
    85: "Confident",
    95: "Safe Target",
}


class SimulationError(Exception):
    pass


class SimulateRequest(BaseModel):
    summary: list[SprintSummaryRecord]
    params: SimulationParams


class ResultRow(BaseModel):
    confidence: int
    label: str
    sprints: int
    exceeds_window: bool
    completion_date: str | None


class Histogram(BaseModel):
    labels: list[str]
    counts: list[int]


class SimulateResponse(BaseModel):
    target_type: str
    target_value: int
    rows: list[ResultRow]
    histogram: Histogram


def simulate(payload: SimulateRequest):
    summary = summary_from_records([record.model_dump(by_alias=True) for record in payload.summary])
    try:
        return run_forecast(summary, payload.params.model_dump())
    except SimulationError as exc:
        return _errors([str(exc)])
    except (TypeError, ValueError, KeyError) as exc:
        return _errors([f"Could not run simulation: {exc}"])


def register(router: APIRouter) -> None:
    """Add `POST /simulate` to `router`."""
    router.post("/simulate", response_model=SimulateResponse, responses=ERROR_RESPONSES)(simulate)


def summary_from_records(records: list[dict]) -> pd.DataFrame:
    """Rebuild a sprint summary DataFrame from the confirm-page hidden JSON payload."""
    if not records:
        return pd.DataFrame(columns=list(SUMMARY_COLUMNS))
    return pd.DataFrame.from_records(records)[list(SUMMARY_COLUMNS)]


def build_histogram(hit_sprints: np.ndarray) -> dict:
    """Counts per sprint 1..MAX_SPRINT_WINDOW plus a dedicated ">50" bucket
    for the non-convergence sentinel, so clients never rely on automatic
    numeric binning."""
    counts = Counter(int(v) for v in hit_sprints)
    labels = [str(i) for i in range(1, MAX_SPRINT_WINDOW + 1)] + [f">{MAX_SPRINT_WINDOW}"]
    bar_counts = [counts.get(i, 0) for i in range(1, MAX_SPRINT_WINDOW + 2)]
    return {"labels": labels, "counts": bar_counts}


def run_forecast(summary: pd.DataFrame, params: dict) -> dict:
    """Run the simulation for a sprint summary + the original form params.

    Raises SimulationError for an empty sampling pool; malformed params
    surface as the TypeError/ValueError/KeyError raised while parsing them.
    """
    target_type = params.get("target_type") or DEFAULT_TARGET_TYPE
    target_value = int(params.get("target_value"))
    num_simulations = int(params.get("num_simulations"))
    sprint_start_date = datetime.strptime(params.get("sprint_start_date"), "%Y-%m-%d").date()
    sprint_length = int(float(params.get("sprint_length")))
    team_capacity_factor = float(params.get("team_capacity_factor") or 1.0)

    pool = summary[summary["In Sampling Pool"] == True]  # noqa: E712
    values = pool[target_type].to_numpy() * team_capacity_factor
    if values.size == 0:
        raise SimulationError(
            "No sprints are available in the sampling pool. Adjust 'Exclude "
            "Latest Sprints from Sampling' or upload more sprint history."
        )

    rng = np.random.default_rng()
    hit_sprints = run_simulation(values, target_value, num_simulations, rng)
    confidence_results = compute_confidence_results(hit_sprints, CONFIDENCE_LEVELS)

    rows = []
    for level in CONFIDENCE_LEVELS:
        required_sprints = confidence_results[level]
        completion_date = compute_completion_date(sprint_start_date, sprint_length, required_sprints)
        rows.append(
            {
                "confidence": level,
                "label": CONFIDENCE_LABELS[level],
                "sprints": required_sprints,
                "exceeds_window": required_sprints > MAX_SPRINT_WINDOW,
                "completion_date": completion_date.isoformat() if completion_date else None,
            }
        )

    return {
        "target_type": target_type,
        "target_value": target_value,
        "rows": rows,
        "histogram": build_histogram(hit_sprints),
    }


def run_simulation(
    values: np.ndarray,
    target: float,
    simulations: int,
    rng: np.random.Generator,
) -> np.ndarray:
    draws = rng.choice(values, size=(simulations, MAX_SPRINT_WINDOW))
    cumulative = draws.cumsum(axis=1)
    reached = cumulative >= target

    hit_sprint = reached.argmax(axis=1) + 1
    hit_sprint[~reached.any(axis=1)] = NOT_REACHED_SENTINEL
    return hit_sprint.astype(int)


def compute_confidence_results(
    hit_sprints: np.ndarray,
    confidence_levels: tuple[int, ...] = CONFIDENCE_LEVELS,
) -> dict[int, int]:
    sorted_hits = np.sort(hit_sprints)
    n = len(sorted_hits)

    results = {}
    for level in confidence_levels:
        rank = math.ceil(level / 100 * n)
        rank = min(max(rank, 1), n)
        results[level] = int(sorted_hits[rank - 1])
    return results


def compute_completion_date(
    start_date: date, sprint_length_days: int, required_sprints: int
) -> date | None:
    if required_sprints > MAX_SPRINT_WINDOW:
        return None

    offset_days = required_sprints * sprint_length_days - 1
    result = np.busday_offset(start_date, offset_days, roll="forward")
    return result.astype("datetime64[D]").astype(date)
