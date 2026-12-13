# VITALINK AI – Response-Time Model Card

## Model overview

| Field | Details |
|---|---|
| Model | Random Forest Regressor |
| Output | Experimental predicted response time in minutes |
| Features | Response type, day of week, month |
| Response types | ALS, AMB, BLS |
| Supported months | November (11), December (12) |
| Intended use | Educational hackathon prototype and model demonstration |
| NOT for | Live ETA, emergency dispatch, clinical decisions, or operational planning |

## Data source

The model uses historical San Francisco Emergency Medical Services
response-time records.

Dataset:
https://data.sf.gov/dataset/EMSA-Emergency-Medical-Services-Response-Times-Dat/faug-73ss

API:
https://data.sfgov.org/resource/faug-73ss.json

A category-balanced sample of 15,000 records was used:
- ALS: 5,000 records
- AMB: 5,000 records
- BLS: 5,000 records

Sample date range: November 14 to December 12, 2026.

This is San Francisco data. It is not Tamil Nadu or Chennai ambulance data.
The balanced sample does not represent the actual population proportions
of emergency response categories.

## Training methodology

- Algorithm: Random Forest Regressor.
- Number of trees: 200.
- Random state: 42.
- Minimum samples per leaf: 5.
- Preprocessing: One-hot encoding for response type.
- Numeric features: Day of week and month.
- Training records: 12,000.
- Testing records: 3,000.
- Split: Chronologically sorted records, approximately 80/20.

Important split limitation:
The records contain dates but not meaningful time-of-day variation.
The chronological row split has records from December 8 on both sides
of the split. Therefore, this is not a strict date-disjoint evaluation.

## Measured performance

| Metric | Result |
|---|---:|
| Mean Absolute Error (MAE) | 2.959 minutes |
| Root Mean Squared Error (RMSE) | 4.464 minutes |
| R-squared (R²) | 0.211 |
| Median baseline MAE | 3.283 minutes |

The MAE is approximately 9.9% lower than the median baseline on this
particular test split.

These results indicate limited predictive explanatory power.
They do not establish reliable real-world ETA performance.

## Important limitations

- The dataset represents San Francisco, not the intended deployment region.
- The sample covers only November and December 2026.
- The model supports only those two months.
- Inputs do not include location, traffic, road conditions, incident severity,
  ambulance availability, or time of day.
- The category-balanced sample differs from real-world category proportions.
- The evaluation split includes the same calendar date on both sides.
- Performance has not been independently validated or tested in live operations.
- Predictions must not be used to make emergency dispatch decisions.

## Required safety statement

This model is an experimental educational component of a student prototype.
Its output is a historical-data-based estimate, not a live ambulance ETA.
It is not clinically validated and must not be used for real emergency
dispatch, patient care, or operational decisions.

In an actual emergency in India, contact the appropriate emergency service.

## Reproduction

The model artifact is stored at:

`ml/response_time_model.joblib`

The inference implementation is:

`ml/response_model.py`

The API endpoint is:

`POST /api/response-time-prediction`
