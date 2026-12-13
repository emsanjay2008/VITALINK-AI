from flask import Blueprint, request, jsonify
from ml.response_model import (
    predict_response_time,
    SUPPORTED_RESPONSE_TYPES,
    SUPPORTED_MONTHS
)

response_api = Blueprint("response_api", __name__)


@response_api.route(
    "/api/response-time-prediction",
    methods=["POST"]
)
def response_time_prediction():

    try:
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify({
                "success": False,
                "error": "A valid JSON object is required."
            }), 400

        required = [
            "response_type",
            "day_of_week",
            "month"
        ]

        missing = [
            field for field in required
            if field not in data
        ]

        if missing:
            return jsonify({
                "success": False,
                "error": "Missing required fields",
                "missing_fields": missing
            }), 400

        response_type = str(data["response_type"]).upper()

        if response_type not in SUPPORTED_RESPONSE_TYPES:
            return jsonify({
                "success": False,
                "error": "Unsupported response type."
            }), 400

        day = int(data["day_of_week"])
        month = int(data["month"])

        if not 0 <= day <= 6:
            return jsonify({
                "success": False,
                "error": "Day of week must be 0–6."
            }), 400

        if month not in SUPPORTED_MONTHS:
            return jsonify({
                "success": False,
                "error": "This experimental model supports November and December only."
            }), 400

        result = predict_response_time(
            response_type=response_type,
            day_of_week=day,
            month=month
        )

        return jsonify({
            "success": True,
            "prediction": result,
            "disclaimer": (
                "Experimental estimate based on a category-balanced sample "
                "of historical San Francisco EMS data from November–December 2026. "
                "Not a live ETA, clinical assessment, or emergency dispatch recommendation. "
                "Not validated for real-world use."
            )
        })

    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "error": "Invalid input values."
        }), 400

    except Exception:
        return jsonify({
            "success": False,
            "error": "Prediction service unavailable."
        }), 503
