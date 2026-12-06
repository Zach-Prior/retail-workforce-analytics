"""Flag timekeeping records that shouldn't be trusted in labor totals."""
from pathlib import Path

import pandas as pd

MAX_SHIFT_HOURS = 16
REVIEW_PATH = Path("output/flagged_shifts.csv")
TIME_COLS = ["date", "scheduled_start", "scheduled_end", "clock_in", "clock_out"]


def load_shifts(path="data/labor_data.csv"):
    return pd.read_csv(path, parse_dates=TIME_COLS)


def flag_shifts(shifts):
    """Return a copy of shifts with a flag_reason column ("" when the record is clean)."""
    df = shifts.sort_values("shift_id").copy()
    hours = (df["clock_out"] - df["clock_in"]).dt.total_seconds() / 3600

    checks = {
        "missing_clock_out": df["clock_out"].isna(),
        "invalid_duration": (hours < 0) | (hours > MAX_SHIFT_HOURS),
        # every column except shift_id matches an earlier row; keep="first" flags the later shift_id
        "duplicate": df.duplicated(subset=df.columns.drop("shift_id"), keep="first"),
    }

    already_flagged = pd.DataFrame(checks).any(axis=1)
    clean = df[~already_flagged].sort_values(["employee_id", "clock_in", "shift_id"])
    prev_end = clean.groupby("employee_id")["clock_out"].transform(lambda s: s.cummax().shift())
    checks["overlapping_shift"] = (clean["clock_in"] < prev_end).reindex(df.index, fill_value=False)

    flags = pd.DataFrame(checks)
    df["flag_reason"] = flags.apply(lambda row: "; ".join(row.index[row]), axis=1)
    return df


def split_flagged(shifts):
    """Write flagged records to the review file and return (clean, flagged)."""
    df = flag_shifts(shifts)
    is_flagged = df["flag_reason"] != ""
    flagged = df[is_flagged]

    REVIEW_PATH.parent.mkdir(exist_ok=True)
    flagged.to_csv(REVIEW_PATH, index=False)
    return df[~is_flagged].drop(columns="flag_reason"), flagged


if __name__ == "__main__":
    clean, flagged = split_flagged(load_shifts())
    print(f"{len(clean)} clean shifts, {len(flagged)} flagged -> {REVIEW_PATH}\n")
    print(flagged["flag_reason"].value_counts().to_string())
