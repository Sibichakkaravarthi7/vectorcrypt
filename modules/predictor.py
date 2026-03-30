"""
predictor.py
------------
All ML logic lives here:
  - build_model    : constructs the stacked-LSTM architecture
  - run_prediction : end-to-end pipeline (scale → train → predict → future forecast)

Kept framework-agnostic so it can be called from Flask, FastAPI, or a CLI.
"""

import os
import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler
from keras.models import Sequential
from keras.layers import Dense, LSTM

# Suppress TensorFlow noise
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

_LOOKBACK = 60          # number of historical days fed into the model
_TRAIN_RATIO = 0.80     # fraction of data used for training


# ---------------------------------------------------------------------------
# Model factory
# ---------------------------------------------------------------------------

def build_model(lookback: int = _LOOKBACK) -> Sequential:
    """
    Return a compiled two-layer stacked-LSTM model.

    Architecture
    ------------
    LSTM(50, return_sequences=True)  →  LSTM(50)  →  Dense(25)  →  Dense(1)
    """
    model = Sequential([
        LSTM(50, return_sequences=True, input_shape=(lookback, 1)),
        LSTM(50, return_sequences=False),
        Dense(25),
        Dense(1),
    ])
    model.compile(optimizer="adam", loss="mean_squared_error")
    return model


# ---------------------------------------------------------------------------
# Training helpers
# ---------------------------------------------------------------------------

def _make_sequences(scaled: np.ndarray, lookback: int):
    """Convert a scaled 1-D array into (X, y) supervised-learning pairs."""
    X, y = [], []
    for i in range(lookback, len(scaled)):
        X.append(scaled[i - lookback : i, 0])
        y.append(scaled[i, 0])
    return np.array(X), np.array(y)


# ---------------------------------------------------------------------------
# Main prediction pipeline
# ---------------------------------------------------------------------------

def run_prediction(
    df: pd.DataFrame,
    close_col: str,
    epochs: int,
    days_ahead: int,
    lookback: int = _LOOKBACK,
) -> dict:
    """
    Full LSTM pipeline.

    Parameters
    ----------
    df          : OHLCV DataFrame with DatetimeIndex
    close_col   : name of the Close column inside `df`
    epochs      : number of training epochs
    days_ahead  : how many future days to forecast
    lookback    : window size (default 60 days)

    Returns
    -------
    dict with keys:
        "historical"  : list of {"date": str, "price": float}
        "test_actual" : list of {"date": str, "price": float}
        "test_pred"   : list of {"date": str, "price": float}
        "forecast"    : list of {"date": str, "price": float}
        "ticker_info" : {"min_price": float, "max_price": float, "last_price": float}
    """
    # ── 1. Extract close prices ──────────────────────────────────────────
    prices = df[[close_col]].values          # shape (N, 1)
    dates  = df.index

    # ── 2. Scale ─────────────────────────────────────────────────────────
    scaler = MinMaxScaler(feature_range=(0, 1))
    scaled = scaler.fit_transform(prices)

    # ── 3. Train / test split ────────────────────────────────────────────
    split = int(len(scaled) * _TRAIN_RATIO)
    train_scaled = scaled[:split]

    X_train, y_train = _make_sequences(train_scaled, lookback)
    X_train = X_train.reshape(X_train.shape[0], X_train.shape[1], 1)

    # ── 4. Build & train ─────────────────────────────────────────────────
    model = build_model(lookback)
    model.fit(X_train, y_train, batch_size=1, epochs=epochs, verbose=0)

    # ── 5. In-sample test predictions ───────────────────────────────────
    test_input = scaled[split - lookback:]
    X_test = []
    for i in range(lookback, len(test_input)):
        X_test.append(test_input[i - lookback : i, 0])
    X_test = np.array(X_test).reshape(-1, lookback, 1)

    test_preds = scaler.inverse_transform(model.predict(X_test))
    test_dates = dates[split:]

    # ── 6. Future forecast ───────────────────────────────────────────────
    future_window = scaled[-lookback:].copy()
    future_prices = []

    for _ in range(days_ahead):
        inp = future_window.reshape(1, lookback, 1)
        pred = model.predict(inp, verbose=0)          # scaled
        future_prices.append(pred[0, 0])
        future_window = np.append(future_window[1:], pred, axis=0)

    future_prices_real = scaler.inverse_transform(
        np.array(future_prices).reshape(-1, 1)
    ).flatten()

    last_date = dates[-1]
    future_dates = pd.date_range(
        start=last_date + pd.Timedelta(days=1), periods=days_ahead
    )

    # ── 7. Serialise ─────────────────────────────────────────────────────
    def _to_records(date_idx, values):
        return [
            {"date": str(d.date()), "price": round(float(v), 6)}
            for d, v in zip(date_idx, values)
        ]

    return {
        "historical": _to_records(dates, prices.flatten()),
        "test_actual": _to_records(test_dates, prices[split:].flatten()),
        "test_pred":   _to_records(test_dates, test_preds.flatten()),
        "forecast":    _to_records(future_dates, future_prices_real),
        "ticker_info": {
            "min_price":  round(float(prices.min()), 6),
            "max_price":  round(float(prices.max()), 6),
            "last_price": round(float(prices[-1][0]), 6),
        },
    }
