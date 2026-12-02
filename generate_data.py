import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

random.seed(42)  # same "random" data on every run

START_DATE = datetime(2026, 11, 2)  # a Monday
NUM_DAYS = 28
EMPLOYEES_PER_DEPT = 10

# Hourly pay for each job, these are fictional numbers
PAY_RANGES = {
    "Front End": (15.50, 18.50),
    "Grocery": (16.00, 19.50),
    "Produce": (16.00, 19.00),
    "Helping Hands": (15.00, 17.00),
    "Prepared Foods": (16.50, 20.00),
}

employees = []
for dept, (low, high) in PAY_RANGES.items():
    for _ in range(EMPLOYEES_PER_DEPT):
        employees.append({
            "employee_id": f"E{len(employees) + 1:03d}",
            "department": dept,
            "hourly_rate": round(random.uniform(low, high), 2),
        })

shifts = []
for week in range(NUM_DAYS // 7):
    for emp in employees:
        # simulating every employee working 3 to 5 days a week
        for day in random.sample(range(7), random.randint(3, 5)):
            date = START_DATE + timedelta(days=week * 7 + day)
            start = date.replace(hour=random.randint(7, 13))
            end = start + timedelta(hours=random.choice([4, 6, 8]))

            # to simulate how people don't always clock in/out exactly on time
            clock_in = start + timedelta(minutes=random.randint(-5, 7))
            clock_out = end + timedelta(minutes=random.randint(-7, 10))

            if emp["department"] == "Helping Hands":
                clock_out += timedelta(minutes=random.randint(10, 60))
            if date.weekday() >= 5:
                clock_out += timedelta(minutes=random.randint(0, 25))

            shifts.append({
                "employee_id": emp["employee_id"],
                "date": date.date(),
                "scheduled_start": start,
                "scheduled_end": end,
                "clock_in": clock_in,
                "clock_out": clock_out,
            })

shifts_df = pd.DataFrame(shifts).sort_values(["date", "employee_id"])
shifts_df.insert(0, "shift_id", range(1, len(shifts_df) + 1))

Path("data").mkdir(exist_ok=True)
pd.DataFrame(employees).to_csv("data/employees.csv", index=False)
shifts_df.to_csv("data/labor_data.csv", index=False)
print(f"{len(employees)} employees, {len(shifts_df)} shifts")