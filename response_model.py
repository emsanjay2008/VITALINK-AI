import os
import joblib
import pandas as pd

MODEL_PATH = os.path.join(
    os.path.dirname(__file__),
    "response_time_model.joblib"
)

_model = None

SUPPORTED_RESPONSE_TYPES = {"ALS", "AMB", "BLS"}
SUPPORTED_MONTHS = {11, 12}


def load_model():
    global _model

    if _model is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError("Response model not found.")

        _model = joblib.load(MODEL_PATH)

    return _model


def predict_response_time(response_type, day_of_week, month):
    response_type = str(response_type).upper()

    if response_type not in SUPPORTED_RESPONSE_TYPES:
        raise ValueError("Unsupported response type.")

    if not 0 <= int(day_of_week) <= 6:
        raise ValueError("Day of week must be 0–6.")

    if int(month) not in SUPPORTED_MONTHS:
        raise ValueError("This experimental model supports November and December only.")

    model = load_model()

    sample = pd.DataFrame([{
        "response_type": response_type,
        "day_of_week": int(day_of_week),
        "month": int(month)
    }])

    prediction = float(model.predict(sample)[0])

    return {
        "predicted_response_time_minutes": round(prediction, 2),
        "model": "Random Forest",
        "data_source": "Historical San Francisco EMS data",
        "training_period": "November 14 to December 12, 2026",
        "is_live_eta": False,
        "experimental": True
    }
