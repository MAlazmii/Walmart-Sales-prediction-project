# Walmart Sales Prediction

A local Flask application for exploring weekly sales forecasts by store and department. The browser sends 14 named features to the API. The API orders each row using the saved regression model’s training columns. A separate lookup shows the last observed weekly sales for a store and department. The dataset contains no stock counts.

[Flask API](flask_model_server.py) · [API tests](tests/test_api.py) · [Saved-model tests](tests/test_saved_model.py) · [Browser tests](tests/frontend.test.cjs) · [Example request](#prediction-example) · [Model comparison](#original-model-comparison) · [Offline benchmark](benchmarks/README.md)

<img src="docs/forecast-panel.png" width="430" alt="The 2024 prototype showing an example weekly sales forecast of $53,920.">

*Weekly sales panel from the 2024 prototype. The displayed amount illustrates the interface.*

## How it works

```mermaid
flowchart TD
    UI["Browser forms"] --> API["Flask API"]
    API -->|POST /predict| Check["Validate 14 features"]
    Check --> Model["Saved regressor"]
    API -->|GET /get_data| Filter["Filter by store and department"]
    Filter --> CSV["Local CSV"]
    API -->|POST /send-email| Mail["Optional email delivery"]
    Mail --> SMTP["SMTP disabled by default"]
```

The sales lookup works independently of model inference. The browser discards stale responses when requests overlap, so a slow earlier lookup cannot replace a newer result.

## Original model comparison

For my undergraduate project, I used pandas to join 421,570 weekly sales records with store metadata and promotional features. I filled missing markdown values with zero, encoded store type and extracted the day and month from each date.

I compared five regressors using five-fold cross-validation and mean absolute error (MAE). The candidates were Extra Trees, random forest, k-nearest neighbours, support vector regression and a multilayer perceptron (MLP). I selected the MLP for the prototype.

This repository contains the application and a saved model. The original training pipeline and individual fold predictions are unavailable here. The automated checks verify software behaviour only.

### Offline forecast benchmark

The [standalone benchmark](benchmarks/README.md) compares a holiday-aware regression with the last known sale for each store and department. It holds out the latest eight weeks and reports mean absolute error on the same rows for both methods. The [five synthetic tests](benchmarks/test_weekly_sales.py) check the split, forecasts and fallback rules. This new comparison runs separately from the original MLP. A real-data run requires the original training CSV.

## Run the checks

The [checks workflow](.github/workflows/checks.yml) uses Python 3.11 and Node.js 22. Start at the repository root on macOS or Linux. These commands exercise the API, browser and offline benchmark without loading the saved estimator.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest --rootdir=. tests/test_api.py benchmarks
npm ci
npm test
```

The Flask tests check feature order, invalid requests, CSV errors and email settings. The browser tests cover form inputs, sales lookups and out-of-order responses. They use test doubles for model inference, network calls and mail delivery.

### Verify the saved model

The full workflow also runs [three regression cases](tests/test_saved_model.py) against the original MLP. Each case compares an API response with a direct prediction on a row built independently in training order and a fixed expected result. Together they cover all three store types, both holiday flags and different markdowns. The inputs are synthetic. These checks establish that the API calls the model correctly. Measuring forecasting accuracy would require real sales outcomes.

Only run the full suite with trusted code and model files. Joblib can execute code during loading. The server checks the SHA-256 digest of the original model before loading it.

```sh
python -m pytest --rootdir=. tests benchmarks
```

### Prediction example

Send this body to `POST /predict`. The order of the JSON keys is arbitrary. The API validates the 14 names and constructs a pandas DataFrame using the estimator’s `feature_names_in_`. That puts the holiday flag in column three and store size in column four, even though the example sends temperature third.

```json
{
  "Store": 23, "Dept": 7, "Temperature": 61.5,
  "MarkDown1": 35, "MarkDown2": 150, "MarkDown4": 850, "MarkDown5": 7,
  "Size": 132456, "Type_A": 0, "Type_B": 1, "Type_C": 0,
  "Month": 11, "Day": 25, "isHoliday": 1
}
```

For this input the original model predicts approximately 25,603.62. The API rounds down and returns HTTP 200.

```json
{"prediction": 25603}
```

Requests with missing or extra features, a month outside 1–12 or multiple store types return HTTP 400 before prediction.

## What's included

| File | Purpose |
| --- | --- |
| [`flask_model_server.py`](flask_model_server.py) | Prediction, previous sales lookup, and email API handlers |
| [`index.html`](index.html) | Prediction, sales lookup, and email forms |
| [`script.js`](script.js) | Form handling, API requests, and sales display |
| [`style.css`](style.css) | Browser interface styling |
| [`requirements.txt`](requirements.txt) | Web and model dependencies |
| `trained_model2.pkl` | Serialized prediction model loaded with joblib |
| `test_with_last_known_inventory.csv` | Previous sales repeated across forecast dates |

## Request flow

| Route | Input | Output |
| --- | --- | --- |
| `POST /predict` | Store, department, temperature, markdowns, size, store type, month, day, and holiday flag | Predicted weekly sales |
| `GET /get_data` | `store_number` and `dept_number` | Rows with a previous sale, or an empty list |
| `POST /send-email` | Recipient and client-supplied forecast and previous sales | Email delivery attempt through Flask-Mail |

### Previous sales

The CSV and JSON retain the legacy name `Last_Known_Inventory`. It holds a dollar amount. Each `Date` is a forecast target, so the interface and email show one amount without an observation date. For example, store 1 and department 1 return 39 rows with the same $27,390.81. The email payload keeps `inventoryData` with one entry per displayed result, e.g. `[{"store":"1","dept":"1","inventory":27390.81}]`, or `[]` if none was selected.

- A valid lookup with no previous sale (e.g. store 5, department 99) returns HTTP 200 and `[]`. The browser shows “No previous sale available”.
- Blank fields are skipped. Zero and negative amounts are retained.
- Invalid selections return HTTP 400. A missing file, malformed row or invalid numeric value in the selected data returns HTTP 503.

## Run the local interface

With the virtual environment above active, start Flask from the repository root. For an app-only installation, run `python -m pip install -r requirements.txt` in a Python 3.11 virtual environment first.

```sh
python flask_model_server.py
```

Open `http://127.0.0.1:5000` for the forms. To check the sales lookup without triggering a prediction, open `http://127.0.0.1:5000/get_data?store_number=1&dept_number=1` on the same machine.

**Model compatibility.** The requirements pin scikit-learn 1.2.2, the version recorded in the archived MLP. The first valid prediction request loads the estimator. A different model digest, missing or incompatible feature names, or a failed prediction returns HTTP 503. If you replace the model, review its provenance and schema, update the digest and rerun the regression cases with independently verified expectations.

The server binds to `127.0.0.1` and accepts loopback hostnames. Use the browser interface served by this same local address. Requests with an `Origin` header must match that address for POST operations. The API accepts request bodies up to 64 KiB.

Email delivery is disabled by default. For the local demo, set `SMTP_ENABLED=1`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and optionally `SMTP_SENDER` in the environment before starting the server. Never commit SMTP credentials. Debug mode is off unless `FLASK_DEBUG=1` is set. This prototype is intended for local use. Public deployment of the email route would require access controls and abuse prevention.

## License

See [`LICENSE`](LICENSE) for the MIT license.
