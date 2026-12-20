import csv
from hashlib import sha256
from io import BytesIO
import math
import os
from pathlib import Path
import re

from flask import Flask, request, jsonify, send_from_directory
from flask_mail import Mail, Message
import joblib
import numpy as np
import pandas as pd

app = Flask(__name__)
app.config['TRUSTED_HOSTS'] = ['127.0.0.1', 'localhost', '[::1]']
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024
app.config['SMTP_ENABLED'] = os.environ.get('SMTP_ENABLED') == '1'

app.config['MAIL_SERVER'] = 'smtp.gmail.com'  # Replace with your SMTP server address
app.config['MAIL_PORT'] = 587  # Replace with your SMTP server port
app.config['MAIL_USE_TLS'] = True  # Replace with True or False depending on your SMTP server
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('SMTP_SENDER', os.environ.get('SMTP_USERNAME'))
app.config['MAIL_USERNAME'] = os.environ.get('SMTP_USERNAME')
app.config['MAIL_PASSWORD'] = os.environ.get('SMTP_PASSWORD')  # Configure outside source control

mail = Mail(app)

# Get the current directory
current_directory = os.path.dirname(os.path.realpath(__file__))

# The request contract defines names only. The saved estimator defines their order.
FEATURES = frozenset({
    'Store', 'Dept', 'Temperature', 'MarkDown1', 'MarkDown2', 'MarkDown4', 'MarkDown5',
    'Size', 'Type_A', 'Type_B', 'Type_C', 'Month', 'Day', 'isHoliday',
})
MODEL_SHA256 = 'd341055cb027c08b2f349f2d54484a33a9ede4f79841630a1d0145d58dd78aa8'

model_path = os.path.join(current_directory, 'trained_model2.pkl')
inventory_csv_path = os.path.join(current_directory, 'test_with_last_known_inventory.csv')
model = None  # Loaded only when prediction is requested.


def load_saved_model():
    # Verify the exact bytes passed to joblib before any deserialisation.
    data = Path(model_path).read_bytes()
    if sha256(data).hexdigest() != MODEL_SHA256:
        raise ValueError('Unexpected model file')
    return joblib.load(BytesIO(data))


@app.before_request
def require_same_origin_post():
    if request.method == 'POST':
        origin = request.headers.get('Origin')
        if origin is not None and origin != request.host_url.rstrip('/'):
            return jsonify({'error': 'Submit this request from the local app'}), 403


@app.route('/')
def index():
    return send_from_directory(current_directory, 'index.html')


@app.route('/script.js')
def script():
    return send_from_directory(current_directory, 'script.js')


@app.route('/style.css')
def style():
    return send_from_directory(current_directory, 'style.css')


@app.route('/send-email', methods=['POST'])
def send_email():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A JSON object is required"}), 400

    email = data.get('email')
    prediction_data = data.get('predictionData')
    inventory_data = data.get('inventoryData')

    keys = {'store', 'dept', 'date', 'isHoliday', 'inventory'}
    if not isinstance(email, str) or len(email) > 254 or not re.fullmatch(r'[^\s,;<>@]+@[^\s,;<>@]+', email):
        return jsonify({'error': 'A valid email address is required'}), 400
    if not isinstance(inventory_data, list) or any(
        not isinstance(item, dict) or not keys.issubset(item) for item in inventory_data
    ):
        return jsonify({'error': 'Inventory records are required as a list'}), 400

    required_settings = ('MAIL_USERNAME', 'MAIL_PASSWORD', 'MAIL_DEFAULT_SENDER')
    if not app.config['SMTP_ENABLED'] or not all(app.config[key] for key in required_settings):
        return jsonify({'error': 'Email is disabled. Configure SMTP for the local app to enable it.'}), 503

    # Construct email message
    msg = Message('Predictions and Inventory Data', recipients=[email])
    msg.body = f'''Dear User,

Thank you so much for visiting our site and using our prediction service. We truly appreciate your interest and trust in our platform.

Here are the predictions and inventory data you requested:

Prediction Data: {prediction_data}

Inventory Data:
{format_inventory_data(inventory_data)}

We hope this information is helpful to you. If you have any further questions or need assistance, please don't hesitate to contact us.

Thank you once again for choosing our platform.

Best regards,
Walmart Sales Prediction local prototype'''

    try:
        mail.send(msg)
        return jsonify({'message': 'Email sent successfully'}), 200
    except Exception:
        return jsonify({'error': 'Email delivery failed; check SMTP configuration'}), 503

