"""End-to-end checks for the original MLP on fixed, synthetic requests."""

import math

import pandas as pd
import pytest

import flask_model_server as server


@pytest.mark.parametrize('store, dept, holiday, size, temp, discounts, types, day, month, expected', [
    (1, 1, 0, 1000, 55, (0, 0, 0, 0), (1, 0, 0), 1, 1, 3607),
    (23, 7, 1, 132456, 61.5, (35, 150, 850, 7), (0, 1, 0), 25, 11, 25603),
    (4, 32, 0, 68214, -1, (850, 270, 430, 500), (0, 0, 1), 19, 8, 14966),
])
def test_api_matches_saved_mlp(store, dept, holiday, size, temp, discounts, types, day, month, expected):
    # Assemble the reference in training order, independently of the request adapter.
    columns = ['Store', 'Dept', 'isHoliday', 'Size', 'Temperature', 'MarkDown1', 'MarkDown2',
               'MarkDown4', 'MarkDown5', 'Type_A', 'Type_B', 'Type_C', 'Day', 'Month']
    row = [store, dept, holiday, size, temp, *discounts, *types, day, month]
    reference = pd.DataFrame([row], columns=columns, dtype=float)

    # Use the real lazy loader, then compare with direct prediction on the named row.
    response = server.app.test_client().post('/predict', json=dict(zip(columns, row)))
    assert response.status_code == 200, response.json
    assert list(server.model.feature_names_in_) == columns
    assert math.floor(server.model.predict(reference)[0]) == expected
    assert response.json == {'prediction': expected}
