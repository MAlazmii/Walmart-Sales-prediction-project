"""Fixed-origin weekly sales evaluation using only the Python standard library."""

import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean

COLUMNS = {"Store", "Dept", "Date", "Weekly_Sales", "IsHoliday"}


def read_sales(path):
    """Return a calendar of store/department sales and known holiday flags."""
    sales = defaultdict(dict)
    holidays = {}
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(COLUMNS) or set(fields) != COLUMNS:
            raise ValueError("Expected the five columns of the original Walmart train.csv")
        for row in reader:
            try:
                pair = int(row["Store"]), int(row["Dept"])
                day = date.fromisoformat(row["Date"])
                value = float(row["Weekly_Sales"])
                holiday = {"true": True, "false": False}[row["IsHoliday"].strip().lower()]
                if (None in row or min(pair) < 1 or not math.isfinite(value)
                        or day.weekday() != 4 or day.isoformat() != row["Date"]):
                    raise ValueError
            except (KeyError, AttributeError, TypeError, ValueError) as exc:
                raise ValueError(f"Invalid weekly sales row at line {reader.line_num}") from exc
            if pair in sales[day]:
                raise ValueError(f"Duplicate store/department/week at line {reader.line_num}")
            if holidays.setdefault(day, holiday) != holiday:
                raise ValueError(f"Inconsistent holiday flags on {day}")
            sales[day][pair] = value
    return sales, holidays


def evaluate(path, holdout_weeks=8):
    sales, holidays = read_sales(path)
    dates = sorted(sales)
    if not 1 <= holdout_weeks <= len(dates) - 2:
        raise ValueError("Use at least one holdout week and leave at least two training weeks")
    if any(b - a != timedelta(weeks=1) for a, b in zip(dates, dates[1:])):
        raise ValueError("The dataset has a missing calendar week")
    train, test = dates[:-holdout_weeks], dates[-holdout_weeks:]

    # For a binary predictor, OLS with an intercept fits the two group means.
    grouped = defaultdict(list)
    latest = {}
    for day in train:
        for pair, value in sales[day].items():
            latest[pair] = value
            grouped[pair, holidays[day]].append(value)
    fitted = {key: mean(values) for key, values in grouped.items()}
    global_mean = mean(value for values in grouped.values() for value in values)

    baseline_errors, model_errors = [], []
    cold_start = missing_flag = 0
    for day in test:
        for pair, actual in sorted(sales[day].items()):
            baseline = latest.get(pair, global_mean)
            key = pair, holidays[day]
            if pair not in latest:
                cold_start += 1
                prediction = global_mean
            elif key not in fitted:
                missing_flag += 1
                prediction = fitted[pair, not holidays[day]]
            else:
                prediction = fitted[key]
            baseline_errors.append(abs(actual - baseline))
            model_errors.append(abs(actual - prediction))

    return {
        "train_start": train[0].isoformat(),
        "train_end": train[-1].isoformat(),
        "test_start": test[0].isoformat(),
        "test_end": test[-1].isoformat(),
        "train_rows": sum(len(sales[day]) for day in train),
        "test_rows": len(model_errors),
        "cold_start_rows": cold_start,
        "unseen_holiday_status_rows": missing_flag,
        "last_observation_mae": mean(baseline_errors),
        "holiday_regression_mae": mean(model_errors),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="Path to the unmodified Walmart train.csv")
    parser.add_argument("--holdout-weeks", type=int, default=8)
    args = parser.parse_args()
    try:
        report = evaluate(args.csv, args.holdout_weeks)
    except (OSError, ValueError, csv.Error, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, allow_nan=False))
