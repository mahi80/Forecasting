"""Synthetic-only capacity simulation, OR-Tools optimisation and bottleneck diagnostics."""
from __future__ import annotations

import importlib.util
import os

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from demos.healthcare.generate_synthetic_data import generate
from .security import require_roles

router = APIRouter()

MAX_CHAIRS = 24
MIN_CHAIRS = 4
MAX_EXTRA_HOURS = 4.0
CHAIR_DAY_COST_UNITS = 45.0
EXTRA_HOUR_COST_UNITS = 65.0
SHORTAGE_PENALTY_UNITS_PER_HOUR = 500.0
TARGET_QUANTILE = "P80"


def optimizer_available() -> bool:
    return importlib.util.find_spec("ortools") is not None


class ScenarioRequest(BaseModel):
    chairs: int = Field(default=11, ge=MIN_CHAIRS, le=MAX_CHAIRS)
    extra_hours: float = Field(default=0.0, ge=0.0, le=MAX_EXTRA_HOURS)
    demand_uplift_percent: float = Field(default=0.0, ge=-20.0, le=40.0)
    avg_duration_hours: float = Field(default=2.7, ge=1.5, le=4.0)


def build_simulator_payload(horizon: int = 14) -> dict:
    """Build reproducible aggregate forecasts and residual-calibrated synthetic quantiles."""
    frame = generate(days=900, seed=42)
    today = pd.Timestamp.now(tz="UTC").normalize()
    frame["date"] = pd.date_range(end=today - pd.Timedelta(days=1), periods=len(frame), freq="D")
    frame = frame.sort_values("date").reset_index(drop=True)

    residuals = (frame["attended_visits"] - frame["attended_visits"].shift(7)).dropna().tail(180)
    offsets = np.quantile(residuals.to_numpy(dtype=float), [0.50, 0.80, 0.95])
    recent = frame.tail(28)
    default_chairs = int(round(float(recent["staffed_chairs"].median())))
    duration = float(recent["avg_duration_hours"].median())
    forecasts = []
    history = frame.tail(28)
    for step in range(1, int(horizon) + 1):
        target_date = frame["date"].max() + pd.Timedelta(days=step)
        same_weekday = history.loc[history["date"].dt.dayofweek == target_date.dayofweek, "attended_visits"]
        baseline = float(same_weekday.tail(4).mean() if not same_weekday.empty else history["attended_visits"].mean())
        values = np.maximum(0, baseline + offsets)
        p50, p80, p95 = sorted(float(v) for v in values)
        weekday = target_date.dayofweek
        forecasts.append({
            "date": target_date.strftime("%Y-%m-%d"),
            "weekday": target_date.strftime("%a"),
            "baseline": round(baseline, 1),
            "p50": round(p50, 1),
            "p80": round(p80, 1),
            "p95": round(p95, 1),
            "duration_hours": round(duration, 2),
            "operating_hours": 6.0 if weekday >= 5 else 9.0,
        })
    return {
        "data_label": "Synthetic demonstration data",
        "forecast_method": "Weekday seasonal-naive reference with empirical synthetic residual quantiles",
        "as_of": frame["date"].iloc[-1].strftime("%Y-%m-%d"),
        "default_chairs": default_chairs,
        "default_duration_hours": round(duration, 2),
        "residual_sample_size": int(len(residuals)),
        "forecast": forecasts,
        "optimizer_available": optimizer_available(),
        "planning_assumptions": {
            "max_chairs": MAX_CHAIRS,
            "max_extra_hours_per_day": MAX_EXTRA_HOURS,
            "target_quantile": TARGET_QUANTILE,
            "chair_day_cost_units": CHAIR_DAY_COST_UNITS,
            "extra_hour_cost_units": EXTRA_HOUR_COST_UNITS,
            "shortage_penalty_units_per_chair_hour": SHORTAGE_PENALTY_UNITS_PER_HOUR,
            "cost_note": "Illustrative planning cost units only; not prices, tariffs or real staffing costs.",
        },
        "disclaimer": "Illustrative aggregate planning estimates only. Not a live facility forecast, clinical prediction, or validated operational recommendation.",
    }


