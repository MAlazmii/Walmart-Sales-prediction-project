# Walmart Sales Prediction

A local Flask application for exploring weekly sales forecasts by store and department. The browser sends 14 features to a saved regression model and plots historical records with Chart.js. The inventory chart uses past sales as a proxy for stock levels.

[Flask API](flask_model_server.py) · [API tests](tests/test_api.py) · [Browser tests](tests/frontend.test.cjs) · [Example request](#prediction-example) · [Model comparison](#original-model-comparison) · [Offline benchmark](benchmarks/README.md)

<img src="docs/forecast-panel.png" width="430" alt="The 2024 prototype showing an example weekly sales forecast of $53,920.">

*Weekly sales panel from the 2024 prototype. The displayed amount illustrates the interface.*

## How it works

```mermaid
flowchart TD
    UI["Browser forms and Chart.js"] --> API["Flask API"]
    API -->|POST /predict| Check["Validate 14 features"]
    Check --> Model["Saved regressor"]
    API -->|GET /get_data| Filter["Filter by store and department"]
    Filter --> CSV["Local CSV"]
    API -->|POST /send-email| Mail["Optional email delivery"]
    Mail --> SMTP["SMTP disabled by default"]
```

The chart works independently of model inference. The browser discards stale responses when requests overlap, so a slow earlier lookup cannot replace a newer result.

## Original model comparison

For my undergraduate project, I used pandas to join 421,570 weekly sales records with store metadata and promotional features. I filled missing markdown values with zero, encoded store type and extracted the day and month from each date.

I compared five regressors using five-fold cross-validation and mean absolute error (MAE). The candidates were Extra Trees, random forest, k-nearest neighbours, support vector regression and a multilayer perceptron (MLP). I selected the MLP for the prototype.

This repository contains the application and a saved model. The original training pipeline and individual fold predictions are unavailable here. The automated checks verify software behaviour only.

### Offline forecast benchmark

The [standalone benchmark](benchmarks/README.md) compares a holiday-aware regression with the last known sale for each store and department. It holds out the latest eight weeks and reports mean absolute error on the same rows for both methods. The [five synthetic tests](benchmarks/test_weekly_sales.py) check the split, forecasts and fallback rules. This new comparison runs separately from the original MLP. A real-data run requires the original training CSV.

## Try the API without loading the model

The [checks workflow](.github/workflows/checks.yml) uses Python 3.11 and Node.js 22. From the repository root on macOS or Linux, run the Flask tests with a mock estimator and the browser tests with a local DOM.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest --rootdir=. tests/test_api.py
npm ci
npm test
```

The Flask tests check feature order, invalid requests, CSV errors and email settings. The browser tests cover form inputs, chart updates and out-of-order responses. They use test doubles for model inference, network calls and mail delivery.

### Prediction example

The following `POST /predict` JSON body matches the [feature-order test](tests/test_api.py). The server builds the model input in a fixed order, regardless of how the client orders the keys.

```json
{
  "Store": 1, "Dept": 1, "Temperature": 55,
  "MarkDown1": 0, "MarkDown2": 0, "MarkDown4": 0, "MarkDown5": 0,
  "Size": 1000, "Type_A": 1, "Type_B": 0, "Type_C": 0,
  "Month": 1, "Day": 1, "isHoliday": 0
}
```

The test supplies a mock output of `123.8`. The API rounds down and returns HTTP 200 with this illustrative response.

```json
{"prediction": 123}
```

Run just this example and the invalid-input cases with the command below. The tests verify that requests with an invalid month or multiple store types return HTTP 400 before the model is called.

```sh
python -m pytest --rootdir=. tests/test_api.py -k 'test_valid_prediction_preserves_feature_order or test_invalid_prediction_returns_400_without_model_call'
```

## What's included

| File | Purpose |
| --- | --- |
| [`flask_model_server.py`](flask_model_server.py) | Prediction, inventory lookup, and email API handlers |
| [`index.html`](index.html) | Prediction, inventory, and email forms |
| [`script.js`](script.js) | Form handling, API requests, and inventory chart |
| [`style.css`](style.css) | Browser interface styling |
| [`requirements.txt`](requirements.txt) | Web/API dependencies |
| `trained_model2.pkl` | Serialized prediction model loaded with joblib |
| `test_with_last_known_inventory.csv` | Inventory records queried by store and department |

## Request flow

| Route | Input | Output |
| --- | --- | --- |
| `POST /predict` | Store, department, temperature, markdowns, size, store type, month, day, and holiday flag | Predicted weekly sales |
| `GET /get_data` | `store_number` and `dept_number` | Matching rows from the local CSV |
| `POST /send-email` | Recipient and client-supplied prediction/inventory data | Email delivery attempt through Flask-Mail |

## Run the local interface

With the virtual environment above active, start Flask from the repository root. For an app-only installation, run `python -m pip install -r requirements.txt` in a Python 3.11 virtual environment first.

```sh
python flask_model_server.py
```

Open `http://127.0.0.1:5000` for the forms. To check the inventory route without triggering a prediction, open `http://127.0.0.1:5000/get_data?store_number=1&dept_number=1` on the same machine.

**Model compatibility.** The requirements cover the web layer. The saved estimator's original environment is undocumented, and compatible dependencies are required for real predictions. The first valid prediction request loads the model. Loading or inference failures return HTTP 503. A joblib file can execute code when loaded. Only load a model whose source you trust.

The server binds to `127.0.0.1` and accepts loopback hostnames. Use the browser interface served by this same local address. Requests with an `Origin` header must match that address for POST operations. The API accepts request bodies up to 64 KiB.

Email delivery is disabled by default. For the local demo, set `SMTP_ENABLED=1`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and optionally `SMTP_SENDER` in the environment before starting the server. Never commit SMTP credentials. Debug mode is off unless `FLASK_DEBUG=1` is set. This prototype is intended for local use. Public deployment of the email route would require access controls and abuse prevention.

## License

See [`LICENSE`](LICENSE) for the MIT license.