def format_inventory_data(inventory_data):
    formatted_data = ''
    for item in inventory_data:
        formatted_data += f"Store: {item['store']}, Dept: {item['dept']}, Date: {item['date']}, Is Holiday: {item['isHoliday']}, Inventory: {item['inventory']}\n"
    return formatted_data

# Define endpoint for prediction
@app.route('/predict', methods=['POST'])
def predict():
    input_data = request.get_json(silent=True)
    try:
        if not isinstance(input_data, dict) or input_data.keys() != FEATURES:
            raise ValueError('Expected exactly the 14 prediction features')
        values = {key: float(value) for key, value in input_data.items()}
        if not all(math.isfinite(value) for value in values.values()):
            raise ValueError('Features must be finite numbers')
        for key, low, high in [('Store', 1, 45), ('Dept', 1, 99),
                               ('Month', 1, 12), ('Day', 1, 31)]:
            if not values[key].is_integer() or not low <= values[key] <= high:
                raise ValueError('Invalid ' + key)
        flags = [values[key] for key in ['Type_A', 'Type_B', 'Type_C']]
        if any(value not in (0, 1) for value in flags) or sum(flags) != 1:
            raise ValueError('Choose exactly one store type')
        if values['isHoliday'] not in (0, 1) or values['Size'] <= 0:
            raise ValueError('Invalid holiday flag or store size')
    except (KeyError, TypeError, ValueError, OverflowError):
        return jsonify({'error': 'Provide all valid numeric features and exactly one store type'}), 400

    global model
    try:
        if model is None:
            model = load_saved_model()
        columns = model.feature_names_in_
        if len(columns) != len(FEATURES) or set(columns) != FEATURES:
            raise ValueError('Incompatible model feature names')
        row = pd.DataFrame([values], columns=columns, dtype=float)
        prediction_values = np.asarray(model.predict(row)).reshape(-1)
        if prediction_values.size != 1 or not np.isfinite(prediction_values[0]):
            raise ValueError('Model returned an invalid prediction')
        prediction = math.floor(float(prediction_values[0]))
    except Exception:
        return jsonify({'error': 'Prediction unavailable; check the model environment'}), 503

    # Return prediction as JSON response
    return jsonify({'prediction': int(prediction)})


def load_csv(filename):
    data = []
    required_fields = {'Store', 'Dept', 'Date', 'IsHoliday', 'Last_Known_Inventory'}
    with open(filename, 'r', encoding='utf-8', newline='') as file:
        csv_reader = csv.DictReader(file, strict=True)
        if not required_fields.issubset(csv_reader.fieldnames or []):
            raise ValueError('Missing required inventory columns')
        for row in csv_reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError('Malformed inventory row')
            data.append(row)
    return data    

# Route to handle API requests
@app.get('/get_data')
def get_data():
    store_number = request.args.get('store_number')
    dept_number = request.args.get('dept_number')

    try:
        store = int(store_number)
        dept = int(dept_number)
        if str(store) != store_number or str(dept) != dept_number:
            raise ValueError
        if not 1 <= store <= 45 or not 1 <= dept <= 99:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'error': 'Store must be 1-45 and department must be 1-99'}), 400

    try:
        data = load_csv(inventory_csv_path)
    except (OSError, csv.Error, TypeError, ValueError):
        return jsonify({'error': 'Inventory data unavailable'}), 503

    # Search for data matching store_number and dept_number
    results = []
    try:
        for row in data:
            if row['Store'] == str(store) and row['Dept'] == str(dept):
                inventory = float(row['Last_Known_Inventory'])
                if not math.isfinite(inventory):
                    raise ValueError
                results.append({**row, 'Last_Known_Inventory': inventory})
    except (KeyError, TypeError, ValueError):
        return jsonify({'error': 'Inventory data unavailable'}), 503

    # Return results in JSON format
    return jsonify(results)

if __name__ == '__main__':
    app.run(host='127.0.0.1', debug=os.environ.get('FLASK_DEBUG') == '1')