def _config_dict(config) -> dict:
    if hasattr(config, "model_dump"):
        return config.model_dump()
    return dict(config or {})


def _rag_status(gap_p80_hours: float, pressure_p95_days: int, max_p95_utilization: float,
                avg_p50_utilization: float) -> str:
    if gap_p80_hours > 0.05 or max_p95_utilization >= 100:
        return "capacity_watch"
    if pressure_p95_days > 0 or avg_p50_utilization >= 90:
        return "high_utilization"
    return "within_reference"


def evaluate_scenario(payload: dict, config: dict | ScenarioRequest) -> dict:
    """Apply a chair-hour scenario using the same formulas as the browser lab."""
    cfg = _config_dict(config)
    chairs = int(cfg.get("chairs", payload["default_chairs"]))
    extra_hours = float(cfg.get("extra_hours", 0.0))
    uplift = float(cfg.get("demand_uplift_percent", 0.0)) / 100.0
    duration = float(cfg.get("avg_duration_hours", payload["default_duration_hours"]))
    rows = []
    for day in payload["forecast"]:
        available = chairs * (float(day["operating_hours"]) + extra_hours)
        p50_hours = float(day["p50"]) * (1.0 + uplift) * duration
        p80_hours = float(day["p80"]) * (1.0 + uplift) * duration
        p95_hours = float(day["p95"]) * (1.0 + uplift) * duration
        p50_util = p50_hours / available * 100.0 if available > 0 else 0.0
        p80_util = p80_hours / available * 100.0 if available > 0 else 0.0
        p95_util = p95_hours / available * 100.0 if available > 0 else 0.0
        if p80_hours > available + 0.05:
            risk = "capacity_watch"
        elif p95_util > 90.0:
            risk = "high_utilization"
        else:
            risk = "within_reference"
        rows.append({
            **day,
            "available_hours": round(available, 1),
            "p50_hours": round(p50_hours, 1),
            "p80_hours": round(p80_hours, 1),
            "p95_hours": round(p95_hours, 1),
            "p50_utilization": round(p50_util, 1),
            "p80_utilization": round(p80_util, 1),
            "p95_utilization": round(p95_util, 1),
            "gap_p80_hours": round(max(0.0, p80_hours - available), 1),
            "gap_p95_hours": round(max(0.0, p95_hours - available), 1),
            "headroom_p80_hours": round(max(0.0, available - p80_hours), 1),
            "risk_level": risk,
        })
    days = len(rows) or 1
    total_p80 = sum(row["p80_hours"] for row in rows)
    total_p95 = sum(row["p95_hours"] for row in rows)
    total_available = sum(row["available_hours"] for row in rows)
    gap_p80 = sum(row["gap_p80_hours"] for row in rows)
    gap_p95 = sum(row["gap_p95_hours"] for row in rows)
    avg_p50 = sum(row["p50_utilization"] for row in rows) / days
    avg_p80 = sum(row["p80_utilization"] for row in rows) / days
    avg_p95 = sum(row["p95_utilization"] for row in rows) / days
    max_p95 = max((row["p95_utilization"] for row in rows), default=0.0)
    pressure_p95 = sum(1 for row in rows if row["p95_utilization"] > 90.0)
    binding_days = sum(1 for row in rows if row["gap_p80_hours"] > 0.05)
    headroom_p80 = sum(row["headroom_p80_hours"] for row in rows)
    return {
        "config": {
            "chairs": chairs,
            "extra_hours": extra_hours,
            "demand_uplift_percent": float(cfg.get("demand_uplift_percent", 0.0)),
            "avg_duration_hours": duration,
        },
        "rows": rows,
        "days": len(rows),
        "avg_p50_utilization": round(avg_p50, 1),
        "avg_p80_utilization": round(avg_p80, 1),
        "avg_p95_utilization": round(avg_p95, 1),
        "max_p95_utilization": round(max_p95, 1),
        "gap_p80_hours": round(gap_p80, 1),
        "gap_p95_hours": round(gap_p95, 1),
        "headroom_p80_hours": round(headroom_p80, 1),
        "total_p80_hours": round(total_p80, 1),
        "total_p95_hours": round(total_p95, 1),
        "total_available_hours": round(total_available, 1),
        "pressure_p95_days": pressure_p95,
        "binding_days_p80": binding_days,
        "peak_day": max(rows, key=lambda row: row["p95_utilization"]) if rows else None,
        "rag_status": _rag_status(gap_p80, pressure_p95, max_p95, avg_p50),
    }


