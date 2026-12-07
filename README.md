
# NEUROTRACE

### AI-Driven Financial Fraud Detection and Transaction Behaviour Intelligence System

## Overview

NEUROTRACE is a financial transaction intelligence prototype designed to identify suspicious behavioural deviations through structured transaction signatures, machine learning and historical transaction analysis.

The system combines an AI evaluation engine with an interactive financial monitoring dashboard and authenticated employee access.

## Key Features

- Behavioural transaction signature analysis
- Live transaction assessment
- Historical transaction monitoring
- Suspicious transaction identification
- Interactive transaction signature comparison
- Employee authentication and profile management
- Session management and login attempt protection
- Transaction search, filtering and pagination
- Internal AI model performance evaluation

## Technology Stack

| Component | Technology |
|---|---|
| Core Engine | Python |
| Machine Learning | RuleFit-style, XGBoost, Isolation Forest |
| Frontend | HTML5, CSS3, JavaScript |
| Backend | Python HTTP API |
| Data Storage | CSV, JSON |
| Authentication | Employee-based session authentication |

## Dataset

The system uses 50,000 synthetic banking transactions.

- Training: 35,000 transactions
- Validation: 7,500 transactions
- Testing: 7,500 transactions

No actual banking or customer data is used.

## Decision Mechanism

NEUROTRACE compares the current eight-character behavioural signature with the previous transaction signature.

- More than 70% deviation: Review required
- Otherwise: Normal
- No previous signature: Normal with insufficient history indication

Machine learning models provide internal analytical scores and performance evaluations.

The visible operational decision is rule-based rather than a direct AI classification. A Normal decision does not guarantee transaction legitimacy.

## Installation

Clone the repository and open the project directory.

Install the required dependencies:

    python -m pip install -r requirements.txt

Start the application:

    python dashboard.py

Open the following URL in your browser:

    http://127.0.0.1:8000/

AI model training occurs automatically during startup.

## Demo Access

Employee ID: NT001

Password: Neuro@2026

All employee records and credentials are fictional and intended exclusively for local demonstration.

## Security Features

- Employee-based authentication
- Protected dashboard and transaction APIs
- Session expiration after 30 minutes
- Temporary blocking after repeated failed login attempts
- Employee profile management
- Secure session token generation

## Project Status

Functional research and engineering prototype.

## Limitations

NEUROTRACE is developed for educational, research and demonstration purposes using synthetic financial data.

The authentication and storage mechanisms are not production-grade. The application is intended for local execution and must not be exposed directly to a public network.

## Author

Thagavin S M

## Project Domain

Artificial Intelligence | Machine Learning | Financial Technology |
Fraud Detection | Behavioural Intelligence
