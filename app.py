"""
app.py
------
Flask backend for CryptoPredictor.

Routes
------
GET  /                    → serves static/index.html
GET  /api/tickers         → [{"ticker": ..., "name": ...}, ...]
POST /api/predict         → runs LSTM pipeline, returns JSON results

Run
---
    python app.py            # development server on http://localhost:5000
"""

import logging
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

from modules.data_loader import read_crypto_tickers, download_ohlcv
from modules.predictor import run_prediction

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = Flask(__name__, static_folder="static")
CORS(app)  # allow browser-side fetch from any origin during development

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Static file serving
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory("static", path)


# ---------------------------------------------------------------------------
# API: tickers
# ---------------------------------------------------------------------------

@app.get("/api/tickers")
def api_tickers():
    """
    Return the list of top-2500 crypto tickers.

    Response
    --------
    200 [{"ticker": "BTC-USD", "name": "Bitcoin"}, ...]
    500 {"error": "..."}
    """
    try:
        tickers = read_crypto_tickers()
        return jsonify(tickers), 200
    except Exception as exc:
        log.exception("Failed to load tickers")
        return jsonify({"error": str(exc)}), 500


# ---------------------------------------------------------------------------
# API: predict
# ---------------------------------------------------------------------------

@app.post("/api/predict")
def api_predict():
    """
    Run the LSTM prediction pipeline.

    Request body (JSON)
    -------------------
    {
        "ticker" : "BTC-USD",
        "name"   : "Bitcoin",
        "epochs" : 10,           // 1–50
        "days"   : 30            // 1–90
    }

    Response (JSON)
    ---------------
    {
        "ticker"     : "BTC-USD",
        "name"       : "Bitcoin",
        "historical" : [{"date": "2020-01-01", "price": 7200.0}, ...],
        "test_actual": [...],
        "test_pred"  : [...],
        "forecast"   : [{"date": "2025-04-01", "price": 82000.0}, ...],
        "ticker_info": {"min_price": ..., "max_price": ..., "last_price": ...}
    }

    Errors
    ------
    400  missing / invalid parameters
    422  not enough market data
    500  unexpected server error
    """
    body = request.get_json(force=True, silent=True) or {}

    # ── Validate inputs ───────────────────────────────────────────────────
    ticker = body.get("ticker", "").strip()
    name   = body.get("name", ticker)
    epochs = int(body.get("epochs", 10))
    days   = int(body.get("days", 30))

    if not ticker:
        return jsonify({"error": "Field 'ticker' is required."}), 400
    if not (1 <= epochs <= 50):
        return jsonify({"error": "'epochs' must be between 1 and 50."}), 400
    if not (1 <= days <= 90):
        return jsonify({"error": "'days' must be between 1 and 90."}), 400

    # ── Fetch data ────────────────────────────────────────────────────────
    log.info("Downloading OHLCV for %s …", ticker)
    try:
        df, close_col = download_ohlcv(ticker)
    except ValueError as exc:
        log.warning("Data error for %s: %s", ticker, exc)
        return jsonify({"error": str(exc)}), 422
    except Exception as exc:
        log.exception("Unexpected error fetching data for %s", ticker)
        return jsonify({"error": f"Data fetch failed: {exc}"}), 500

    # ── Train & predict ───────────────────────────────────────────────────
    log.info("Running LSTM for %s | epochs=%d days=%d", ticker, epochs, days)
    try:
        result = run_prediction(df, close_col, epochs=epochs, days_ahead=days)
    except Exception as exc:
        log.exception("Prediction failed for %s", ticker)
        return jsonify({"error": f"Prediction failed: {exc}"}), 500

    result["ticker"] = ticker
    result["name"]   = name
    log.info("Prediction complete for %s", ticker)
    return jsonify(result), 200


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
