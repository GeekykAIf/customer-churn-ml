# Customer Churn Prediction Using ML & Predictive Analytics

## Project Information

- **Course:** CSBS-3
- **Group:** Group-12
- **Project Type:** Mini Project
- **Academic Year:** 2026–27
- **Application Name:** ChurnGuard

## Project Objective

The objective of this project is to develop a machine learning-based customer churn prediction system that estimates the likelihood of a customer leaving a service.

The system predicts churn probability, classifies customers according to churn risk, explains individual predictions using SHAP, and supports bulk customer analysis through CSV uploads. A retention recommendation module is intended to suggest possible customer-retention actions.

## Dataset

The project uses the Telco Customer Churn dataset containing:

- 7,043 customer records
- 21 original attributes
- Demographic information
- Customer tenure
- Service information
- Contract information
- Billing and payment information
- Churn status

The target variable is `Churn`.

## Exploratory Data Analysis

The completed EDA phase included:

1. Dataset acquisition and loading
2. Dataset structure and data-type analysis
3. Descriptive statistical analysis
4. Missing-value and data-quality investigation
5. Churn distribution analysis
6. Class imbalance identification
7. Tenure-based churn analysis
8. Contract-based churn analysis
9. Monthly charges analysis
10. Payment method analysis
11. Internet service analysis
12. Online security analysis
13. Technical support analysis
14. Senior-citizen churn analysis

### Preliminary Findings

Initial EDA indicated that:

- Approximately 26.54% of customers had churned.
- Customers with shorter tenure showed higher observed churn rates.
- Month-to-month contract customers showed substantially higher churn rates than customers with longer contracts.
- Churned customers generally showed higher monthly charges.
- Electronic-check users showed a comparatively high observed churn rate.
- Fiber-optic customers showed higher observed churn than DSL customers.
- Customers without online security or technical support showed higher observed churn.
- Senior customers showed a higher observed churn rate than non-senior customers.

These observations represent associations in the dataset and do not, by themselves, establish causation.

## Data Preprocessing

The preprocessing workflow includes:

- Handling missing values in `TotalCharges`
- Converting `TotalCharges` to a numeric data type
- Separating input features and the target variable
- Splitting the data into training and testing sets
- Imputing missing numeric and categorical values
- Standardizing numerical features
- One-hot encoding categorical features

The processed dataset contains 46 features after transformation.

### Dataset Split

| Dataset | Records |
|---|---:|
| Training set | 5,634 |
| Testing set | 1,409 |
| Total | 7,043 |

## Machine Learning Models

The following classification models were trained and evaluated:

- Logistic Regression
- Decision Tree
- Random Forest
- Gradient Boosting
- K-Nearest Neighbors (KNN)
- Support Vector Machine (SVM)
- Naive Bayes
- AdaBoost
- XGBoost
- LightGBM
- CatBoost

### Evaluation Metrics

Models were evaluated using:

- Accuracy
- Precision
- Recall
- F1-score
- ROC-AUC
- Confusion Matrix

XGBoost was selected as the model used by the current application.

### XGBoost Test-Set Performance

| Metric | Score |
|---|---:|
| Accuracy | 80.91% |
| Precision | 68.29% |
| Recall | 52.41% |
| F1-score | 59.30% |
| ROC-AUC | 84.68% |

These values represent the recorded test-set evaluation results. They do not guarantee the same performance on new customer data.

### Cross-Validation

XGBoost was evaluated using five-fold cross-validation.

- **Mean ROC-AUC:** 0.8465
- **Standard deviation:** 0.0103

## ChurnGuard Application

ChurnGuard provides a web interface for customer churn prediction.

### Implemented Features

- Individual customer churn prediction
- Churn probability display
- Churn / No Churn prediction result
- Customer churn-risk classification
- Individual prediction explanations using SHAP
- Bulk customer prediction through CSV uploads
- Bulk analysis visualizations
- Model performance summary
- XGBoost model insight visualizations

### Model Explainability

The application uses SHAP to explain individual predictions made by the selected XGBoost model.

The SHAP beeswarm visualization shows how feature values influence predictions across customers. It is explicitly labelled as an XGBoost SHAP beeswarm plot.

