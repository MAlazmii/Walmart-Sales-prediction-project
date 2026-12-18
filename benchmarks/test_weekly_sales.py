import tempfile
import unittest
from pathlib import Path

from weekly_sales import evaluate

HEADER = "Store,Dept,Date,Weekly_Sales,IsHoliday"
ROWS = [
    "1,1,2024-01-05,10,FALSE",
    "1,1,2024-01-12,40,TRUE",
    "1,1,2024-01-19,20,FALSE",
    "1,1,2024-01-26,16,FALSE",
    "1,1,2024-02-02,36,TRUE",
]


class WeeklySalesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "train.csv"

    def run_data(self, rows, weeks=2):
        self.path.write_text("\n".join([HEADER, *rows]), encoding="utf-8")
        return evaluate(self.path, weeks)

    def test_fixed_origin_and_row_order(self):
        result = self.run_data(ROWS)
        self.assertEqual(result, self.run_data(reversed(ROWS)))
        self.assertEqual(result["train_end"], "2024-01-19")
        self.assertEqual(result["test_start"], "2024-01-26")
        self.assertEqual(result["train_rows"], 3)
        self.assertEqual(result["test_rows"], 2)
        # The two test weeks use [20, 20] versus [15, 40].
        self.assertEqual(result["last_observation_mae"], 10)
        self.assertEqual(result["holiday_regression_mae"], 2.5)

    def test_held_out_values_never_update_forecasts(self):
        rows = ROWS[:3] + ["1,1,2024-01-26,1000,FALSE", "1,1,2024-02-02,15,FALSE"]
        result = self.run_data(rows)
        self.assertEqual(result["holiday_regression_mae"], 985 / 2)
        self.assertEqual(result["last_observation_mae"], (980 + 5) / 2)

    def test_missing_status_and_cold_start_are_scored(self):
        rows = [ROWS[0], ROWS[2].replace("01-19", "01-12"),
                "1,1,2024-01-19,30,TRUE", "2,1,2024-01-19,-5,TRUE"]
        result = self.run_data(rows, weeks=1)
        self.assertEqual(result["test_rows"], 2)
        self.assertEqual(result["cold_start_rows"], 1)
        self.assertEqual(result["unseen_holiday_status_rows"], 1)
        self.assertEqual(result["holiday_regression_mae"], 17.5)
        self.assertEqual(result["last_observation_mae"], 15)

    def test_store_and_department_histories_are_separate(self):
        rows = ROWS + [
            "1,2,2024-01-05,50,FALSE",
            "1,2,2024-01-26,50,FALSE",
            "2,1,2024-01-05,350,FALSE",
            "2,1,2024-01-26,350,FALSE",
        ]
        result = self.run_data(rows)
        self.assertEqual(result["test_rows"], 4)
        self.assertEqual(result["last_observation_mae"], 5)
        self.assertEqual(result["holiday_regression_mae"], 1.25)

    def test_invalid_inputs(self):
        bad_rows = [
            ROWS + [ROWS[0]],
            ROWS + ["2,1,2024-01-05,30,TRUE"],
            ROWS[:1] + ROWS[2:],
            ROWS[:-1] + ["1,1,2024-02-02,nan,TRUE"],
            ROWS[:-1] + ["1,1,2024-02-01,30,TRUE"],
            ROWS[:-1] + ["1,1,2024-02-02,30,maybe"],
            ROWS[:-1] + ["1,1,2024-02-02,30"],
        ]
        for rows in bad_rows:
            with self.subTest(last=rows[-1]), self.assertRaises(ValueError):
                self.run_data(rows)
        for weeks in [0, -1, 4]:
            with self.assertRaises(ValueError):
                self.run_data(ROWS, weeks)
        self.path.write_text("Store,Dept,Date,IsHoliday\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            evaluate(self.path)
