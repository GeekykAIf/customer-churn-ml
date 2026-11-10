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

Reusable CSV fixtures are stored in `test_data/`:

| File | Number of customers |
|---|---:|
| `churn_test.csv` | 3 |
| `churn_test_2.csv` | 10 |
| `churn_test_100.csv` | 100 |
| `churnguard_sample_with_actual_churn.csv` | 12 |

The CSV upload workflow has been tested successfully with the three-customer dataset.

The first three fixtures contain customer features without identifiers or actual churn labels. `churnguard_sample_with_actual_churn.csv` also includes the `Churn` target column to exercise CSV result display when actual labels are supplied. It has no customer ID or direct contact fields and contains no missing or duplicate rows. These small fixtures are for workflow testing, not independent model evaluation.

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
PYTHONPATH=backend uvicorn app.main:app --reload
```

### 4. Open the application

Visit:

`http://127.0.0.1:8000/`

### 5. Run tests

If the project's test dependencies are installed, run:

```bash
venv/bin/python -m pytest -q
```

## Project Structure

```text
customer-churn-ml/
├── frontend/
│   ├── pages/
│   │   ├── index.html
│   │   ├── landing.html
│   │   ├── auth.html
│   │   └── account.html
│   └── assets/
│       ├── css/
│       ├── js/
│       └── images/
├── backend/
│   ├── app/
│   │   ├── auth/
│   │   └── main.py
│   ├── alembic/
│   │   └── versions/
│   ├── alembic.ini
│   └── requirements.txt
├── data/
├── models/
├── reports/
├── notebooks/
├── figures/
├── docs/
├── scripts/
├── test_data/
├── tests/
├── pytest.ini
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

## Authentication, password reset, and prediction history

ChurnGuard uses PostgreSQL-backed accounts and revocable server-side sessions. Passwords are hashed with Argon2id through `pwdlib`. Registration creates an active account that can sign in immediately. The database stores a hash of each opaque session token. CSRF tokens are bound to the session and required in `X-CSRF-Token` on protected state-changing requests. Authentication secrets and database/email settings are read from environment variables.

Password-reset links are sent to the registered account email. Reset tokens are cryptographically random, stored only as hashes, expire after 30 minutes by default, and can be used once. A successful reset hashes the new password with Argon2id and revokes existing sessions. The application never returns reset tokens in API responses or renders them in its pages; `AUTH_EXPOSE_RESET_TOKEN` must remain `false`. Reset requests use the same generic response for registered and unregistered addresses and are limited to 3 requests per email and 10 per IP per hour.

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

Configure DATABASE_URL with a PostgreSQL URL (the postgres:// and postgresql:// schemes are normalized to psycopg 3).

From the repository root, apply migrations using:

PYTHONPATH=backend alembic -c backend/alembic.ini upgrade head

Inspect the current revision using:

PYTHONPATH=backend alembic -c backend/alembic.ini current

Before a production rollback, take and verify a database backup. A downgrade can delete account, session, and prediction-history data.

### Environment configuration

Copy `.env.example` to `.env` and replace placeholders locally. `.env` is ignored by Git. Required values are:

- `DATABASE_URL`: PostgreSQL connection URL.
- `AUTH_SECRET_KEY`: at least 32 random bytes; generate locally with `openssl rand -hex 32`.
- `APP_ENV`: `development` locally; set to `production` behind HTTPS. Production authentication rejects non-PostgreSQL database URLs and sets secure cookies.

`SESSION_TTL_SECONDS` defaults to 12 hours. `PASSWORD_RESET_TOKEN_EXPIRY_MINUTES` defaults to 30 minutes. Set `FRONTEND_URL` to the frontend origin used in reset emails; production must use HTTPS. `PUBLIC_BASE_URL` is accepted as a compatibility fallback. Reset tokens are never exposed in development or production, regardless of `AUTH_EXPOSE_RESET_TOKEN`.

SMTP settings can use `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, `SMTP_USERNAME`, and `SMTP_PASSWORD`. The optional `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_FROM`, `EMAIL_USERNAME`, and `EMAIL_PASSWORD` variables take precedence over their SMTP equivalents. `SMTP_STARTTLS` and `SMTP_USE_TLS` control transport security. If delivery is unavailable, the endpoint keeps its generic response and does not provide a token fallback. Automated tests mock email delivery.

### Local password-reset email testing with Mailpit

The local Mailpit executable and archive are developer tools and are not part of the project source. Start Mailpit from the repository root, binding both services to loopback:

```bash
./mailpit --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025
```

For local development, configure `.env` with `APP_ENV=development`, `FRONTEND_URL=http://127.0.0.1:8000`, `EMAIL_HOST=127.0.0.1`, `EMAIL_PORT=1025`, and `EMAIL_FROM=security@churnguard.local`. Set `SMTP_STARTTLS=false`, `SMTP_USE_TLS=false`, and keep `AUTH_EXPOSE_RESET_TOKEN=false`. Open the Mailpit inbox at `http://127.0.0.1:8025`, request a reset, and follow the link in the captured message. Do not copy reset tokens into logs, shell history, or the application interface.

The local rate-limit helper is documented in [Local password-reset rate-limit testing](docs/local-password-reset-rate-limits.md). It clears development buckets without changing the production limits.

### Local setup

Provision a local PostgreSQL database and user, then configure `.env` with that local URL and the values above. From the repository root:

```bash
source venv/bin/activate

# Install backend dependencies
pip install -r backend/requirements.txt

# Load environment variables
set -a
source .env
set +a

# Apply database migrations
PYTHONPATH=backend alembic -c backend/alembic.ini upgrade head

# Start FastAPI
PYTHONPATH=backend uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/`, choose **Create an account**, and sign in. History is associated with the authenticated user, paginated, and deletable by that user. Each run stores only prediction outputs and limited recommendations. History remains until that user deletes it or the database retention policy is applied; there is no automatic history-expiration job yet. If prediction succeeds but the history transaction fails, ChurnGuard returns HTTP 503 and does not report a successful response.

Run automated tests with `venv/bin/python -m pytest -q`. The test suite uses an isolated in-memory SQLite database and mocked email delivery. For deployment, configure PostgreSQL, secrets, an HTTPS `FRONTEND_URL`, and a verified SMTP provider in the service environment, then apply Alembic migrations as a deliberate release step.


### Render deployment

Keep the Render Root Directory empty so the repository root remains the deployment context.

**Build Command:**

```bash
pip install -r backend/requirements.txt
```

**Start Command:**

```bash
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
```

Configure the required environment variables in the Render dashboard. These include `DATABASE_URL`, `AUTH_SECRET_KEY`, `APP_ENV`, `FRONTEND_URL`, and the SMTP settings required for password-reset email delivery.

Apply Alembic database migrations as a deliberate release step before relying on the updated application.
