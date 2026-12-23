"""Synthetic discrete-event infusion-centre flow simulation.

Illustrative operational model using synthetic arrivals and resource pools.
It is not calibrated to a real facility or clinical workflow.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends

from .healthcare_simulator import build_simulator_payload
from .security import require_roles

router = APIRouter()


def _next_resource(available: list[float]) -> int:
    return min(range(len(available)), key=available.__getitem__)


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
        expected_patients = max(0, int(round(float(day["baseline"]) * demand_multiplier)))
        mean_treatment = max(0.5, float(day["duration_hours"]) * duration_multiplier)
        # Book arrivals to finish by closing when capacity allows, reserving the
        # mean assessment + pharmacy lead time; queues and long treatments can
        # still push discharge past the operating window.
        arrival_window = max(1.0, open_hours - mean_treatment - 0.6)
        arrivals = np.sort(rng.uniform(0, arrival_window, expected_patients))
        chair_free = [0.0] * max(1, chairs)
        nurse_free = [0.0] * max(1, nurses)
        pharmacy_free = [0.0] * max(1, pharmacists)
        waits: list[float] = []
        treatment_times: list[float] = []
        completed = 0
        overtime = 0.0
        events: list[dict[str, Any]] = []

        for patient_index, arrival in enumerate(arrivals):
            # Stochastic service times are explicit synthetic assumptions.
            assessment_duration = float(np.clip(rng.lognormal(math.log(0.22), 0.22), 0.10, 0.55))
            prep_duration = float(np.clip(rng.lognormal(math.log(0.38), 0.30), 0.12, 1.20))
            treatment_duration = float(np.clip(
                rng.lognormal(math.log(mean_treatment), 0.28),
                0.5, 6.0,
            ))

            assessment_nurse = _next_resource(nurse_free)
            assessment_start = max(float(arrival), nurse_free[assessment_nurse])
            assessment_end = assessment_start + assessment_duration
            nurse_free[assessment_nurse] = assessment_end

            pharmacy_resource = _next_resource(pharmacy_free)
            prep_start = max(float(arrival), pharmacy_free[pharmacy_resource])
            prep_end = prep_start + prep_duration
            pharmacy_free[pharmacy_resource] = prep_end

            # A chair and a nurse must both be free before treatment starts.
            chair_index = _next_resource(chair_free)
            nurse_index = _next_resource(nurse_free)
            treatment_start = max(assessment_end, prep_end, chair_free[chair_index], nurse_free[nurse_index])
            treatment_end = treatment_start + treatment_duration
            chair_free[chair_index] = treatment_end
            nurse_free[nurse_index] = treatment_end
            wait = max(0.0, treatment_start - float(arrival))
            waits.append(wait * 60.0)
            treatment_times.append(treatment_duration)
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
                    "wait_minutes": round(wait * 60.0, 1),
                })

        waits_array = np.asarray(waits, dtype=float)
        daily.append({
            "date": day["date"],
            "arrivals": expected_patients,
            "completed": completed,
            "mean_wait_minutes": round(float(waits_array.mean()), 1) if len(waits_array) else 0.0,
            "p90_wait_minutes": round(float(np.quantile(waits_array, 0.90)), 1) if len(waits_array) else 0.0,
            "utilisation_percent": round(
                min(999.0, sum(treatment_times) / (max(1, chairs) * open_hours) * 100), 1
            ),
            "overtime_hours": round(overtime, 2),
            "treatment_hours": round(float(sum(treatment_times)), 2),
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
    payload = build_simulator_payload()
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
            "arrivals": int(round(float(np.mean([r["arrivals"] for r in sample])))),
            "completed": int(round(float(np.mean([r["completed"] for r in sample])))),
            "mean_wait_minutes": round(float(np.mean([r["mean_wait_minutes"] for r in sample])), 1),
            "p90_wait_minutes": round(float(np.quantile([r["p90_wait_minutes"] for r in sample], .9)), 1),
            "chair_utilisation_percent": round(float(np.mean([r["utilisation_percent"] for r in sample])), 1),
            "overtime_hours": round(float(np.mean([r["overtime_hours"] for r in sample])), 2),
        })

    return {
        "data_label": "Synthetic discrete-event simulation",
        "model": "Resource-constrained patient-flow DES",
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
            "mean_chair_utilisation_percent": round(float(np.mean(utilisation)), 1),
            "days_with_overtime": int(sum(1 for row in daily_summary if row["overtime_hours"] > 0)),
        },
        "daily": daily_summary,
        "sample_timeline": first_timeline,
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
