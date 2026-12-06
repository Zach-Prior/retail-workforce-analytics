from pathlib import Path

import pandas as pd

from validate import REVIEW_PATH, load_shifts, split_flagged

OT_THRESHOLD = 40
OT_MULTIPLIER = 1.5
OUTPUT_DIR = Path("output")


def to_cents(dollars):
    """Round to the cent, halves up (payroll convention; pandas .round() rounds halves to even).

    The 1e-6-cent nudge makes true half-cents stored as ...4999 round up. Costs here move in
    steps of 1/60 cent, so it can't change any value that isn't a true half.
    """
    return ((dollars * 100 + 0.5 + 1e-6) // 1) / 100


def add_hours_and_cost(df, kind, start_col, end_col):
    """Add {kind}_hours, {kind}_ot_hours and {kind}_cost columns.

    Overtime is the time worked past the 40th hour of the employee's week, in the order
    the shifts happened, so it lands on the day it was actually incurred.
    """
    df = df.sort_values(["employee_id", start_col])
    hours = (df[end_col] - df[start_col]).dt.total_seconds() / 3600
    week_to_date = hours.groupby([df["employee_id"], df["week"]]).cumsum()
    ot_hours = (week_to_date - OT_THRESHOLD).clip(lower=0).clip(upper=hours)

    df[f"{kind}_hours"] = hours
    df[f"{kind}_ot_hours"] = ot_hours
    # The only place dollars are rounded: each shift is costed in whole cents, so every
    # total built from shifts (by department, day, week, or in a pivot) agrees to the cent.
    df[f"{kind}_cost"] = to_cents((hours + ot_hours * (OT_MULTIPLIER - 1)) * df["hourly_rate"])
    return df


def summarize(labor, by):
    totals = labor.groupby(by)[[
        "scheduled_hours", "actual_hours", "hours_variance",
        "scheduled_ot_hours", "actual_ot_hours",
        "scheduled_cost", "actual_cost", "cost_variance",
    ]].sum()
    totals["cost_variance_pct"] = totals["cost_variance"] / totals["scheduled_cost"] * 100
    return totals.round(2)


clean, flagged = split_flagged(load_shifts())
employees = pd.read_csv("data/employees.csv")
labor = clean.merge(employees, on="employee_id", how="left", validate="many_to_one")

labor["week"] = labor["date"] - pd.to_timedelta(labor["date"].dt.weekday, unit="D")  # Monday
labor = add_hours_and_cost(labor, "scheduled", "scheduled_start", "scheduled_end")
labor = add_hours_and_cost(labor, "actual", "clock_in", "clock_out")
labor["hours_variance"] = labor["actual_hours"] - labor["scheduled_hours"]
# already whole cents; round() only clears float noise like 3.7699999999
labor["cost_variance"] = (labor["actual_cost"] - labor["scheduled_cost"]).round(2)

labor.sort_values("shift_id").to_csv(OUTPUT_DIR / "clean_shifts.csv", index=False)

print(f"Excluded {len(flagged)} flagged shifts (see {REVIEW_PATH}), analyzing {len(labor)}\n")

pd.set_option("display.width", 200)
for name, by in [("department", "department"), ("day", "date"), ("week", "week")]:
    table = summarize(labor, by)
    table.to_csv(OUTPUT_DIR / f"summary_by_{name}.csv")
    print(f"=== By {name} ===\n{table.to_string()}\n")
