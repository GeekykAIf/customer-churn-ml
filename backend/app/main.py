

from pathlib import Path
from io import BytesIO, StringIO
import csv
from html import escape
import logging
import os
from urllib.parse import urlsplit

import traceback
import joblib
import numpy as np
import pandas as pd
import shap

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.database import get_db
from app.auth.models import PredictionRecord, PredictionRun, User
from app.auth.routes import current_user, csrf_user, router as auth_router
from app.auth.security import SESSION_COOKIE, lookup_session


# --------------------------------------------------
# Application configuration
# --------------------------------------------------

app = FastAPI(
    title="Customer Churn Prediction API",
    description="Customer churn prediction using a trained XGBoost pipeline.",
    version="1.1.0",
)
logger = logging.getLogger(__name__)

_frontend_url = (os.getenv("FRONTEND_URL") or os.getenv("PUBLIC_BASE_URL", "")).strip().rstrip("/")
_frontend_parts = urlsplit(_frontend_url) if _frontend_url else None
_allowed_frontend_origin = (
    f"{_frontend_parts.scheme}://{_frontend_parts.netloc}"
    if _frontend_parts and _frontend_parts.scheme in {"http", "https"} and _frontend_parts.netloc
    and not _frontend_parts.username and not _frontend_parts.password else ""
)
if _allowed_frontend_origin:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[_allowed_frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent

MODEL_PATH = PROJECT_ROOT / "models" / "xgboost_churn_pipeline.joblib"

HTML_PATH = PROJECT_ROOT / "frontend" / "pages" / "index.html"
LANDING_PATH = PROJECT_ROOT / "frontend" / "pages" / "landing.html"
AUTH_PAGE_PATH = PROJECT_ROOT / "frontend" / "pages" / "auth.html"
ACCOUNT_PAGE_PATH = PROJECT_ROOT / "frontend" / "pages" / "account.html"

METRICS_PATH = PROJECT_ROOT / "reports" / "model_comparison.csv"

app.mount(
    "/static",
    StaticFiles(directory=PROJECT_ROOT / "frontend" / "assets"),
    name="static",
)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(_request: Request, _exc: SQLAlchemyError):
    original = getattr(_exc, "orig", None)

    sqlstate = (
        getattr(original, "sqlstate", None)
        or getattr(original, "pgcode", None)
    )
    frames = [
        (frame.name, os.path.basename(frame.filename), frame.lineno)
        for frame in traceback.extract_tb(_exc.__traceback__)[-8:]
    ]

    logger.error(
        "Authentication database operation failed: "
        "sqlalchemy_error=%s driver_error=%s sqlstate=%s frames=%s",
        type(_exc).__name__,
        type(original).__name__ if original else "None",
        sqlstate or "unavailable",
        frames,
    )

    return JSONResponse(
        status_code=503,
        content={
            "detail": "Authentication storage is temporarily unavailable."
        },
    )

# Telco customer input schema expected by the trained pipeline.
NUMERIC_COLUMNS = ["tenure", "MonthlyCharges", "TotalCharges"]

CATEGORICAL_COLUMNS = [
    "gender", "SeniorCitizen", "Partner", "Dependents",
    "PhoneService", "MultipleLines", "InternetService",
    "OnlineSecurity", "OnlineBackup", "DeviceProtection",
    "TechSupport", "StreamingTV", "StreamingMovies",
    "Contract", "PaperlessBilling", "PaymentMethod",
]

MODEL_COLUMNS = [
    "gender", "SeniorCitizen", "Partner", "Dependents", "tenure",
    "PhoneService", "MultipleLines", "InternetService",
    "OnlineSecurity", "OnlineBackup", "DeviceProtection",
    "TechSupport", "StreamingTV", "StreamingMovies",
    "Contract", "PaperlessBilling", "PaymentMethod",
    "MonthlyCharges", "TotalCharges",
]

VALID_CATEGORIES = {
    "gender": {"Female", "Male"},
    "SeniorCitizen": {0, 1},
    "Partner": {"No", "Yes"},
    "Dependents": {"No", "Yes"},
    "PhoneService": {"No", "Yes"},
    "MultipleLines": {"No", "No phone service", "Yes"},
    "InternetService": {"DSL", "Fiber optic", "No"},
    "OnlineSecurity": {"No", "No internet service", "Yes"},
    "OnlineBackup": {"No", "No internet service", "Yes"},
    "DeviceProtection": {"No", "No internet service", "Yes"},
    "TechSupport": {"No", "No internet service", "Yes"},
    "StreamingTV": {"No", "No internet service", "Yes"},
    "StreamingMovies": {"No", "No internet service", "Yes"},
    "Contract": {"Month-to-month", "One year", "Two year"},
    "PaperlessBilling": {"No", "Yes"},
    "PaymentMethod": {
        "Bank transfer (automatic)",
        "Credit card (automatic)",
        "Electronic check",
        "Mailed check",
    },
}

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 5000

try:
    model = joblib.load(MODEL_PATH)
except Exception as exc:
    raise RuntimeError(f"Could not load model from {MODEL_PATH}") from exc


# --------------------------------------------------
# SHAP explanation configuration
# --------------------------------------------------

SHAP_FEATURE_NAMES = model.named_steps["preprocessor"].get_feature_names_out()
SHAP_EXPLAINER = shap.TreeExplainer(model.named_steps["classifier"])


def readable_feature_name(feature_name: str) -> str:
    """Convert transformed feature names into user-friendly labels."""

    if feature_name.startswith("num__"):
        name = feature_name.removeprefix("num__")

        numeric_labels = {
            "tenure": "Customer tenure",
            "MonthlyCharges": "Monthly charges",
            "TotalCharges": "Total charges",
        }

        return numeric_labels.get(name, name)

    if feature_name.startswith("cat__"):
        name = feature_name.removeprefix("cat__")

        categorical_labels = {
            "SeniorCitizen": "Senior citizen",
            "Partner": "Has a partner",
            "Dependents": "Has dependents",
            "PhoneService": "Phone service",
            "MultipleLines": "Multiple lines",
            "InternetService": "Internet service",
            "OnlineSecurity": "Online security",
            "OnlineBackup": "Online backup",
            "DeviceProtection": "Device protection",
            "TechSupport": "Tech support",
            "StreamingTV": "TV streaming",
            "StreamingMovies": "Movie streaming",
            "PaperlessBilling": "Paperless billing",
            "PaymentMethod": "Payment method",
            "Contract": "Contract",
            "gender": "Gender",
        }

        for column, label in categorical_labels.items():
            prefix = f"{column}_"

            if name.startswith(prefix):
                value = name[len(prefix):]
                return f"{label}: {value}"

        return name.replace("_", ": ", 1)

    return feature_name




# --------------------------------------------------
# Request schema and validation
# --------------------------------------------------

class CustomerData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gender: str
    SeniorCitizen: int = Field(ge=0, le=1)
    Partner: str
    Dependents: str
    tenure: int = Field(ge=0, le=72)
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
    MonthlyCharges: float = Field(ge=0, le=1000)
    TotalCharges: float = Field(ge=0, le=100000)

    def validate_categories(self):
        data = self.model_dump()
        for column, allowed in VALID_CATEGORIES.items():
            if data[column] not in allowed:
                raise ValueError(
                    f"Invalid value for {column}: {data[column]!r}. "
                    f"Allowed values: {sorted(allowed, key=str)}"
                )


def risk_level(probability: float) -> str:
    """Risk bands align with the model's default 0.5 decision threshold."""
    if probability >= 0.5:
        return "High"
    if probability >= 0.3:
        return "Medium"
    return "Low"



CLASSIFICATION_THRESHOLD = 0.40


def retention_recommendations(
    customer: dict,
    probability: float,
) -> list[str]:
    """Suggest retention actions based on churn risk and customer profile."""
    recommendations = []

    contract = str(customer.get("Contract", ""))
    tenure = customer.get("tenure", 0)
    monthly_charges = customer.get("MonthlyCharges", 0)
    tech_support = str(customer.get("TechSupport", ""))
    online_security = str(customer.get("OnlineSecurity", ""))
    internet_service = str(customer.get("InternetService", ""))

    if probability >= CLASSIFICATION_THRESHOLD:
        recommendations.append(
            "Prioritize customer outreach to understand concerns and retention needs."
        )

    if contract == "Month-to-month":
        recommendations.append(
            "Review suitable longer-term plans and explain their benefits without pressure."
        )

    if isinstance(tenure, (int, float)) and tenure < 12:
        recommendations.append(
            "Provide onboarding assistance and check whether the customer needs help."
        )

    if tech_support == "No" and internet_service != "No":
        recommendations.append(
            "Explain the available technical support options."
        )

    if online_security == "No" and internet_service != "No":
        recommendations.append(
            "Explain available online security features and optional plans."
        )

    if isinstance(monthly_charges, (int, float)) and monthly_charges >= 80:
        recommendations.append(
            "Review the customer's plan and explain suitable lower-cost alternatives."
        )

    if not recommendations:
        recommendations.append(
            "Maintain engagement and monitor customer satisfaction."
        )

    return recommendations




def predict_dataframe(customer_df: pd.DataFrame) -> list[dict]:
    """Run predictions and generate retention recommendations."""
    probabilities = model.predict_proba(customer_df)[:, 1]
    predictions = (
        probabilities >= CLASSIFICATION_THRESHOLD
    ).astype(int)

    results = []

    for (_, customer), prediction, probability in zip(
        customer_df.iterrows(), predictions, probabilities
    ):
        probability = float(probability)

        results.append({
            "prediction": "Churn" if prediction == 1 else "No Churn",
            "churn_probability": round(probability, 4),
            "risk_level": risk_level(probability),
            "retention_recommendations": retention_recommendations(
                customer.to_dict(), probability
            ),
        })

    return results


def validate_csv_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Validate CSV schema and values before prediction."""
    if len(df.columns) == 0:
        raise HTTPException(status_code=400, detail="The uploaded CSV is missing a header row.")
    if df.empty:
        raise HTTPException(status_code=400, detail="The uploaded CSV contains no customer records.")

    if len(df) > MAX_CSV_ROWS:
        raise HTTPException(
            status_code=413,
            detail=f"Maximum allowed rows per upload: {MAX_CSV_ROWS}.",
        )

    # Pandas normally renames duplicate headers (for example, x.1). The upload
    # route checks raw headers first; this protects direct helper callers too.
    duplicates = df.columns[df.columns.duplicated()].astype(str).unique().tolist()
    if duplicates:
        raise HTTPException(status_code=400, detail={
            "message": "Duplicate column names are not allowed",
            "columns": duplicates,
        })

    missing = [column for column in MODEL_COLUMNS if column not in df.columns]
    if missing:
        raise HTTPException(
            status_code=400,
            detail={"message": "Missing required columns", "columns": missing},
        )

    features = df[MODEL_COLUMNS].copy()

    for column in NUMERIC_COLUMNS:
        original = features[column]
        normalized = original.astype("string").str.strip()
        missing_mask = original.isna() | normalized.eq("").fillna(False)
        if missing_mask.any():
            raise HTTPException(
                status_code=400,
                detail=f"Missing value in {column} at CSV row {int(np.flatnonzero(missing_mask)[0]) + 2}",
            )
        numeric = pd.to_numeric(normalized, errors="coerce")
        invalid_mask = numeric.isna() | ~np.isfinite(numeric)
        if invalid_mask.any():
            raise HTTPException(
                status_code=400,
                detail=f"Invalid numeric value in {column} at CSV row {int(np.flatnonzero(invalid_mask)[0]) + 2}",
            )
        if column == "tenure":
            invalid_mask = (numeric < 0) | (numeric > 72) | (numeric % 1 != 0)
        elif column == "MonthlyCharges":
            invalid_mask = (numeric < 0) | (numeric > 1000)
        else:
            invalid_mask = (numeric < 0) | (numeric > 100000)
        if invalid_mask.any():
            raise HTTPException(status_code=400, detail=f"Out-of-range value in {column} at CSV row {int(np.flatnonzero(invalid_mask)[0]) + 2}")
        features[column] = numeric

    for column, allowed in VALID_CATEGORIES.items():
        normalized = features[column].astype("string").str.strip()
        missing_mask = features[column].isna() | normalized.eq("").fillna(False)
        if missing_mask.any():
            raise HTTPException(status_code=400, detail=f"Missing value in {column} at CSV row {int(np.flatnonzero(missing_mask)[0]) + 2}")
        if column == "SeniorCitizen":
            numeric = pd.to_numeric(normalized, errors="coerce")
            invalid_mask = numeric.isna() | ~numeric.isin([0, 1])
            features[column] = numeric
        else:
            invalid_mask = ~normalized.isin(allowed)
            features[column] = normalized
        if invalid_mask.any():
            raise HTTPException(
                status_code=400,
                detail={
                    "message": f"Invalid values in column {column}",
                    "values": [str(value) for value in features.loc[invalid_mask, column].drop_duplicates().head(10)],
                    "row": int(np.flatnonzero(invalid_mask)[0]) + 2,
                },
            )

    return features


# --------------------------------------------------
# Routes
# --------------------------------------------------

def persist_prediction_history(db: Session, user: User, prediction_type: str, predictions: list[dict]) -> None:
    """Persist minimal prediction metadata; never store input rows or IDs."""
    run = PredictionRun(user_id=user.id, prediction_type=prediction_type, row_count=len(predictions))
    db.add(run)
    try:
        db.flush()
        for item in predictions:
            db.add(PredictionRecord(
                run_id=run.id,
                prediction=item["prediction"],
                churn_probability=float(item["churn_probability"]),
                risk_level=item["risk_level"],
                recommendations=item.get("retention_recommendations", [])[:10],
            ))
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Prediction completed but history could not be saved. Please retry.") from exc


def read_page(path: Path, title: str) -> str:
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"{title} page not found.")
    return path.read_text(encoding="utf-8")


@app.get("/", response_class=HTMLResponse)
def home():
    return read_page(LANDING_PATH, "Landing")


@app.get("/login", response_class=HTMLResponse)
@app.get("/register", response_class=HTMLResponse)
@app.get("/forgot-password", response_class=HTMLResponse)
@app.get("/reset-password", response_class=HTMLResponse)
def auth_page():
    page = read_page(AUTH_PAGE_PATH, "Authentication")
    backend_url = os.getenv("BACKEND_URL", "").strip().rstrip("/")
    if backend_url:
        try:
            parts = urlsplit(backend_url)
            # Accessing port also validates malformed port numbers.
            parts.port
            valid_backend_origin = (
                parts.scheme in {"http", "https"} and bool(parts.hostname)
                and not parts.netloc.endswith(":")
            )
            valid_backend_origin = (
                valid_backend_origin and not parts.username and not parts.password
                and parts.path in {"", "/"} and not parts.query and not parts.fragment
            )
        except ValueError:
            valid_backend_origin = False
        if valid_backend_origin:
            backend_url = f"{parts.scheme}://{parts.netloc}"
        else:
            logger.warning("Invalid BACKEND_URL; authentication pages will use the current origin")
            backend_url = ""
    return page.replace("__BACKEND_URL__", escape(backend_url, quote=True))


def protected_page(path: Path, request: Request, db: Session) -> Response | str:
    if lookup_session(db, request.cookies.get(SESSION_COOKIE)) is None:
        return RedirectResponse(url="/login?next=%2Fdashboard", status_code=303)
    return read_page(path, "Application")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    return protected_page(HTML_PATH, request, db)


@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request, db: Session = Depends(get_db)):
    return protected_page(ACCOUNT_PAGE_PATH, request, db)


@app.get("/history", response_class=HTMLResponse)
def history_page(request: Request, db: Session = Depends(get_db)):
    page = protected_page(ACCOUNT_PAGE_PATH, request, db)
    if isinstance(page, str):
        return page.replace('data-view="profile"', 'data-view="history"', 1)
    return page


@app.get("/health")
def health_check():
    return {
        "status": "healthy" if model is not None else "unhealthy",
        "model_loaded": model is not None,
    }


@app.post("/predict")
def predict_churn(customer: CustomerData, user: User = Depends(csrf_user), db: Session = Depends(get_db)):
    """Predict churn for one customer, retaining existing response fields."""
    try:
        customer.validate_categories()
        customer_df = pd.DataFrame([customer.model_dump()])[MODEL_COLUMNS]
        result = predict_dataframe(customer_df)[0]
        persist_prediction_history(db, user, "individual", [result])
        return result
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        print("Prediction failed.")
        raise HTTPException(
            status_code=500,
            detail="Prediction failed. Please try again later.",
        ) from exc


@app.post("/explain")
def explain_churn(customer: CustomerData, user: User = Depends(csrf_user), db: Session = Depends(get_db)):
    """Explain an individual customer's churn prediction using SHAP."""
    try:
        customer.validate_categories()

        customer_df = pd.DataFrame(
            [customer.model_dump()]
        )[MODEL_COLUMNS]

        preprocessor = model.named_steps["preprocessor"]
        transformed = preprocessor.transform(customer_df)

        # Calculate feature contributions to the XGBoost raw score.
        shap_result = SHAP_EXPLAINER(transformed)
        contributions = np.asarray(shap_result.values)[0]
        base_value = float(
            np.asarray(shap_result.base_values).reshape(-1)[0]
        )

        # Return the 10 strongest contributions.
        order = np.argsort(np.abs(contributions))[::-1]
        top_features = []

        for index in order[:10]:
            value = float(contributions[index])

            top_features.append({
                "feature": readable_feature_name(str(SHAP_FEATURE_NAMES[index])),
                "contribution": round(value, 4),
                "direction": (
                    "toward_churn" if value > 0
                    else "away_from_churn" if value < 0
                    else "neutral"
                ),
            })

        probability = float(model.predict_proba(customer_df)[0][1])

        result = {
            "prediction": (
                "Churn"
                if probability >= CLASSIFICATION_THRESHOLD
                else "No Churn"
            ),
            "churn_probability": round(probability, 4),
            "risk_level": risk_level(probability),
            "explanation_method": "SHAP",
            "output_scale": "XGBoost raw margin",
            "base_value": round(base_value, 4),
            "top_features": top_features,
            "interpretation_note": (
                "Positive contributions push the raw model score toward "
                "churn; negative contributions push it away. These values "
                "are not percentage-point changes in churn probability."
            ),
        }
        persist_prediction_history(db, user, "explanation", [{**result, "retention_recommendations": []}])
        return result

    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        print("SHAP explanation failed.")
        raise HTTPException(
            status_code=500,
            detail="Could not explain this prediction. Please try again later.",
        ) from exc


@app.get("/shap/global")
def global_shap_importance(user: User = Depends(current_user)):
    """Return global feature importance using mean absolute SHAP values."""
    try:
        dataset_path = PROJECT_ROOT / "data" / "telco_customer_churn.csv"

        if not dataset_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Training dataset not found.",
            )

        df = pd.read_csv(dataset_path)

        # Use a reproducible sample to keep the endpoint responsive.
        sample_size = min(200, len(df))
        sample = df.sample(n=sample_size, random_state=42)
        customer_df = sample[MODEL_COLUMNS]

        preprocessor = model.named_steps["preprocessor"]
        transformed = preprocessor.transform(customer_df)

        shap_result = SHAP_EXPLAINER(transformed)
        values = np.asarray(shap_result.values)

        mean_absolute = np.mean(np.abs(values), axis=0)
        order = np.argsort(mean_absolute)[::-1][:15]

        return {
            "method": "mean_absolute_shap",
            "customers_sampled": sample_size,
            "features": [
                {
                    "feature": str(SHAP_FEATURE_NAMES[index]),
                    "importance": round(float(mean_absolute[index]), 5),
                }
                for index in order
            ],
            "interpretation_note": (
                "Importance is the mean absolute SHAP contribution on "
                "the XGBoost raw-output scale. It measures influence, "
                "not whether a feature increases or decreases churn."
            ),
        }

    except HTTPException:
        raise
    except Exception as exc:
        print("Global SHAP calculation failed.")
        raise HTTPException(
            status_code=500,
            detail="Could not calculate global feature importance.",
        ) from exc