The individual explanation presents feature contributions that push the model output toward or away from churn. These contributions use the model's raw output margin and should not be interpreted directly as percentage-point changes in churn probability.

### Model at a Glance

The dashboard displays five evaluation metrics:

- Accuracy
- Precision
- Recall
- F1-score
- ROC-AUC

### CSV Testing

Three reusable CSV test datasets are stored in `test_data/`:

| File | Number of customers |
|---|---:|
| `churn_test.csv` | 3 |
| `churn_test_2.csv` | 10 |
| `churn_test_100.csv` | 100 |

The CSV upload workflow has been tested successfully with the three-customer dataset.

These test files contain sampled customer features from the original dataset, excluding customer IDs and actual churn labels. They are intended for testing the prediction workflow, not for independent model evaluation.

## Technology Stack

- **Programming Language:** Python
- **Machine Learning:** Scikit-learn, XGBoost, LightGBM, CatBoost
- **Data Processing:** Pandas, NumPy
- **Model Explainability:** SHAP
- **Backend:** FastAPI
- **Frontend:** HTML, CSS, JavaScript
- **Data Visualization:** Plotly and generated model evaluation plots
- **Model Persistence:** Joblib

## Project Workflow

Customer Dataset
↓
Data Understanding and EDA
↓
Data Cleaning and Preprocessing
↓
Feature Encoding and Scaling
↓
Train-Test Split
↓
Model Training
↓
Model Comparison and Evaluation
↓
XGBoost Model Selection
↓
Churn Probability Prediction
↓
Customer Risk Classification
↓
SHAP Prediction Explanation
↓
CSV-Based Bulk Analysis
↓
ChurnGuard Dashboard

## Running the Application Locally

### 1. Clone or open the project

```bash
cd ~/customer-churn-ml
```

### 2. Activate the virtual environment

```bash
source venv/bin/activate
```

### 3. Start the FastAPI server

```bash
uvicorn app.main:app --reload
```

### 4. Open the application

Visit:

`http://127.0.0.1:8000/`

### 5. Run tests

If the project's test dependencies are installed, run:

```bash
python -m pytest -q
```

## Project Structure

```text
customer-churn-ml/
├── app/
│   ├── main.py
│   ├── templates/
│   └── static/
├── data/
│   └── telco_customer_churn.csv
├── figures/
├── models/
│   └── xgboost_churn_pipeline.joblib
├── notebooks/
├── reports/
├── test_data/
│   ├── churn_test.csv
│   ├── churn_test_2.csv
│   └── churn_test_100.csv
├── tests/
├── venv/
└── README.md
```

The structure above summarizes the principal project components; some directories may contain additional files.

## Team

| Member | Responsibility |
|---|---|
| Ronit Kumar Sinha | Data Understanding & EDA |
| Nilanjan Dey | Data Preprocessing & Feature Engineering |
| Akash Mitra | ML Modeling & Evaluation |
| Archismita Palit | ML Integration & Backend |
| Kaif Kamal | ML Analysis, Risk/Explanation, Frontend & Testing |

## Future Improvements

- Improve recall and F1-score through threshold tuning and further model experimentation.
- Evaluate model performance on additional unseen customer data.
- Refine customer-risk classification and calibration.
- Develop and validate retention recommendations.
- Add more robust CSV validation and error handling.
- Complete deployment and document the deployment process.
- Improve automated testing and application documentation.

## Important Notes

- Model metrics reported here are from the recorded test-set evaluation.
- Risk scores are model estimates, not guarantees of future customer behaviour.
- SHAP contributions explain model output and do not establish causation.
- The test CSV files are derived from the original dataset and should not be treated as independent evaluation data.

## Authentication, PostgreSQL, and prediction history

ChurnGuard uses PostgreSQL-backed user accounts and revocable server-side sessions. Passwords are hashed with Argon2id through `pwdlib`. Email verification is not implemented; registration creates an active account that can sign in immediately. The browser receives a signed, opaque session cookie marked `HttpOnly`, `SameSite=Lax`, and `Secure` when `APP_ENV=production`. The database stores only a SHA-256 hash of the session cookie. CSRF tokens are signed, bound to the session, returned to frontend code only when requested, and required in `X-CSRF-Token` on protected state-changing requests. Authentication secrets and database/email settings are read from environment variables; none are stored in browser storage.

