"""Synthetic discrete-event infusion-centre flow simulation.

This is an illustrative operational model. It uses synthetic arrivals and
resource pools; it is not calibrated to a real facility or clinical workflow.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends

from .healthcare_simulator import build_simulator_payload
from .security import require_roles

router = APIRouter()

MODEL_NAME = (
    "Resource-constrained patient-flow DES with synthetic arrival waves "
    "and treatment-complexity mix"
)

SYNTHETIC_PROFILE = {
    "arrival_pattern": "Morning and afternoon peaks plus background arrivals",
    "treatment_mix": {"short": 0.34, "standard": 0.43, "extended": 0.23},
    "cancellation_rate": 0.03,
    "no_show_rate_of_remaining": 0.06,
    "provenance": (
        "Designed illustrative assumptions; not estimated from a named facility "
        "or published facility dataset"
    ),
}

# Illustrative treatment-complexity mix. Multipliers are normalised so the
# overall expected duration remains close to the configured mean duration.
_COMPLEXITY_LABELS = ("short", "standard", "extended")
_COMPLEXITY_PROBABILITIES = (0.34, 0.43, 0.23)
_COMPLEXITY_RAW_MULTIPLIERS = (0.58, 1.0, 1.62)
_COMPLEXITY_NORMALISATION = sum(
    probability * multiplier
    for probability, multiplier in zip(_COMPLEXITY_PROBABILITIES, _COMPLEXITY_RAW_MULTIPLIERS)
)
_COMPLEXITY_MULTIPLIERS = np.asarray(
    [multiplier / _COMPLEXITY_NORMALISATION for multiplier in _COMPLEXITY_RAW_MULTIPLIERS]
)


def _next_resource(available: list[float]) -> int:
    return min(range(len(available)), key=available.__getitem__)


@lru_cache(maxsize=4)
def _cached_simulator_payload(day_key: str) -> dict[str, Any]:
    """Cache the deterministic synthetic anchor payload within a UTC day.

    The synthetic ground truth is seeded and only its dates roll forward, so
    rebuilding it for every capacity-mix candidate is wasted work. Keying by
    date keeps the rolling forecast horizon current across midnight.
    """
    return build_simulator_payload()


def _simulator_payload() -> dict[str, Any]:
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return _cached_simulator_payload(day_key)


def _simulate_replication(
    forecast: list[dict[str, Any]],
    *,
    chairs: int,
    nurses: int,
    pharmacists: int,
    demand_multiplier: float,
    duration_multiplier: float,
    operating_hours: float,
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rng = np.random.default_rng(seed)
    daily: list[dict[str, Any]] = []
    first_day_events: list[dict[str, Any]] = []

    for day_index, day in enumerate(forecast):
        open_hours = max(1.0, float(day["operating_hours"]) + operating_hours)
        scheduled_patients = max(0, int(round(float(day["baseline"]) * demand_multiplier)))
        # Illustrative appointment attrition: 3% cancellations, then 6% of the
        # remaining scheduled visits as no-shows.
        cancellations = int(rng.binomial(scheduled_patients, 0.03))
        no_shows = int(rng.binomial(max(0, scheduled_patients - cancellations), 0.06))
        expected_patients = max(0, scheduled_patients - cancellations - no_shows)

        # Preserve the booking-window guard: arrivals are scheduled to allow a
        # mean-length visit plus assessment/pharmacy lead time before closing
        # when capacity permits. Queues and long/extended treatments can still
        # push discharge past the operating window.
        mean_treatment = max(0.5, float(day["duration_hours"]) * duration_multiplier)
        arrival_window = max(1.0, open_hours - mean_treatment - 0.6)

        # Realistic-shaped but explicitly synthetic appointment pattern: morning
        # and afternoon arrival waves with a small background component, scaled
        # and centred inside the booking window.
        wave = rng.choice([0, 1, 2], size=expected_patients, p=[0.48, 0.37, 0.15])
        centres = np.asarray([
            arrival_window * 0.22,
            arrival_window * 0.66,
            arrival_window * 0.48,
        ])
        spreads = np.asarray([
            max(0.35, arrival_window * 0.10),
            max(0.35, arrival_window * 0.12),
            max(0.5, arrival_window * 0.24),
        ])
        arrivals = np.clip(rng.normal(centres[wave], spreads[wave]), 0.0, arrival_window)
        arrivals.sort()

        complexity = rng.choice([0, 1, 2], size=expected_patients, p=list(_COMPLEXITY_PROBABILITIES))
        complexity_multipliers = _COMPLEXITY_MULTIPLIERS[complexity]

        chair_free = [0.0] * max(1, chairs)
        nurse_free = [0.0] * max(1, nurses)
        pharmacy_free = [0.0] * max(1, pharmacists)
        waits: list[float] = []
        treatment_times: list[float] = []
        centre_times: list[float] = []
        assessment_waits: list[float] = []
        pharmacy_waits: list[float] = []
        chair_waits: list[float] = []
        completed = 0
        overtime = 0.0
        events: list[dict[str, Any]] = []

        for patient_index, arrival in enumerate(arrivals):
            # Synthetic variability is deliberately explicit and configurable.
            assessment_duration = float(np.clip(rng.lognormal(math.log(0.22), 0.22), 0.10, 0.55))
            prep_duration = float(np.clip(
                rng.lognormal(math.log(0.28 + 0.10 * complexity[patient_index]), 0.25),
                0.10, 1.35,
            ))
            treatment_duration = float(np.clip(
                rng.lognormal(
                    math.log(max(0.5, mean_treatment * complexity_multipliers[patient_index])),
                    0.24,
                ),
                0.5, 6.0,
            ))

            assessment_nurse = _next_resource(nurse_free)
            assessment_start = max(float(arrival), nurse_free[assessment_nurse])
            assessment_end = assessment_start + assessment_duration
            assessment_waits.append(assessment_start - float(arrival))
            nurse_free[assessment_nurse] = assessment_end

            pharmacy_resource = _next_resource(pharmacy_free)
            prep_start = max(float(arrival), pharmacy_free[pharmacy_resource])
            prep_end = prep_start + prep_duration
            pharmacy_waits.append(prep_start - float(arrival))
            pharmacy_free[pharmacy_resource] = prep_end

            # A chair and a nurse must both be available before treatment starts.
            chair_index = _next_resource(chair_free)
            nurse_index = _next_resource(nurse_free)
            treatment_start = max(
                assessment_end, prep_end, chair_free[chair_index], nurse_free[nurse_index]
            )
            treatment_end = treatment_start + treatment_duration
            chair_waits.append(max(0.0, treatment_start - max(assessment_end, prep_end)))
            chair_free[chair_index] = treatment_end
            nurse_free[nurse_index] = treatment_end
            wait = max(0.0, treatment_start - float(arrival))
            waits.append(wait * 60.0)
            treatment_times.append(treatment_duration)
            centre_times.append(treatment_end - float(arrival))
            completed += 1
            overtime = max(overtime, treatment_end - open_hours, 0.0)

            if day_index == 0 and patient_index < 30:
                events.append({
                    "patient": f"SYN-{patient_index + 1:03d}",
                    "arrival_hour": round(float(arrival), 2),
                    "assessment_complete_hour": round(assessment_end, 2),
                    "pharmacy_ready_hour": round(prep_end, 2),
                    "treatment_start_hour": round(treatment_start, 2),
                    "discharge_hour": round(treatment_end, 2),
                    "chair": chair_index + 1,
                    "complexity": _COMPLEXITY_LABELS[int(complexity[patient_index])],
                    "wait_minutes": round(wait * 60.0, 1),
                })

        waits_array = np.asarray(waits, dtype=float)
        daily.append({
            "date": day["date"],
            "scheduled": scheduled_patients,
            "arrivals": expected_patients,
            "cancellations": cancellations,
            "no_shows": no_shows,
            "completed": completed,
            "mean_wait_minutes": round(float(waits_array.mean()), 1) if len(waits_array) else 0.0,
            "p90_wait_minutes": round(float(np.quantile(waits_array, 0.90)), 1) if len(waits_array) else 0.0,
            "utilisation_percent": round(
                min(999.0, sum(treatment_times) / (max(1, chairs) * open_hours) * 100), 1
            ),
            "overtime_hours": round(overtime, 2),
            "treatment_hours": round(float(sum(treatment_times)), 2),
            "mean_time_in_centre_minutes": (
                round(float(np.mean(centre_times) * 60), 1) if centre_times else 0.0
            ),
            "assessment_queue_minutes": (
                round(float(np.mean(assessment_waits) * 60), 1) if assessment_waits else 0.0
            ),
            "pharmacy_queue_minutes": (
                round(float(np.mean(pharmacy_waits) * 60), 1) if pharmacy_waits else 0.0
            ),
            "chair_queue_minutes": (
                round(float(np.mean(chair_waits) * 60), 1) if chair_waits else 0.0
            ),
        })
        if day_index == 0:
            first_day_events = events

    return daily, first_day_events


def build_flow_simulation(
    *,
    chairs: int | None = None,
    nurses: int = 8,
    pharmacists: int = 2,
    demand_multiplier: float = 1.0,
    duration_multiplier: float = 1.0,
    extra_operating_hours: float = 0.0,
    replications: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """Run seeded stochastic replications and return operational distributions."""
    payload = _simulator_payload()
    forecast = payload["forecast"]
    chair_count = int(payload["default_chairs"] if chairs is None else chairs)
    reps = int(np.clip(replications, 5, 100))
    chair_count = int(np.clip(chair_count, 1, 40))
    nurse_count = int(np.clip(nurses, 1, 40))
    pharmacy_count = int(np.clip(pharmacists, 1, 12))
    demand = float(np.clip(demand_multiplier, 0.5, 2.0))
    duration = float(np.clip(duration_multiplier, 0.5, 2.0))
    extra_hours = float(np.clip(extra_operating_hours, 0.0, 4.0))
    seed_value = int(seed) % (2 ** 31)

    all_days: list[dict[str, Any]] = []
    first_timeline: list[dict[str, Any]] = []
    for replication in range(reps):
        daily, timeline = _simulate_replication(
            forecast, chairs=chair_count, nurses=nurse_count,
            pharmacists=pharmacy_count, demand_multiplier=demand,
            duration_multiplier=duration, operating_hours=extra_hours,
            seed=seed_value + replication,
        )
        all_days.extend(daily)
        if replication == 0:
            first_timeline = timeline

    waits = np.asarray([row["mean_wait_minutes"] for row in all_days], dtype=float)
    p90_waits = np.asarray([row["p90_wait_minutes"] for row in all_days], dtype=float)
    overtimes = np.asarray([row["overtime_hours"] for row in all_days], dtype=float)
    completions = np.asarray([row["completed"] for row in all_days], dtype=float)
    utilisation = np.asarray([row["utilisation_percent"] for row in all_days], dtype=float)

    daily_summary = []
    for index, day in enumerate(forecast):
        sample = [all_days[replication * len(forecast) + index] for replication in range(reps)]
        daily_summary.append({
            "date": day["date"],
            "scheduled": int(round(float(np.mean([r["scheduled"] for r in sample])))),
            "arrivals": int(round(float(np.mean([r["arrivals"] for r in sample])))),
            "cancellations": int(round(float(np.mean([r["cancellations"] for r in sample])))),
            "no_shows": int(round(float(np.mean([r["no_shows"] for r in sample])))),
            "completed": int(round(float(np.mean([r["completed"] for r in sample])))),
            "mean_wait_minutes": round(float(np.mean([r["mean_wait_minutes"] for r in sample])), 1),
            "p90_wait_minutes": round(float(np.quantile([r["p90_wait_minutes"] for r in sample], .9)), 1),
            "wait_ci_low": round(float(np.quantile([r["mean_wait_minutes"] for r in sample], .025)), 1),
            "wait_ci_high": round(float(np.quantile([r["mean_wait_minutes"] for r in sample], .975)), 1),
            "chair_utilisation_percent": round(
                float(np.mean([r["utilisation_percent"] for r in sample])), 1
            ),
            "treatment_hours": round(float(np.mean([r["treatment_hours"] for r in sample])), 2),
            "overtime_hours": round(float(np.mean([r["overtime_hours"] for r in sample])), 2),
            "mean_time_in_centre_minutes": round(
                float(np.mean([r["mean_time_in_centre_minutes"] for r in sample])), 1
            ),
            "assessment_queue_minutes": round(
                float(np.mean([r["assessment_queue_minutes"] for r in sample])), 1
            ),
            "pharmacy_queue_minutes": round(
                float(np.mean([r["pharmacy_queue_minutes"] for r in sample])), 1
            ),
            "chair_queue_minutes": round(
                float(np.mean([r["chair_queue_minutes"] for r in sample])), 1
            ),
        })

    return {
        "data_label": "Synthetic discrete-event simulation",
        "model": MODEL_NAME,
        "synthetic_profile": dict(SYNTHETIC_PROFILE),
        "as_of": payload["as_of"],
        "assumptions": {
            "chairs": chair_count,
            "nurses": nurse_count,
            "pharmacists": pharmacy_count,
            "demand_multiplier": demand,
            "duration_multiplier": duration,
            "extra_operating_hours": extra_hours,
            "replications": reps,
            "seed": seed_value,
        },
        "summary": {
            "mean_wait_minutes": round(float(np.mean(waits)), 1),
            "p90_wait_minutes": round(float(np.quantile(p90_waits, .9)), 1),
            "mean_overtime_hours_per_day": round(float(np.mean(overtimes)), 2),
            "mean_daily_throughput": round(float(np.mean(completions)), 1),
            "mean_daily_cancellations": round(float(np.mean([row["cancellations"] for row in all_days])), 1),
            "mean_daily_no_shows": round(float(np.mean([row["no_shows"] for row in all_days])), 1),
            "mean_time_in_centre_minutes": round(
                float(np.mean([row["mean_time_in_centre_minutes"] for row in all_days])), 1
            ),
            "assessment_queue_minutes": round(
                float(np.mean([row["assessment_queue_minutes"] for row in all_days])), 1
            ),
            "pharmacy_queue_minutes": round(
                float(np.mean([row["pharmacy_queue_minutes"] for row in all_days])), 1
            ),
            "chair_queue_minutes": round(
                float(np.mean([row["chair_queue_minutes"] for row in all_days])), 1
            ),
            "mean_chair_utilisation_percent": round(float(np.mean(utilisation)), 1),
            "days_with_overtime": int(sum(1 for row in daily_summary if row["overtime_hours"] > 0)),
            "mean_wait_ci_low": round(float(np.quantile(waits, .025)), 1),
            "mean_wait_ci_high": round(float(np.quantile(waits, .975)), 1),
            "throughput_ci_low": round(float(np.quantile(completions, .025)), 1),
            "throughput_ci_high": round(float(np.quantile(completions, .975)), 1),
        },
        "daily": daily_summary,
        "sample_timeline": first_timeline,
        "resource_snapshot": {
            "chairs": [
                {
                    "id": f"CHAIR-{i + 1:02d}",
                    "status": (
                        "occupied"
                        if any(row["chair"] == i + 1 for row in first_timeline)
                        else "available"
                    ),
                    "patient": next(
                        (row["patient"] for row in first_timeline if row["chair"] == i + 1), None
                    ),
                }
                for i in range(chair_count)
            ],
            "nurses": [
                {
                    "id": f"NURSE-{i + 1:02d}",
                    "status": (
                        "assigned"
                        if i < min(nurse_count, len(first_timeline))
                        else "available"
                    ),
                    "skill": "General infusion · synthetic",
                }
                for i in range(nurse_count)
            ],
            "pharmacy_stations": [
                {
                    "id": f"PHARM-{i + 1:02d}",
                    "status": (
                        "preparing"
                        if i < min(pharmacy_count, len(first_timeline))
                        else "available"
                    ),
                }
                for i in range(pharmacy_count)
            ],
        },
        "validation_status": "Synthetic assumptions only — not calibrated or validated against a facility.",
        "disclaimer": (
            "Illustrative planning simulation only. No patient records, clinical decisions, "
            "or real-time facility state are represented."
        ),
    }


@router.get("/api/healthcare-flow-simulation")
def healthcare_flow_simulation(
    chairs: int | None = None,
    nurses: int = 8,
    pharmacists: int = 2,
    demand_multiplier: float = 1.0,
    duration_multiplier: float = 1.0,
    extra_operating_hours: float = 0.0,
    replications: int = 30,
    seed: int = 42,
    user=Depends(require_roles("viewer", "operator", "reviewer")),
):
    return build_flow_simulation(
        chairs=chairs,
        nurses=nurses,
        pharmacists=pharmacists,
        demand_multiplier=demand_multiplier,
        duration_multiplier=duration_multiplier,
        extra_operating_hours=extra_operating_hours,
        replications=replications,
        seed=seed,
    )
