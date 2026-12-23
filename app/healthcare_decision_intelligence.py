"""Synthetic operational decision intelligence for the InfusionIQ showcase.

All rates, costs and constraints are illustrative configuration defaults. The
optimiser is a capacity-mix planning aid, not a clinical decision system.
"""
from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np

from .healthcare_flow_simulation import build_flow_simulation


DEFAULT_COSTS = {
    "chair_hour": 42.0,
    "nurse_hour": 48.0,
    "pharmacy_station_hour": 36.0,
    "overtime_hour": 72.0,
    "contribution_per_completed_visit": 185.0,
}
DEFAULT_CAPACITY = {
    "max_extra_chairs": 4,
    "max_extra_nurses": 4,
    "max_extra_pharmacy": 2,
    "budget_per_day": 1800.0,
}

# Illustrative 9-hour operating-day basis for incremental resource costs.
COST_BASIS_HOURS_PER_DAY = 9.0
# Candidate search simulates each feasible mix with the minimum allowed
# replications (5) to keep the interactive endpoint responsive; the baseline
# and paired recommended policy use the caller's full replication count.
SEARCH_MAX_REPLICATIONS = 5
OBJECTIVE_TEXT = "Minimise mean waiting minutes + 1% of incremental daily cost (resources + overtime)"


def _policy_cost(
    chairs: int, nurses: int, pharmacy: int, hours: float, costs: dict[str, float]
) -> float:
    return (
        chairs * hours * costs["chair_hour"]
        + nurses * hours * costs["nurse_hour"]
        + pharmacy * hours * costs["pharmacy_station_hour"]
    )


def _public_policy(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key != "simulation"}


def _optimise_capacity_mix(
    baseline: dict[str, Any],
    *,
    demand_multiplier: float,
    costs: dict[str, float],
    constraints: dict[str, float],
    replications: int,
    seed: int,
) -> dict[str, Any]:
    """Small integer capacity-mix optimisation with a transparent exhaustive fallback.

    OR-Tools CP-SAT is used when installed to select the minimum-scoring
    feasible candidate from the simulated set. The fallback enumerates the same
    bounded integer decision space and picks the same minimum, so the demo
    remains runnable everywhere.
    """
    base = baseline["assumptions"]
    candidates: list[dict[str, Any]] = []
    for extra_chairs, extra_nurses, extra_pharmacy in product(
        range(int(constraints["max_extra_chairs"]) + 1),
        range(int(constraints["max_extra_nurses"]) + 1),
        range(int(constraints["max_extra_pharmacy"]) + 1),
    ):
        cost = _policy_cost(
            extra_chairs, extra_nurses, extra_pharmacy, COST_BASIS_HOURS_PER_DAY, costs
        )
        if cost > constraints["budget_per_day"]:
            continue
        # Resource additions are bounded and the same seeds are used for paired comparisons.
        result = build_flow_simulation(
            chairs=base["chairs"] + extra_chairs,
            nurses=base["nurses"] + extra_nurses,
            pharmacists=base["pharmacists"] + extra_pharmacy,
            demand_multiplier=demand_multiplier,
            duration_multiplier=base["duration_multiplier"],
            extra_operating_hours=base["extra_operating_hours"],
            replications=replications,
            seed=seed,
        )
        wait = result["summary"]["mean_wait_minutes"]
        overtime = result["summary"]["mean_overtime_hours_per_day"]
        completed = result["summary"]["mean_daily_throughput"]
        overtime_cost = overtime * costs["overtime_hour"]
        candidates.append({
            "extra_chairs": extra_chairs,
            "extra_nurses": extra_nurses,
            "extra_pharmacy_stations": extra_pharmacy,
            "incremental_cost_per_day": round(cost, 2),
            "estimated_overtime_cost_per_day": round(overtime_cost, 2),
            "mean_wait_minutes": wait,
            "mean_daily_throughput": completed,
            "objective_score": round(wait * 1.0 + (cost + overtime_cost) / 100.0, 3),
            "simulation": result,
        })
    if not candidates:
        candidates = [{
            "extra_chairs": 0,
            "extra_nurses": 0,
            "extra_pharmacy_stations": 0,
            "incremental_cost_per_day": 0.0,
            "estimated_overtime_cost_per_day": 0.0,
            "mean_wait_minutes": baseline["summary"]["mean_wait_minutes"],
            "mean_daily_throughput": baseline["summary"]["mean_daily_throughput"],
            "objective_score": 999999.0,
            "simulation": baseline,
        }]
    candidates.sort(key=lambda row: (
        row["objective_score"],
        row["incremental_cost_per_day"],
        row["extra_chairs"],
        row["extra_nurses"],
        row["extra_pharmacy_stations"],
    ))
    winner = candidates[0]
    try:
        from ortools.sat.python import cp_model  # type: ignore
        solver_label = "CP-SAT validated against simulation candidate set"
        # Integer decision variables select the lowest-scoring feasible candidate.
        model = cp_model.CpModel()
        picks = [model.NewBoolVar(f"policy_{i}") for i in range(len(candidates))]
        model.Add(sum(picks) == 1)
        # The trailing index is a deterministic tie-break for equal scores.
        model.Minimize(sum(
            (int(round(row["objective_score"] * 1000)) * 1000 + index) * picks[index]
            for index, row in enumerate(candidates)
        ))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 2.0
        if solver.Solve(model) in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            winner = candidates[next(i for i, pick in enumerate(picks) if solver.Value(pick))]
    except ImportError:
        solver_label = "Deterministic bounded integer search (OR-Tools not installed)"
    return {
        "solver": solver_label,
        "objective": OBJECTIVE_TEXT,
        "feasible_policy_count": len(candidates),
        "recommended_policy": _public_policy(winner),
        "ranked_alternatives": [_public_policy(row) for row in candidates[:5]],
    }


