from pathlib import Path

import pandas as pd
import pytest

from validate import TIME_COLS, flag_shifts, load_shifts

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def real_flags():
    return flag_shifts(load_shifts(DATA_DIR / "labor_data.csv"))


@pytest.fixture(scope="module")
def injected():
    return pd.read_csv(DATA_DIR / "injected_errors.csv")


def make_shifts(rows):
    """Build a shifts DataFrame from (shift_id, employee_id, start, end, clock_in, clock_out).

    Times are "HH:MM" on 2026-11-02; clock_out may be None.
    """
    day = "2026-11-02"
    df = pd.DataFrame(
        [
            {
                "shift_id": sid,
                "employee_id": emp,
                "date": day,
                "scheduled_start": f"{day} {start}",
                "scheduled_end": f"{day} {end}",
                "clock_in": f"{day} {cin}",
                "clock_out": f"{day} {cout}" if cout else None,
            }
            for sid, emp, start, end, cin, cout in rows
        ]
    )
    for col in TIME_COLS:
        df[col] = pd.to_datetime(df[col])
    return df


def reasons(flagged):
    return dict(zip(flagged["shift_id"], flagged["flag_reason"]))


def test_flags_match_injected_errors(real_flags, injected):
    got = reasons(real_flags[real_flags["flag_reason"] != ""])
    expected = dict(zip(injected["shift_id"], injected["error_type"]))
    assert got == expected


def test_clean_shifts_not_flagged(real_flags, injected):
    clean = real_flags[~real_flags["shift_id"].isin(injected["shift_id"])]
    assert (clean["flag_reason"] == "").all(), clean.loc[clean["flag_reason"] != "", "shift_id"].tolist()

    # Rerun on the clean shifts alone, so no bad record is present to mask a false flag
    reflagged = flag_shifts(clean.drop(columns="flag_reason"))
    assert (reflagged["flag_reason"] == "").all()


def test_hand_made_examples():
    shifts = make_shifts([
        (1, "E1", "09:00", "17:00", "09:00", "17:00"),   # clean
        (2, "E2", "09:00", "17:00", "09:00", None),      # missing clock-out
        (3, "E3", "09:00", "17:00", "09:00", "08:00"),   # clock-out before clock-in
        (4, "E4", "06:00", "23:00", "06:00", "23:00"),   # 17 hours
        (5, "E5", "09:00", "17:00", "09:02", "17:01"),   # original
        (6, "E5", "09:00", "17:00", "09:02", "17:01"),   # exact duplicate of 5
        (7, "E6", "09:00", "17:00", "09:00", "17:00"),   # earlier shift
        (8, "E6", "12:00", "18:00", "12:00", "18:00"),   # starts inside 7
        (9, "E7", "06:00", "22:00", "06:00", "22:00"),   # exactly 16 hours: allowed
        (10, "E8", "09:00", "13:00", "09:00", "13:00"),  # back-to-back shifts
        (11, "E8", "13:00", "17:00", "13:00", "17:00"),  # touching is not overlapping
    ])
    assert reasons(flag_shifts(shifts)) == {
        1: "",
        2: "missing_clock_out",
        3: "invalid_duration",
        4: "invalid_duration",
        5: "",
        6: "duplicate",
        7: "",
        8: "overlapping_shift",
        9: "",
        10: "",
        11: "",
    }


def test_duplicates_not_flagged_as_overlaps(real_flags):
    dupes = real_flags[real_flags["flag_reason"].str.contains("duplicate")]
    assert len(dupes) > 0
    assert (dupes["flag_reason"] == "duplicate").all()

    # B overlaps A, and C is an exact copy of B, so C overlaps both A and B
    shifts = make_shifts([
        (1, "E1", "09:00", "17:00", "09:00", "17:00"),  # A
        (2, "E1", "12:00", "18:00", "12:00", "18:00"),  # B
        (3, "E1", "12:00", "18:00", "12:00", "18:00"),  # C
    ])
    assert reasons(flag_shifts(shifts)) == {1: "", 2: "overlapping_shift", 3: "duplicate"}