@app.post("/predict/csv")
async def predict_csv(file: UploadFile = File(...), user: User = Depends(csrf_user), db: Session = Depends(get_db)):
    """Predict churn for multiple customers from a compatible CSV file."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file.")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Maximum upload size is 5 MB.",
        )

    try:
        header = next(csv.reader(StringIO(content.decode("utf-8-sig"))), None)
        if not header or all(not name.strip() for name in header):
            raise HTTPException(status_code=400, detail="The uploaded CSV is missing a header row.")
        duplicates = sorted({name for name in header if header.count(name) > 1})
        if duplicates:
            raise HTTPException(status_code=400, detail={"message": "Duplicate column names are not allowed", "columns": duplicates})
        uploaded_df = pd.read_csv(BytesIO(content), encoding="utf-8-sig", skipinitialspace=True)
        if len(uploaded_df.columns) != len(header):
            raise HTTPException(status_code=400, detail="Could not read the uploaded CSV header.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Could not read the uploaded CSV file.",
        ) from exc
    finally:
        await file.close()

    features = validate_csv_dataframe(uploaded_df)
    predictions = predict_dataframe(features)

    results_df = pd.DataFrame(predictions)
    if "customerID" in uploaded_df.columns:
        results_df.insert(0, "customerID", uploaded_df["customerID"].values)
    else:
        results_df.insert(0, "row_number", range(1, len(results_df) + 1))

    if "Churn" in uploaded_df.columns:
        results_df["actual_Churn"] = uploaded_df["Churn"].values

    response_data = {
        "rows_processed": len(results_df),
        "results": results_df.to_dict(orient="records"),
        "summary": {
            "predicted_churn": int(sum(p["prediction"] == "Churn" for p in predictions)),
            "predicted_no_churn": int(sum(p["prediction"] == "No Churn" for p in predictions)),
            "high_risk": int(sum(p["risk_level"] == "High" for p in predictions)),
            "medium_risk": int(sum(p["risk_level"] == "Medium" for p in predictions)),
            "low_risk": int(sum(p["risk_level"] == "Low" for p in predictions)),
        },
    }
    persist_prediction_history(db, user, "bulk", predictions)
    return response_data


@app.post("/validate/csv")
async def validate_csv(file: UploadFile = File(...), user: User = Depends(csrf_user)):
    """Validate an upload without running model inference."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Maximum upload size is 5 MB.")
    try:
        header = next(csv.reader(StringIO(content.decode("utf-8-sig"))), None)
        if not header or all(not name.strip() for name in header):
            raise HTTPException(status_code=400, detail="The uploaded CSV is missing a header row.")
        duplicates = sorted({name for name in header if header.count(name) > 1})
        if duplicates:
            raise HTTPException(status_code=400, detail={"message": "Duplicate column names are not allowed", "columns": duplicates})
        df = pd.read_csv(BytesIO(content), encoding="utf-8-sig", skipinitialspace=True)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not read the uploaded CSV file.") from exc
    finally:
        await file.close()
    validated = validate_csv_dataframe(df)
    return {"valid": True, "rows_processed": len(validated)}


@app.get("/predict/csv/template")
def csv_template():
    """Download a header-only CSV with the 19 required model input columns."""
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(MODEL_COLUMNS)
    return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=churnguard_template.csv"})


@app.get("/metrics")
def get_metrics(user: User = Depends(current_user)):
    """Return the saved model comparison report, not live retraining metrics."""
    if not METRICS_PATH.is_file():
        raise HTTPException(status_code=404, detail="Model metrics report not found.")

    try:
        df = pd.read_csv(METRICS_PATH)
        return {
            "source": "reports/model_comparison.csv",
            "metrics": df.to_dict(orient="records"),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not read model metrics report.",
        ) from exc



app.include_router(auth_router)
