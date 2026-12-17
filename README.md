# Paala Alert (hackathon build)

Small tool for north India farmers: register location/crop/sowing date, score tonight's frost risk each afternoon, and send a Hindi voice note on Telegram when risk is high.

**Status:** Step 1 complete (frost score pure function + tests). Waiting for confirmation before Step 2.

## Architecture (current / planned)

```text
[React + Vite (Amplify)] --register/history--> [API Gateway] --> [Lambda: register/read]
                                                        \
                                                         --> [DynamoDB: farms, alerts]

[EventBridge schedule (daily afternoon IST)] --> [Lambda: daily_check]
                                                    |--> Open-Meteo forecast (min temp, dew point, wind, cloud)
                                                    |--> frost_score (pure function, config/frost_thresholds.json)
                                                    |--> DynamoDB (store score/alert state; prevent duplicate night alert)
                                                    |--> Polly (Hindi voice note) --> S3 (audio)
                                                    `--> Telegram bot message + voice note

Backtest (offline script, Step 2): Open-Meteo historical FORECAST data + user-supplied frost-night CSV -> hits/misses/false alarms
```

## Repo layout

- `config/frost_thresholds.json` — agronomic thresholds and band cutoffs (each has a `source` field; unsourced values marked `TODO`).
- `backend/frost_score/` — pure frost-risk scoring function.
- `backend/tests/` — unit tests.
- `frontend/` — React + Vite (Step 4).

## Setup (so far)

Requirements: Python 3.14+ (tested with 3.14.2), pytest.

```powershell
python -m pip install --user pytest
python -m pytest backend/tests/test_frost_score.py -v
```

## Rules / safety

- No agronomic thresholds invented as validated truth: all threshold values live in `config/frost_thresholds.json` with `source` fields; unconfirmed values are marked `TODO`.
- No real/sample data presented as real; no invented accuracy/testimonials.
- No secrets in git. Telegram token will be stored in SSM Parameter Store (planned).
- Weather API failure must be logged and must not trigger an alert based on missing data.
- Least-privilege IAM for deployed Lambdas (planned in SAM).

## Step 1 verification

See "How to verify" in the project handoff / chat.
