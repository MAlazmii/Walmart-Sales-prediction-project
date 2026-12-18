# Weekly sales forecast benchmark

This standalone comparison asks whether a holiday-aware forecast beats carrying
forward the last known sales amount. It uses Python 3.11 and the standard
library. It runs independently of Flask and never loads the saved MLP. The
original academic model comparison and its scores are outside this benchmark.

## Run from the repository root

Obtain the original [Walmart Store Sales Forecasting training data](https://www.kaggle.com/c/walmart-recruiting-store-sales-forecasting/data)
under its terms. Extract `train.csv` outside the repository and point the
command to your copy. Use the same file and horizon when comparing results.

```sh
python3 benchmarks/weekly_sales.py /path/to/train.csv --holdout-weeks 8
python3 -m unittest discover -s benchmarks -p 'test_*.py' -v
```

The CSV must have exactly the five named columns below, in any order.

| Column | Required values |
| --- | --- |
| Store, Dept | Positive integer identifiers |
| Date | Friday in YYYY-MM-DD format |
| Weekly_Sales | Finite number in sales units, including possible returns |
| IsHoliday | TRUE or FALSE, consistent for each date |

Each store, department and date combination must be unique. Calendar weeks
must be consecutive across the file. Individual series can have gaps.

## Method

The final eight calendar weeks form one holdout by default. All earlier
weeks form the training set, with a minimum of two. Both methods forecast
the entire holdout from the same cutoff. Only the known holiday calendar
and the store and department identifiers are available for future rows.

- **Last observation** uses each store and department's most recent training sale.
- **Holiday regression** fits sales against a binary holiday indicator with an
  intercept for each store and department. The least-squares predictions are
  the two training group means. If a status was never observed, the forecast
  uses the pair's overall training mean.
- For pairs absent from training, both methods use the global training mean.
  The JSON report counts both types of fallback separately.

The report includes split dates, row counts and unweighted mean absolute error
(MAE) in the original sales units. Lower is better. Each observed holdout row
counts once. Missing rows are omitted, with no assumed zero sales. A single
holdout provides limited evidence about performance in other seasons.

The tests use small synthetic examples with hand-checked errors. No full-data
result is claimed here.
