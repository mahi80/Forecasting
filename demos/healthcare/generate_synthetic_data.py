"""Generate deterministic, synthetic infusion-centre operational time series."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def generate(days: int = 900, seed: int = 42) -> pd.DataFrame:
    if days < 120:
        raise ValueError("Use at least 120 days to support lagged features and holdout evaluation.")

    rng = np.random.default_rng(seed)
    dates = pd.date_range("2023-01-01", periods=days, freq="D")
    dow = dates.dayofweek.to_numpy()
    doy = dates.dayofyear.to_numpy()
    trend = np.arange(days) / max(days, 1)

    weekday_factor = np.select(
        [dow == 6, dow == 5, dow == 0],
        [0.12, 0.58, 1.08],
        default=1.0,
    )
    seasonal = 1.0 + 0.09 * np.sin(2 * np.pi * doy / 365.25)
    oncology_share = np.clip(0.62 + 0.045 * np.sin(2 * np.pi * doy / 180) + rng.normal(0, 0.018, days), 0.48, 0.78)
    base = (48 + 7 * trend) * weekday_factor * seasonal
    scheduled = np.maximum(0, np.rint(base + rng.normal(0, 3.2, days))).astype(int)

    # A small set of synthetic public-holiday-like low-volume days.
    is_holiday = ((dates.month == 1) & (dates.day == 1)) | ((dates.month == 12) & (dates.day == 25))
    scheduled = np.where(is_holiday, np.rint(scheduled * 0.55), scheduled).astype(int)

    cancellation_rate = np.clip(0.075 + 0.012 * np.sin(2 * np.pi * doy / 365.25) + rng.normal(0, 0.012, days), 0.025, 0.16)
    cancellations = np.minimum(scheduled, np.rint(scheduled * cancellation_rate).astype(int))
    attended = np.maximum(0, scheduled - cancellations + rng.integers(-1, 2, days))
    attended = np.minimum(attended, scheduled)

    avg_duration = np.clip(2.25 + 0.7 * oncology_share + rng.normal(0, 0.10, days), 2.0, 3.3)
    staffed_chairs = np.clip(np.rint(11 + 1.2 * np.sin(2 * np.pi * np.arange(days) / 14) + rng.normal(0, 0.7, days)), 8, 14).astype(int)
    operating_hours = np.where(dow >= 5, 6.0, 9.0)
    available_chair_hours = staffed_chairs * operating_hours
    chair_hours_used = attended * avg_duration

    return pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "scheduled_appointments": scheduled,
        "attended_visits": attended,
        "cancellations": cancellations,
        "oncology_share": np.round(oncology_share, 4),
        "avg_duration_hours": np.round(avg_duration, 3),
        "staffed_chairs": staffed_chairs,
        "available_chair_hours": np.round(available_chair_hours, 2),
        "chair_hours_used": np.round(chair_hours_used, 2),
        "day_of_week": dow,
        "is_holiday": is_holiday.astype(int),
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/healthcare_demo.csv")
    parser.add_argument("--days", type=int, default=900)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    frame = generate(args.days, args.seed)
    frame.to_csv(output, index=False)
    print(f"Wrote {len(frame)} synthetic daily rows to {output}")


if __name__ == "__main__":
    main()
