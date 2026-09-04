# Customer Churn Prediction Using ML & Predictive Analytics

## Project Information

**Course:** CSBS-3  
**Group:** Group-12  
**Project Type:** Mini Project  
**Academic Year:** 2026-27

## Project Objective

The objective of this project is to develop a machine learning-based customer churn prediction system that estimates the likelihood of a customer leaving a service.

The proposed system will also classify customers according to churn risk and provide an explanation of important factors associated with the prediction. A retention recommendation module will be developed to suggest possible customer-retention actions.

## Dataset

The project uses the Telco Customer Churn dataset containing:

- 7,043 customer records
- 21 attributes
- Demographic information
- Customer tenure
- Service information
- Contract information
- Billing and payment information
- Churn status

The target variable is `Churn`.

## Current Progress

### Completed: Data Understanding and Exploratory Data Analysis

The following activities have been completed:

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

## Preliminary Findings

Initial EDA indicates that:

- Approximately 26.54% of customers have churned.
- Customers with shorter tenure show higher observed churn rates.
- Month-to-month contract customers show substantially higher churn rates than customers with longer contracts.
- Churned customers generally show higher monthly charges.
- Electronic-check users show a comparatively high observed churn rate.
- Fiber-optic customers show higher observed churn than DSL customers.
- Customers without online security or technical support show higher observed churn.
- Senior customers show a higher observed churn rate than non-senior customers.

These observations represent associations found in the dataset and do not by themselves establish causation.

## Next Steps

1. Data preprocessing
2. Missing-value handling
3. Feature encoding
4. Train-test split
5. Class imbalance handling
6. Feature engineering
7. Machine learning model training
8. Model comparison and evaluation
9. Hyperparameter tuning
10. Final model selection
11. Churn probability estimation
12. Customer risk classification
13. Prediction explanation
14. Retention recommendation module
15. Dashboard/application development
16. Testing and deployment
17. Final documentation

## Planned Machine Learning Models

The project will investigate multiple classification models, including:

- Logistic Regression
- Decision Tree
- Random Forest
- Gradient Boosting
- XGBoost / LightGBM where appropriate

Models will be evaluated using:

- Precision
- Recall
- F1-score
- ROC-AUC
- Confusion Matrix

## Project Workflow

Customer Data  
↓  
Data Cleaning  
↓  
Exploratory Data Analysis  
↓  
Feature Engineering  
↓  
Data Preprocessing  
↓  
Class Imbalance Handling  
↓  
Model Training  
↓  
Model Comparison  
↓  
Final Model Selection  
↓  
Churn Probability  
↓  
Risk Classification  
↓  
Prediction Explanation  
↓  
Retention Recommendation  
↓  
Dashboard / Application

## Team

| Member | Responsibility |
| Ronit Kumar Sinha | Data Understanding & EDA |
| Nilanjan Dey | Data Preprocessing & Feature Engineering |
| Akash Mitra | ML Modeling & Evaluation |
| Archismita Palit | ML Integration & Backend |
| Kaif Kamal | ML Analysis, Risk/Explanation, Frontend & Testing |

## Note

The current repository represents the initial Data Understanding and EDA phase of the project. Machine learning modeling and application development are planned as the next stages.