def build_decision_intelligence(
    *,
    chairs: int | None = None,
    nurses: int = 8,
    pharmacists: int = 2,
    demand_multiplier: float = 1.0,
    duration_multiplier: float = 1.0,
    extra_operating_hours: float = 0.0,
    replications: int = 10,
    seed: int = 42,
    cost_overrides: dict[str, float] | None = None,
    budget_per_day: float = 1800.0,
    one_time_setup_cost: float = 5000.0,
) -> dict[str, Any]:
    costs = {
        key: float(np.clip(value, 0, 10000))
        for key, value in {**DEFAULT_COSTS, **(cost_overrides or {})}.items()
        if key in DEFAULT_COSTS
    }
    constraints = {**DEFAULT_CAPACITY, "budget_per_day": float(np.clip(budget_per_day, 0, 10000))}
    setup_cost = float(np.clip(one_time_setup_cost, 0, 1000000))
    base_replications = int(np.clip(replications, 5, 30))
    # Candidate search stays bounded at SEARCH_MAX_REPLICATIONS so the
    # interactive endpoint remains responsive. Paired outcomes below are
    # re-simulated with the full baseline replication count.
    search_replications = int(np.clip(base_replications, 5, SEARCH_MAX_REPLICATIONS))
    baseline = build_flow_simulation(
        chairs=chairs, nurses=nurses, pharmacists=pharmacists,
        demand_multiplier=demand_multiplier, duration_multiplier=duration_multiplier,
        extra_operating_hours=extra_operating_hours, replications=base_replications,
        seed=seed,
    )
    base = baseline["assumptions"]
    daily = baseline["daily"]
    peak = max(daily, key=lambda row: row["mean_wait_minutes"])
    bottlenecks = [
        ("Assessment", baseline["summary"]["assessment_queue_minutes"]),
        ("Pharmacy preparation", baseline["summary"]["pharmacy_queue_minutes"]),
        ("Infusion chair / nurse synchronisation", baseline["summary"]["chair_queue_minutes"]),
    ]
    bottlenecks.sort(key=lambda item: item[1], reverse=True)
    risk = (
        "HIGH"
        if peak["p90_wait_minutes"] >= 90 or peak["overtime_hours"] >= 2
        else "WATCH"
        if peak["p90_wait_minutes"] >= 45
        else "MODERATE"
    )
    recommendation = {
        "risk_level": risk,
        "peak_date": peak["date"],
        "peak_p90_wait_minutes": peak["p90_wait_minutes"],
        "primary_bottleneck": bottlenecks[0][0],
        "bottleneck_wait_minutes": round(bottlenecks[0][1], 1),
        "explanation": (
            f"{bottlenecks[0][0]} has the largest modelled average queue delay "
            f"({bottlenecks[0][1]:.1f} minutes). The highest projected daily P90 wait "
            f"is {peak['p90_wait_minutes']:.1f} minutes on {peak['date']}."
        ),
        "actions_to_test": [
            "Re-time appointment arrivals to smooth the modelled peak.",
            "Test additional capacity at the primary bottleneck.",
            "Review staffing and pharmacy readiness against the planned treatment mix.",
        ],
    }
    optimisation = _optimise_capacity_mix(
        baseline, demand_multiplier=base["demand_multiplier"], costs=costs,
        constraints=constraints, replications=search_replications, seed=seed,
    )
    chosen = optimisation["recommended_policy"]
    # The recommended policy excludes the embedded simulation payload; re-simulate
    # it with the baseline replication count for paired outcome deltas.
    alternative = build_flow_simulation(
        chairs=base["chairs"] + chosen["extra_chairs"],
        nurses=base["nurses"] + chosen["extra_nurses"],
        pharmacists=base["pharmacists"] + chosen["extra_pharmacy_stations"],
        demand_multiplier=base["demand_multiplier"],
        duration_multiplier=base["duration_multiplier"],
        extra_operating_hours=base["extra_operating_hours"],
        replications=base_replications,
        seed=seed,
    )
    base_wait = baseline["summary"]["mean_wait_minutes"]
    alt_wait = alternative["summary"]["mean_wait_minutes"]
    base_throughput = baseline["summary"]["mean_daily_throughput"]
    alt_throughput = alternative["summary"]["mean_daily_throughput"]
    baseline_overtime_cost = (
        baseline["summary"]["mean_overtime_hours_per_day"] * costs["overtime_hour"]
    )
    alternative_overtime_cost = (
        alternative["summary"]["mean_overtime_hours_per_day"] * costs["overtime_hour"]
    )
    incremental_overtime_cost = alternative_overtime_cost - baseline_overtime_cost
    incremental_cost = chosen["incremental_cost_per_day"] + incremental_overtime_cost
    incremental_visits = max(0.0, alt_throughput - base_throughput)
    contribution = incremental_visits * costs["contribution_per_completed_visit"]
    net_daily = contribution - incremental_cost
    financial = {
        "currency": "USD",
        "incremental_operating_cost_per_day": round(incremental_cost, 2),
        "estimated_incremental_contribution_per_day": round(contribution, 2),
        "estimated_overtime_cost_delta_per_day": round(incremental_overtime_cost, 2),
        "estimated_net_impact_per_day": round(net_daily, 2),
        "one_time_setup_cost": setup_cost,
        "estimated_payback_days": (
            round(setup_cost / net_daily, 1)
            if net_daily > 0 and setup_cost > 0
            else (0.0 if setup_cost == 0 and net_daily > 0 else None)
        ),
        "assumptions": costs,
        "note": (
            "Illustrative planning economics only. Replace every rate with facility "
            "finance-approved costs and contribution margins; no revenue is guaranteed."
        ),
    }
    return {
        "data_label": "Synthetic operational scenario",
        "synthetic_profile": baseline.get("synthetic_profile", {}),
        "baseline": {
            "mean_wait_minutes": base_wait,
            "p90_wait_minutes": baseline["summary"]["p90_wait_minutes"],
            "mean_daily_throughput": base_throughput,
            "mean_overtime_hours_per_day": baseline["summary"]["mean_overtime_hours_per_day"],
        },
        "risk_assessment": recommendation,
        "bottlenecks": [
            {"stage": name, "mean_queue_minutes": round(value, 1)}
            for name, value in bottlenecks
        ],
        "optimisation": optimisation,
        "impact": {
            "mean_wait_minutes_delta": round(alt_wait - base_wait, 1),
            "throughput_delta_per_day": round(alt_throughput - base_throughput, 1),
        },
        "financial": financial,
        "model_trust": {
            "data_status": "SYNTHETIC — NOT FACILITY CALIBRATED",
            "replications": base_replications,
            "search_replications": search_replications,
            "seed": base["seed"],
            "reproducible": True,
            "validation_required": [
                "Compare arrival/service distributions with de-identified facility history",
                "Backtest waiting and throughput on held-out weeks",
                "Review assumptions with infusion operations, nursing and pharmacy leads",
                "Calibrate cost rates with finance",
            ],
        },
    }