def build_bottleneck_intelligence(payload: dict, config: dict | ScenarioRequest, optimization: dict | None = None) -> dict:
    """Diagnose the binding resource, RAG status, sensitivities and data gaps."""
    cfg = _config_dict(config)
    scenario = evaluate_scenario(payload, cfg)
    rows = scenario["rows"]
    days = scenario["days"] or 1
    gap = scenario["gap_p80_hours"]
    gap_days = scenario["binding_days_p80"]
    pressure = scenario["pressure_p95_days"]
    avg80 = scenario["avg_p80_utilization"]
    avg50 = scenario["avg_p50_utilization"]
    max95 = scenario["max_p95_utilization"]
    gap_p95 = scenario["gap_p95_hours"]
    headroom = scenario["headroom_p80_hours"]
    peak = scenario["peak_day"]
    status = scenario["rag_status"]
    status_label = {"within_reference": "All good", "high_utilization": "Attention", "capacity_watch": "Action watch"}[status]

    day_gaps = sorted((row["gap_p80_hours"] for row in rows), reverse=True)
    top2_share = (sum(day_gaps[:2]) / gap) if gap > 0.05 else 0.0

    if gap > 0.05:
        if gap_days <= 4 and top2_share >= 0.6:
            primary = {
                "id": "peak_window",
                "name": "Peak-day operating window",
                "status": "watch",
                "evidence": f"The P80 shortfall is concentrated on {gap_days} of {days} days; the two busiest days carry {top2_share * 100:.0f}% of the {gap:.1f} h gap.",
                "recommendation": "Use the OR-Tools plan to place extra operating hours on peak days, or add staffed chairs if peaks persist.",
            }
        else:
            primary = {
                "id": "chair_capacity",
                "name": "Chair capacity",
                "status": "watch",
                "evidence": f"P80 chair-hour demand exceeds available capacity on {gap_days} of {days} days, with a {gap:.1f} h shortfall across the horizon.",
                "recommendation": "Add staffed chairs or extend operating hours; the optimiser balances both against P80 demand.",
            }
    elif pressure > 0:
        primary = {
            "id": "tail_pressure",
            "name": "P95 surge exposure",
            "status": "attention",
            "evidence": f"P80 demand fits, but P95 utilisation exceeds 90% on {pressure} of {days} days (peak {max95:.1f}% on {peak['date']}).",
            "recommendation": "Hold a surge buffer or target extra hours only on the highest-pressure days.",
        }
    elif avg80 >= 85.0:
        primary = {
            "id": "tight_headroom",
            "name": "Occupancy duration / tight headroom",
            "status": "attention",
            "evidence": f"P80 utilisation averages {avg80:.1f}%, leaving only {headroom:.1f} h of P80 headroom across the horizon.",
            "recommendation": "Validate occupancy duration and turnover assumptions before relying on this margin.",
        }
    else:
        primary = {
            "id": "none",
            "name": "No binding capacity constraint",
            "status": "good",
            "evidence": f"P80 utilisation averages {avg80:.1f}% with {headroom:.1f} h of P80 headroom across {days} days.",
            "recommendation": "Maintain the current plan and monitor actual arrivals against the forecast.",
        }

    if gap > 0.05:
        headline = f"{primary['name']} is the binding constraint."
        summary = f"P80 chair-hour demand exceeds available capacity on {gap_days} of {days} days ({gap:.1f} h shortfall). {primary['recommendation']}"
    elif pressure > 0:
        headline = "P80 demand fits; the P95 tail is the watch item."
        summary = f"P95 utilisation exceeds 90% on {pressure} of {days} days (peak {max95:.1f}% on {peak['date']}). {primary['recommendation']}"
    else:
        headline = "Capacity fits the modelled horizon."
        summary = f"P80 utilisation averages {avg80:.1f}% with {headroom:.1f} chair-hours of P80 headroom across {days} days."

    standard = evaluate_scenario(payload, {**cfg, "extra_hours": 0.0})
    extra_hours = float(scenario["config"]["extra_hours"])
    duration = float(scenario["config"]["avg_duration_hours"])
    if extra_hours > 0.05 and gap <= 0.05 and standard["gap_p80_hours"] > 0.05:
        window_evidence = f"Standard hours leave a {standard['gap_p80_hours']:.1f} h P80 gap; the configured +{extra_hours:.1f} h/day extension closes it."
    elif gap > 0.05:
        window_evidence = f"Standard hours leave a {standard['gap_p80_hours']:.1f} h P80 gap; even with +{extra_hours:.1f} h/day, {gap:.1f} h remains uncovered."
    elif extra_hours > 0.05:
        window_evidence = f"Standard hours already cover P80 demand; the configured +{extra_hours:.1f} h/day extension adds buffer."
    else:
        window_evidence = f"Standard operating hours leave {standard['gap_p80_hours']:.1f} h of P80 shortfall across the horizon."

    shorter_config = {**cfg, "avg_duration_hours": max(1.5, round(duration - 0.2, 2))}
    shorter = evaluate_scenario(payload, shorter_config) if duration > 1.55 else scenario
    duration_relief = max(0.0, gap - shorter["gap_p80_hours"])
    pressure_relief = max(0, pressure - shorter["pressure_p95_days"])

    constraints = [
        {
            "id": "chair_capacity",
            "name": "Chair capacity",
            "status": "watch" if gap > 0.05 else ("attention" if pressure > 0 else "good"),
            "metric": f"{avg80:.1f}% P80 utilisation",
            "evidence": (f"P80 chair-hours exceed available capacity on {gap_days}/{days} days ({gap:.1f} h shortfall)."
                         if gap > 0.05 else
                         f"P80 chair-hours fit inside capacity on all {days} days ({headroom:.1f} h headroom)."),
            "recommendation": ("Add staffed chairs or rebalance demand across days." if gap > 0.05
                               else "Hold the current chair plan and watch the P95 tail."),
        },
        {
            "id": "operating_window",
            "name": "Operating window",
            "status": "watch" if gap > 0.05 else ("attention" if (extra_hours > 0.05 or pressure > 0) else "good"),
            "metric": (f"+{extra_hours:.1f} h/day configured" if extra_hours > 0.05 else "Standard weekday / weekend hours"),
            "evidence": window_evidence,
            "recommendation": ("Use targeted, day-specific extra hours on peak days rather than uniform extension."
                               if (gap > 0.05 or extra_hours > 0.05) else "Keep the standard operating window."),
        },
        {
            "id": "occupancy_duration",
            "name": "Occupancy duration",
            "status": "attention" if duration_relief > 0.5 else "good",
            "metric": f"{duration:.2f} h avg occupancy",
            "evidence": (f"Shortening average occupancy by 0.2 h would cut the P80 gap by {duration_relief:.1f} h and reduce P95 pressure days by {pressure_relief}."
                         if duration_relief > 0.05 else
                         "A 0.2 h shorter occupancy assumption does not materially reduce the P80 gap."),
            "recommendation": "Validate treatment and chair-turnover durations with operational data before relying on duration reductions.",
        },
        {
            "id": "peak_concentration",
            "name": "Peak / tail concentration",
            "status": "watch" if max95 >= 100 else ("attention" if pressure > 0 else "good"),
            "metric": f"{pressure}/{days} P95 pressure days",
            "evidence": (f"Peak P95 utilisation is {max95:.1f}% on {peak['date']} ({peak['weekday']}); P95 demand exceeds capacity by {gap_p95:.1f} chair-hours across the horizon."
                         if gap_p95 > 0.05 else
                         f"Peak P95 utilisation is {max95:.1f}% on {peak['date']} ({peak['weekday']})."),
            "recommendation": "Protect surge capacity on peak days and review P95 exposure with operations.",
        },
        {
            "id": "staffing_assumption",
            "name": "Staffing coverage (assumption)",
            "status": "attention",
            "metric": f"{scenario['config']['chairs']} staffed chairs assumed",
            "evidence": "The model assumes every planned chair is staffed for every operating hour; skill mix, breaks and supervision rules are not represented.",
            "recommendation": "Validate staffing cover and skill mix against rota data before operational use.",
        },
    ]

    levers = []
    current_chairs = scenario["config"]["chairs"]
    if current_chairs < MAX_CHAIRS:
        alt = evaluate_scenario(payload, {**cfg, "chairs": current_chairs + 1})
        levers.append({"name": "Add 1 staffed chair", "gap_reduction_hours": round(max(0.0, gap - alt["gap_p80_hours"]), 1),
                       "pressure_day_reduction": max(0, pressure - alt["pressure_p95_days"])})
    if extra_hours < MAX_EXTRA_HOURS:
        alt = evaluate_scenario(payload, {**cfg, "extra_hours": extra_hours + 1.0})
        levers.append({"name": "Extend by 1 hour/day", "gap_reduction_hours": round(max(0.0, gap - alt["gap_p80_hours"]), 1),
                       "pressure_day_reduction": max(0, pressure - alt["pressure_p95_days"])})
    if duration > 1.6:
        levers.append({"name": "Reduce occupancy by 0.2 h", "gap_reduction_hours": round(duration_relief, 1),
                       "pressure_day_reduction": pressure_relief})
    for lever in levers:
        lever["status"] = "good" if lever["gap_reduction_hours"] > 0.5 else "neutral"

    peak_days = sorted(rows, key=lambda row: row["p95_utilization"], reverse=True)[:3]
    result = {
        "status": status,
        "status_label": status_label,
        "headline": headline,
        "summary": summary,
        "primary_bottleneck": primary,
        "constraints": constraints,
        "sensitivity": levers,
        "data_gaps": [
            {"id": "pharmacy", "name": "Pharmacy / medication readiness", "status": "attention",
             "detail": "Not modelled yet. Connect FHIR MedicationRequest or HL7 v2 orders before treating dispensing delays as a constraint."},
            {"id": "staff_skills", "name": "Staff skill mix & breaks", "status": "attention",
             "detail": "Assumes uniform staffing per chair; no competency, break or supervision rules."},
            {"id": "chair_compatibility", "name": "Chair compatibility & turnover", "status": "attention",
             "detail": "Assumes every chair can host every appointment; no cleaning, changeover or speciality setup time."},
            {"id": "scheduling", "name": "Appointment sequencing & no-shows", "status": "attention",
             "detail": "Aggregate chair-hour model only; no individual appointment schedule or patient-level risk is simulated."},
        ],
        "peak_days": [{"date": row["date"], "weekday": row["weekday"],
                       "p80_hours": row["p80_hours"], "p95_hours": row["p95_hours"],
                       "available_hours": row["available_hours"],
                       "p95_utilization": row["p95_utilization"],
                       "gap_p80_hours": row["gap_p80_hours"]} for row in peak_days],
        "planning_assumptions": payload["planning_assumptions"],
    }
    if optimization and optimization.get("available"):
        plan = optimization["plan"]
        result["optimizer_plan"] = {
            "recommended_chairs": plan["recommended_chairs"],
            "total_extra_hours": plan["total_extra_hours"],
            "residual_gap_p80_hours": plan["residual_gap_p80_hours"],
            "gap_reduction_vs_baseline_hours": plan["gap_reduction_vs_baseline_hours"],
        }
    return result


