
import csv
import json
from io import StringIO

import numpy as np
import pandas as pd
from types import SimpleNamespace
from fastapi.testclient import TestClient

from app.main import app, MODEL_COLUMNS, risk_level



def sample_csv(rows=3):
    df = pd.read_csv("data/telco_customer_churn.csv").head(rows)
    return df.to_csv(index=False).encode("utf-8")


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["model_loaded"] is True


def test_metrics_endpoint(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "reports/model_comparison.csv"
    assert len(data["metrics"]) >= 1
    assert any(item["Model"] == "XGBoost" for item in data["metrics"])


def test_single_customer_prediction(client):
    df = pd.read_csv("data/telco_customer_churn.csv")
    customer = json.loads(df[MODEL_COLUMNS].head(1).to_json(orient="records"))[0]

    response = client.post("/predict", json=customer)

    assert response.status_code == 200
    result = response.json()
    assert result["prediction"] in ["Churn", "No Churn"]
    assert 0 <= result["churn_probability"] <= 1
    assert result["risk_level"] in ["Low", "Medium", "High"]


def test_csv_prediction_returns_customer_ids_and_summary(client):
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


def test_csv_runs_remain_separate_and_historical_detail_is_available(client, monkeypatch):
    import app.main as main

    def fake_predict(features):
        prediction = "Churn" if int(features.iloc[0]["tenure"]) == 1 else "No Churn"
        risk = "High" if prediction == "Churn" else "Low"
        return [{
            "prediction": prediction,
            "churn_probability": 0.9 if prediction == "Churn" else 0.1,
            "risk_level": risk,
            "retention_recommendations": [],
        }]

    monkeypatch.setattr(main, "predict_dataframe", fake_predict)
    source = pd.read_csv("data/telco_customer_churn.csv").head(1)
    csv_a = source.copy()
    csv_a.loc[csv_a.index[0], "tenure"] = 1
    csv_b = source.copy()
    csv_b.loc[csv_b.index[0], "tenure"] = 60

    result_a = client.post("/predict/csv", files={"file": ("a.csv", csv_a.to_csv(index=False), "text/csv")})
    result_b = client.post("/predict/csv", files={"file": ("b.csv", csv_b.to_csv(index=False), "text/csv")})
    assert result_a.status_code == result_b.status_code == 200
    assert result_a.json()["results"][0]["prediction"] == "Churn"
    assert result_b.json()["results"][0]["prediction"] == "No Churn"

    history = client.get("/auth/history").json()["items"]
    bulk_runs = [run for run in history if run["prediction_type"] == "bulk"]
    assert len(bulk_runs) == 2
    details = [client.get(f"/auth/history/{run['id']}") for run in bulk_runs]
    assert all(detail.status_code == 200 for detail in details)
    assert {detail.json()["results"][0]["prediction"] for detail in details} == {"Churn", "No Churn"}
    assert client.get("/auth/history/not-a-run-id").status_code == 404


def test_failed_csv_analysis_does_not_add_history(client, monkeypatch):
    import app.main as main

    from fastapi import HTTPException

    monkeypatch.setattr(main, "predict_dataframe", lambda _: (_ for _ in ()).throw(HTTPException(status_code=500, detail="analysis failed")))
    response = client.post("/predict/csv", files={"file": ("a.csv", sample_csv(1), "text/csv")})
    assert response.status_code == 500
    assert client.get("/auth/history").json()["items"] == []


def test_csv_rejects_missing_required_column(client, monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "predict_dataframe", lambda _: (_ for _ in ()).throw(AssertionError("inference called")))
    df = pd.read_csv("data/telco_customer_churn.csv").head(1)
    df = df.drop(columns=["tenure"])

    response = client.post(
        "/predict/csv",
        files={"file": ("customers.csv", df.to_csv(index=False), "text/csv")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == {"message": "Missing required columns", "columns": ["tenure"]}


def test_csv_rejects_invalid_category(client):
    df = pd.read_csv("data/telco_customer_churn.csv").head(1)
    df.loc[df.index[0], "gender"] = "Unknown"

    response = client.post(
        "/predict/csv",
        files={"file": ("customers.csv", df.to_csv(index=False), "text/csv")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == {
        "message": "Invalid values in column gender",
        "values": ["Unknown"],
        "row": 2,
    }


def test_csv_accepts_reordered_required_columns_and_ignores_extras(client, monkeypatch):
    import app.main as main

    df = pd.read_csv("data/telco_customer_churn.csv").head(2)
    df["irrelevant"] = ["ignored-a", "ignored-b"]
    df = df[list(reversed(df.columns))]
    captured = {}

    def fake_predict(features):
        captured["columns"] = features.columns.tolist()
        captured["rows"] = len(features)
        return [
            {"prediction": "No Churn", "churn_probability": 0.1,
             "risk_level": "Low", "retention_recommendations": []}
            for _ in range(len(features))
        ]

    monkeypatch.setattr(main, "predict_dataframe", fake_predict)
    response = client.post(
        "/predict/csv",
        files={"file": ("customers.csv", df.to_csv(index=False), "text/csv")},
    )

    assert response.status_code == 200
    assert captured == {"columns": MODEL_COLUMNS, "rows": 2}
    assert "irrelevant" not in response.json()["results"][0]




def test_authenticated_explanation_keeps_shap_response_and_history(client, monkeypatch):
    import app.main as main

    df = pd.read_csv("data/telco_customer_churn.csv")
    customer = json.loads(df[MODEL_COLUMNS].head(1).to_json(orient="records"))[0]
    monkeypatch.setattr(
        main,
        "SHAP_EXPLAINER",
        lambda transformed: SimpleNamespace(
            values=np.zeros((1, len(main.SHAP_FEATURE_NAMES))),
            base_values=np.array([0.0]),
        ),
    )
    response = client.post("/explain", json=customer)
    assert response.status_code == 200
    assert response.json()["explanation_method"] == "SHAP"
    assert len(response.json()["top_features"]) == 10
    history = client.get("/auth/history").json()["items"]
    assert history[0]["prediction_type"] == "explanation"


def test_authenticated_global_shap_remains_available(client, monkeypatch):
    import app.main as main

    monkeypatch.setattr(
        main,
        "SHAP_EXPLAINER",
        lambda transformed: SimpleNamespace(
            values=np.zeros((transformed.shape[0], len(main.SHAP_FEATURE_NAMES)))
        ),
    )
    response = client.get("/shap/global")
    assert response.status_code == 200
    assert response.json()["method"] == "mean_absolute_shap"
    assert response.json()["customers_sampled"] > 0

def test_csv_template_is_public_and_has_expected_headers():
    response = TestClient(app).get("/predict/csv/template")
    assert response.status_code == 200
    assert list(csv.reader(StringIO(response.text))) == [MODEL_COLUMNS]


def test_csv_validation_is_authenticated_and_reports_row_count(client):
    response = client.post(
        "/validate/csv",
        files={"file": ("customers.csv", sample_csv(rows=2), "text/csv")},
    )
    assert response.status_code == 200
    assert response.json() == {"valid": True, "rows_processed": 2}

def test_csv_rejects_non_csv_filename(client):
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
