"""Build reports/workforce_report.xlsx from the CSVs analyze.py writes to output/."""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

OUTPUT_DIR = Path("output")
REPORT_PATH = Path("reports/workforce_report.xlsx")

DATE_COLS = ["date", "week"]
DATETIME_COLS = ["scheduled_start", "scheduled_end", "clock_in", "clock_out"]
FMT_HOURS = "#,##0.00"
FMT_MONEY = '"$"#,##0.00'
FMT_PCT = "0.0%"
FMT_DATE = "yyyy-mm-dd"
FMT_DATETIME = "yyyy-mm-dd hh:mm"


def read(name):
    df = pd.read_csv(OUTPUT_DIR / name)
    for col in df.columns.intersection(DATE_COLS + DATETIME_COLS):
        df[col] = pd.to_datetime(df[col])
    return df


def number_format(col):
    if col in DATE_COLS:
        return FMT_DATE
    if col in DATETIME_COLS:
        return FMT_DATETIME
    if col.endswith("pct"):
        return FMT_PCT
    if col.endswith(("cost", "rate", "variance")) and "hours" not in col:
        return FMT_MONEY
    if "hours" in col:
        return FMT_HOURS
    return None


def write_rows(ws, df, formats=None):
    """Write df with a bold, frozen header row; return the last data row number."""
    formats = formats or {}
    ws.append([c.replace("_", " ").title() for c in df.columns])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.freeze_panes = "A2"

    for row in df.astype(object).where(df.notna(), None).itertuples(index=False):
        ws.append(list(row))

    for i, col in enumerate(df.columns, start=1):
        fmt = formats.get(col, number_format(col))
        letter = get_column_letter(i)
        if fmt:
            for cell in ws[letter][1:]:
                cell.number_format = fmt
        longest = max([len(str(ws.cell(1, i).value))] + [len(str(v)) for v in df[col].head(200)])
        ws.column_dimensions[letter].width = min(max(longest, 10) + 2, 40)
    return len(df) + 1


def show_axes(chart):
    chart.x_axis.delete = False
    chart.y_axis.delete = False


def summary_sheet(ws, dept):
    # A dept, B sched hrs, C actual hrs, D hrs var, E hrs var %,
    # F sched cost, G actual cost, H cost var, I cost var %   (D, E, H, I filled with formulas)
    df = dept[["department", "scheduled_hours", "actual_hours"]].assign(
        hours_variance=None, hours_variance_pct=None,
        scheduled_cost=dept["scheduled_cost"], actual_cost=dept["actual_cost"],
        cost_variance=None, cost_variance_pct=None,
    )
    last = write_rows(ws, df, formats={"hours_variance": FMT_HOURS})
    total = last + 1
    ws.cell(total, 1, "Total")
    for col in "BCFG":
        ws[f"{col}{total}"] = f"=SUM({col}2:{col}{last})"

    for r in range(2, total + 1):
        ws[f"D{r}"] = f"=C{r}-B{r}"
        ws[f"E{r}"] = f'=IF(B{r}=0,"",D{r}/B{r})'
        ws[f"H{r}"] = f"=G{r}-F{r}"
        ws[f"I{r}"] = f'=IF(F{r}=0,"",H{r}/F{r})'
        for col, fmt in zip("BCDEFGHI", [FMT_HOURS] * 3 + [FMT_PCT] + [FMT_MONEY] * 3 + [FMT_PCT]):
            ws[f"{col}{r}"].number_format = fmt
    for cell in ws[total]:
        cell.font = Font(bold=True)
    for col in "BCDEFGHI":
        ws.column_dimensions[col].width = 18


def daily_sheet(ws, day):
    df = day[["date", "scheduled_cost", "actual_cost"]]
    last = write_rows(ws, df)
    ws["D1"] = "Cost Variance"
    ws["D1"].font = Font(bold=True)
    ws.column_dimensions["D"].width = 16
    for r in range(2, last + 1):
        ws[f"D{r}"] = f"=C{r}-B{r}"
        ws[f"D{r}"].number_format = FMT_MONEY

    chart = LineChart()
    chart.title = "Daily Labor Cost: Scheduled vs Actual"
    chart.y_axis.title = "Cost ($)"
    chart.y_axis.number_format = '"$"#,##0'
    chart.x_axis.number_format = "mmm d"
    chart.add_data(Reference(ws, min_col=2, max_col=3, min_row=1, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=last))
    chart.width, chart.height = 26, 12
    show_axes(chart)
    ws.add_chart(chart, "F2")


def departments_sheet(ws, dept):
    last = write_rows(ws, dept[["department", "scheduled_hours", "actual_hours"]])

    chart = BarChart()
    chart.type = "col"
    chart.title = "Hours by Department: Scheduled vs Actual"
    chart.y_axis.title = "Hours"
    chart.add_data(Reference(ws, min_col=2, max_col=3, min_row=1, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=last))
    chart.width, chart.height = 20, 11
    show_axes(chart)
    ws.add_chart(chart, "E2")


def clean_sheet(ws, shifts):
    last = write_rows(ws, shifts, formats={"shift_id": None})
    table = Table(displayName="CleanShifts", ref=f"A1:{get_column_letter(shifts.shape[1])}{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)


def cents(values):
    return (values * 100).round().astype(int)


def check_dollars(shifts, dept, day):
    """Stop if the summary CSVs' dollars don't match the shift-level data to the cent."""
    cost_cols = ["scheduled_cost", "actual_cost"]
    # Group totals can each be right while their sum is off by cents if shifts carry
    # fractions of a cent, so require whole cents at the shift level first.
    if ((shifts[cost_cols] * 100 - cents(shifts[cost_cols])).abs() > 1e-6).any().any():
        raise ValueError("Shift costs in clean_shifts.csv aren't whole cents; rerun analyze.py")
    for summary, key in [(dept, "department"), (day, "date")]:
        from_shifts = cents(shifts.groupby(key)[cost_cols].sum())
        from_summary = cents(summary.set_index(key)[cost_cols])
        if not from_shifts.equals(from_summary):
            raise ValueError(f"Cost totals by {key} don't match clean_shifts.csv; rerun analyze.py")


def main():
    dept = read("summary_by_department.csv")
    day = read("summary_by_day.csv")
    flagged = read("flagged_shifts.csv")
    shifts = read("clean_shifts.csv")
    check_dollars(shifts, dept, day)
    shifts.insert(shifts.columns.get_loc("week") + 1, "weekday", shifts["date"].dt.strftime("%a"))
    flagged = flagged[["flag_reason"] + [c for c in flagged.columns if c != "flag_reason"]]

    wb = Workbook()
    summary_sheet(wb.active, dept)
    wb.active.title = "Summary"
    daily_sheet(wb.create_sheet("Daily"), day)
    departments_sheet(wb.create_sheet("Departments"), dept)
    write_rows(wb.create_sheet("Flagged Records"), flagged)
    clean_sheet(wb.create_sheet("Clean Data"), shifts)

    wb.calculation.fullCalcOnLoad = True
    REPORT_PATH.parent.mkdir(exist_ok=True)
    wb.save(REPORT_PATH)
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
