
import json
from io import StringIO

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app, MODEL_COLUMNS, risk_level

client = TestClient(app)


def sample_csv(rows=3):
    df = pd.read_csv("data/telco_customer_churn.csv").head(rows)
    return df.to_csv(index=False).encode("utf-8")


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["model_loaded"] is True


def test_metrics_endpoint():
    response = client.get("/metrics")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "reports/model_comparison.csv"
    assert len(data["metrics"]) >= 1
    assert any(item["Model"] == "XGBoost" for item in data["metrics"])


def test_single_customer_prediction():
    df = pd.read_csv("data/telco_customer_churn.csv")
    customer = json.loads(df[MODEL_COLUMNS].head(1).to_json(orient="records"))[0]

    response = client.post("/predict", json=customer)

    assert response.status_code == 200
    result = response.json()
    assert result["prediction"] in ["Churn", "No Churn"]
    assert 0 <= result["churn_probability"] <= 1
    assert result["risk_level"] in ["Low", "Medium", "High"]


def test_csv_prediction_returns_customer_ids_and_summary():
    response = client.post(
        "/predict/csv",
        files={"file": ("customers.csv", sample_csv(), "text/csv")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["rows_processed"] == 3
    assert len(data["results"]) == 3
    assert "customerID" in data["results"][0]
    assert "prediction" in data["results"][0]
    assert "churn_probability" in data["results"][0]
    assert sum(data["summary"][key] for key in [
        "predicted_churn", "predicted_no_churn"
    ]) == 3


def test_csv_rejects_missing_required_column():
    df = pd.read_csv("data/telco_customer_churn.csv").head(1)
    df = df.drop(columns=["tenure"])

    response = client.post(
        "/predict/csv",
        files={"file": ("customers.csv", df.to_csv(index=False), "text/csv")},
    )

    assert response.status_code == 400
    assert "Missing required columns" in str(response.json()["detail"])


def test_csv_rejects_invalid_category():
    df = pd.read_csv("data/telco_customer_churn.csv").head(1)
    df.loc[df.index[0], "gender"] = "Unknown"

    response = client.post(
        "/predict/csv",
        files={"file": ("customers.csv", df.to_csv(index=False), "text/csv")},
    )

    assert response.status_code == 400
    assert "Invalid values in column gender" in str(response.json()["detail"])


def test_csv_rejects_non_csv_filename():
    response = client.post(
        "/predict/csv",
        files={"file": ("customers.txt", sample_csv(), "text/plain")},
    )

    assert response.status_code == 400


def test_risk_thresholds():
    assert risk_level(0.29) == "Low"
    assert risk_level(0.30) == "Medium"
    assert risk_level(0.49) == "Medium"
    assert risk_level(0.50) == "High"
    assert risk_level(0.90) == "High"
