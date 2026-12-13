# Model Card - VITALINK AI Urgency Suggestion Model

| | |
|---|---|
| **Version** | synthetic-lr-1.0 |
| **Type** | Supervised multiclass classifier: `StandardScaler` + multinomial `LogisticRegression` (scikit-learn) |
| **Output** | Suggested urgency level: Low / Moderate / High / Critical, with class probabilities |
| **Intended use** | Hackathon prototype demonstrating *explainable* decision support for dispatchers |
| **NOT for** | Real triage, real dispatch, clinical decisions, or any use involving real patients |

## Training data - synthetic
No real crash or patient data was used. `train_model.py` samples 8,000 synthetic incidents
(accident type, people affected, reported symptoms, hazards, night-time) and labels them with a
transparent severity score whose weights are the authors' **assumptions**, plus Gaussian noise and
6 % random label noise. The classifier therefore learns an approximation of those assumptions.

## Measured performance (on the synthetic hold-out set only)
| Metric | Value |
|---|---|
| Test accuracy vs synthetic labels | 0.739 |
| Test macro-F1 vs synthetic labels | 0.745 |
| Majority-class baseline accuracy | 0.373 |
| Hold-out size | 2,000 synthetic records |

**These numbers describe agreement with the synthetic labelling rule. They are not real-world
accuracy and must never be presented as clinical performance.** Full confusion matrix: `metrics.json`.

## Explainability
For the predicted class, each feature's contribution is `coefficient x standardised value` (a
direct readout of the linear model). The interface shows the top contributing factors, whether
each raises or lowers the score, the class probabilities, the confidence margin, and missing information.

## Components that are NOT machine learning
1. **Keyword extraction** - plain substring matching converts free text (e.g. "not breathing") into
   structured flags. English only.
2. **Safety rule** - if unconscious / severe bleeding / breathing difficulty is reported, the displayed
   suggestion is raised to at least *High*. Always shown separately and labelled "not ML".

## Known limitations
- Trained on synthetic data; no clinical or real-world validation.
- Learns only the assumptions encoded in the generator; cannot discover real patterns.
- Free-text understanding is keyword-based, English only, and misses negations ("not bleeding").
- Ignores age, pre-existing conditions, vehicle speed, road type, and time-to-hospital.
- Probabilities from logistic regression are not calibrated against real outcomes.

## Required human oversight
Output is advisory. A trained dispatcher or medical professional makes all decisions and may override
the suggestion (overrides are recorded). Emergency triage protocols always take precedence.

## Reproduce
```
python ml/train_model.py
```
