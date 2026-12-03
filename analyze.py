import pandas as pd

employees = pd.read_csv("data/employees.csv")
shifts = pd.read_csv(
    "data/labor_data.csv",
    parse_dates=["date", "scheduled_start", "scheduled_end", "clock_in", "clock_out"],
)

labor = shifts.merge(employees, on="employee_id", how="left", validate="many_to_one")

print(f"Rows: {len(labor)}\n")
print("Column types:")
print(labor.dtypes.to_string())
print("\nMissing values per column:")
print(labor.isna().sum().to_string())