def optimise_capacity_plan(payload: dict, config: dict | ScenarioRequest) -> dict:
    """Use Google OR-Tools CP-SAT to choose chairs and day-specific extra hours."""
    if not optimizer_available():
        return {"available": False,
                "message": "OR-Tools is not installed in this deployment. Install ortools>=9.11 to enable capacity optimisation."}
    from ortools.sat.python import cp_model

    cfg = _config_dict(config)
    scenario = evaluate_scenario(payload, cfg)
    rows = payload["forecast"]
    n = len(rows)
    uplift = float(cfg.get("demand_uplift_percent", 0.0)) / 100.0
    duration = float(cfg.get("avg_duration_hours", payload["default_duration_hours"]))
    default_chairs = int(payload["default_chairs"])
    demand_tenths = [max(0, int(round(float(day["p80"]) * (1.0 + uplift) * duration * 10.0))) for day in rows]
    base_hours_tenths = [int(round(float(day["operating_hours"]) * 10.0)) for day in rows]
    max_added = max(0, MAX_CHAIRS - default_chairs)
    max_slots = int(round(MAX_EXTRA_HOURS * 2.0))
    max_shortage = max(demand_tenths) if demand_tenths else 1

    chair_cost_scaled = int(round(2.0 * CHAIR_DAY_COST_UNITS))
    slot_cost_scaled = int(round(2.0 * EXTRA_HOUR_COST_UNITS * 0.5))
    shortage_cost_scaled = int(round(2.0 * SHORTAGE_PENALTY_UNITS_PER_HOUR / 10.0))
    total_budget = float(os.getenv("CAPACITY_OPTIMIZER_MAX_SECONDS", "2.0"))
    per_candidate_budget = max(0.05, total_budget / (max_added + 1))

    # The number of added chairs scales every day's capacity multiplicatively, so
    # enumerate the small chair range and let CP-SAT place half-hour extensions.
    best = None
    total_wall = 0.0
    all_optimal = True
    for added in range(max_added + 1):
        chairs = default_chairs + added
        model = cp_model.CpModel()
        slots = [model.new_int_var(0, max_slots, f"extra_slots_{i}") for i in range(n)]
        unserved = [model.new_int_var(0, max_shortage + 1, f"unserved_{i}") for i in range(n)]
        for i in range(n):
            capacity = chairs * (base_hours_tenths[i] + slots[i] * 5)
            model.add(unserved[i] >= demand_tenths[i] - capacity)
        model.minimize(slot_cost_scaled * sum(slots) + shortage_cost_scaled * sum(unserved))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = per_candidate_budget
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 42
        status = solver.solve(model)
        total_wall += solver.wall_time
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            continue
        if status != cp_model.OPTIMAL:
            all_optimal = False
        slot_values = [int(solver.value(variable)) for variable in slots]
        shortage_values = [int(solver.value(variable)) for variable in unserved]
        objective = (chair_cost_scaled * n * added
                     + slot_cost_scaled * sum(slot_values)
                     + shortage_cost_scaled * sum(shortage_values))
        if best is None or objective < best["objective"]:
            best = {"added": added, "slots": slot_values, "objective": objective}
    if best is None:
        raise RuntimeError("OR-Tools CP-SAT did not find a feasible capacity plan.")

    added_chairs = best["added"]
    recommended_chairs = default_chairs + added_chairs
    slot_values = best["slots"]
    daily_plan = []
    for i, day in enumerate(rows):
        extra_h = slot_values[i] * 0.5
        available = recommended_chairs * (float(day["operating_hours"]) + extra_h)
        p50_hours = float(day["p50"]) * (1.0 + uplift) * duration
        p80_hours = float(day["p80"]) * (1.0 + uplift) * duration
        p95_hours = float(day["p95"]) * (1.0 + uplift) * duration
        remaining = max(0.0, p80_hours - available)
        p95_util = p95_hours / available * 100.0 if available > 0 else 0.0
        if remaining > 0.05:
            risk = "capacity_watch"
        elif p95_util > 90.0:
            risk = "high_utilization"
        else:
            risk = "within_reference"
        daily_plan.append({
            "date": day["date"], "weekday": day["weekday"], "extra_hours": round(extra_h), 
            "operating_hours": day["operating_hours"],
            "p50_hours": round(p50_hours, 1), "p80_hours": round(p80_hours, 1), "p95_hours": round(p95_hours, 1),
            "available_hours": round(available, 1),
            "p80_utilization": round(p80_hours / available * 100.0, 1) if available > 0 else 0.0,
            "p95_utilization": round(p95_util, 1),
            "remaining_gap_hours": round(remaining, 1),
            "risk_level": risk,
        })
    total_extra_hours = sum(slot_values) * 0.5
    residual_gap = sum(row["remaining_gap_hours"] for row in daily_plan)
    baseline = evaluate_scenario(payload, {**cfg, "chairs": default_chairs, "extra_hours": 0.0})
    baseline_gap = baseline["gap_p80_hours"]
    incremental_cost = added_chairs * n * CHAIR_DAY_COST_UNITS + total_extra_hours * EXTRA_HOUR_COST_UNITS
    shortage_penalty = residual_gap * SHORTAGE_PENALTY_UNITS_PER_HOUR
    total_p80 = scenario["total_p80_hours"]
    coverage = ((total_p80 - residual_gap) / total_p80 * 100.0) if total_p80 > 0 else 100.0
    extra_days = [{"date": row["date"], "weekday": row["weekday"], "extra_hours": row["extra_hours"],
                   "remaining_gap_hours": row["remaining_gap_hours"], "p95_utilization": row["p95_utilization"]}
                  for row in daily_plan if row["extra_hours"] > 0]
    return {
        "available": True,
        "solver": "Google OR-Tools CP-SAT",
        "solver_status": "OPTIMAL" if all_optimal else "FEASIBLE",
        "solver_wall_time_ms": round(total_wall * 1000.0, 1),
        "candidates_evaluated": max_added + 1,
        "target_quantile": TARGET_QUANTILE,
        "baseline": {
            "chairs": default_chairs,
            "extra_hours": 0.0,
            "gap_p80_hours": baseline_gap,
            "pressure_p95_days": baseline["pressure_p95_days"],
            "avg_p80_utilization": baseline["avg_p80_utilization"],
        },
        "plan": {
            "recommended_chairs": recommended_chairs,
            "added_chairs": added_chairs,
            "total_extra_hours": total_extra_hours,
            "days_with_extra_hours": len(extra_days),
            "extra_hours_by_day": extra_days,
            "residual_gap_p80_hours": round(residual_gap, 1),
            "gap_reduction_vs_baseline_hours": round(max(0.0, baseline_gap - residual_gap), 1),
            "p80_coverage_percent": round(min(100.0, max(0.0, coverage)), 1),
            "incremental_cost_units": round(incremental_cost, 1),
            "shortage_penalty_units": round(shortage_penalty, 1),
            "objective_cost_units": round(incremental_cost + shortage_penalty, 1),
            "daily_plan": daily_plan,
        },
        "cost_assumptions": payload["planning_assumptions"],
    }


def analyse_capacity(payload: dict, request: ScenarioRequest) -> dict:
    cfg = _config_dict(request)
    scenario = evaluate_scenario(payload, cfg)
    optimization = optimise_capacity_plan(payload, cfg)
    bottleneck = build_bottleneck_intelligence(payload, cfg, optimization)
    return {
        "config": cfg,
        "optimizer_available": bool(optimization.get("available")),
        "scenario": scenario,
        "optimization": optimization,
        "bottleneck": bottleneck,
    }


@router.get("/api/healthcare-simulator")
def healthcare_simulator_data(user=Depends(require_roles("viewer", "operator", "reviewer"))):
    return build_simulator_payload()


@router.post("/api/healthcare-simulator/optimize")
def healthcare_simulator_optimize(scenario: ScenarioRequest,
                                  user=Depends(require_roles("viewer", "operator", "reviewer"))):
    return analyse_capacity(build_simulator_payload(), scenario)
