
from pathlib import Path

import joblib
import pandas as pd
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

# --------------------------------------------------
# Application configuration
# --------------------------------------------------

app = FastAPI(
    title="Customer Churn Prediction API",
    description="Customer churn prediction using a trained XGBoost pipeline.",
    version="1.0.0",
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

app.mount(
    "/static",
    StaticFiles(directory=PROJECT_ROOT / "app" / "static"),
    name="static",
)
# --------------------------------------------------
# Paths and model loading
# --------------------------------------------------

MODEL_PATH = PROJECT_ROOT / "models" / "xgboost_churn_pipeline.joblib"
HTML_PATH = PROJECT_ROOT / "app" / "templates" / "index.html"

try:
    model = joblib.load(MODEL_PATH)
except Exception as exc:
    raise RuntimeError(
        f"Could not load the model from {MODEL_PATH}"
    ) from exc


# --------------------------------------------------
# Request schema
# --------------------------------------------------

class CustomerData(BaseModel):
    gender: str
    SeniorCitizen: int
    Partner: str
    Dependents: str
    tenure: int
    PhoneService: str
    MultipleLines: str
    InternetService: str
    OnlineSecurity: str
    OnlineBackup: str
    DeviceProtection: str
    TechSupport: str
    StreamingTV: str
    StreamingMovies: str
    Contract: str
    PaperlessBilling: str
    PaymentMethod: str
    MonthlyCharges: float
    TotalCharges: float


# --------------------------------------------------
# Routes
# --------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def home():
    """Serve the main HTML page."""
    if not HTML_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail="Homepage not found. Check app/templates/index.html.",
        )

    return HTML_PATH.read_text(encoding="utf-8")


@app.get("/health")
def health_check():
    """Check API and model availability."""
    return {
        "status": "healthy",
        "model_loaded": True,
    }


@app.post("/predict")
def predict_churn(customer: CustomerData):
    """Predict churn for one customer."""
    try:
        customer_df = pd.DataFrame([customer.model_dump()])

        prediction = int(model.predict(customer_df)[0])
        probability = float(model.predict_proba(customer_df)[0, 1])

        risk_level = (
            "High" if probability >= 0.60
            else "Medium" if probability >= 0.30
            else "Low"
        )

        return {
            "prediction": "Churn" if prediction == 1 else "No Churn",
            "churn_probability": round(probability, 4),
            "risk_level": risk_level,
        }

    except Exception as exc:
        # Details remain in the server logs, not the API response.
        print(f"Prediction error: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Prediction failed. Check the server logs.",
        ) from exc