### Public and protected routes

Public routes are `/` (landing page), `/login`, `/register`, `/forgot-password`, `/reset-password`, `/health`, `/static/*`, and `/predict/csv/template`. The health response contains only model availability. `/dashboard`, `/profile`, `/history`, all `/auth/history` operations, `/auth/me`, `/auth/csrf`, `/predict`, `/predict/csv`, `/validate/csv`, `/explain`, `/shap/global`, and `/metrics` require an authenticated session; state-changing protected requests also require CSRF validation. Browser page requests redirect to sign-in; protected API requests return HTTP 401.

### Database schema and migration workflow

Alembic migrations create these tables; the application never creates production tables during startup:

- `users`: UUID, normalized unique email, Argon2id password hash, active status, and creation time.
- `auth_sessions`: hashed opaque session token, hashed CSRF value, user foreign key, creation and expiry times. User and expiry indexes support lookups and cleanup.
- `password_reset_tokens`: hashed single-use token, user foreign key, creation/expiry times, and used time; user and expiry indexes.
- `prediction_runs`: owner foreign key, individual/bulk/explanation type, row count, timestamp; indexed by owner and time.
- `prediction_records`: run foreign key, label, churn probability, risk class, and limited recommendation text. No uploaded CSV, feature values, customer IDs, or supplied `Churn` labels are retained.
- `auth_rate_limits`: hashed IP/email scope, window start, and hit count. Raw IP and email rate-limit keys are not stored.

Configure `DATABASE_URL` with a PostgreSQL URL (the `postgres://` and `postgresql://` schemes are normalized to psycopg 3). To apply migrations, run `alembic upgrade head`. Inspect the current revision with `alembic current`. Before a production rollback, take and verify a database backup; `alembic downgrade -1` removes the objects in the selected migration and can delete account/session/history data. The initial migration can be fully reversed with `alembic downgrade base`.

### Environment configuration

Copy `.env.example` to `.env` and replace placeholders locally. `.env` is ignored by Git. Required values are:

- `DATABASE_URL`: PostgreSQL connection URL.
- `AUTH_SECRET_KEY`: at least 32 random bytes; generate locally with `openssl rand -hex 32`.
- `APP_ENV`: `development` locally; set to `production` behind HTTPS. Production authentication rejects non-PostgreSQL database URLs and sets secure cookies.

`SESSION_TTL_SECONDS` defaults to 12 hours and `RESET_TTL_SECONDS` to 30 minutes. `PUBLIC_BASE_URL` must be an HTTPS origin in production and is used to construct reset links. `AUTH_EXPOSE_RESET_TOKEN` defaults to false. For local reset testing only, explicitly set `APP_ENV=development` and `AUTH_EXPOSE_RESET_TOKEN=true`; the local reset page then displays a link returned only in development mode. Production never returns reset tokens.

SMTP delivery requires `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and provider credentials in `SMTP_USERNAME` and `SMTP_PASSWORD` where needed. `SMTP_STARTTLS` and `SMTP_USE_TLS` control transport security. Until a real SMTP provider is configured and delivery is verified, password-reset email delivery is not available; the API still returns the same generic response for known and unknown addresses. Automated tests mock the mail sender and do not send email.

### Local setup

Provision a local PostgreSQL database and user, then configure `.env` with that local URL and the values above. From the repository root:

```bash
source venv/bin/activate
pip install -r requirements.txt
set -a
source .env
set +a
alembic upgrade head
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/`, choose **Create an account**, and sign in. History is associated with the authenticated user, paginated, and deletable by that user. Each run stores only prediction outputs and limited recommendations. History remains until that user deletes it or the database retention policy is applied; there is no automatic history-expiration job yet. If prediction succeeds but the history transaction fails, ChurnGuard returns HTTP 503 and does not report a successful response.

Run automated tests with `venv/bin/python -m pytest -q`. The test suite uses a separate in-memory SQLite database and mocked email; it never uses production data. For a Render deployment later, provision PostgreSQL separately, configure the required secrets and HTTPS URL in the service environment, configure a verified SMTP provider, and apply migrations as a deliberate release/pre-deploy step. No Render settings or production resources were changed for this implementation.
