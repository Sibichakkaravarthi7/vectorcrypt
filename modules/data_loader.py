"""
data_loader.py
--------------
Handles all data-fetching responsibilities:
  - read_crypto_tickers : loads the local CSV of top-2500 crypto tickers
  - download_ohlcv      : fetches max-period daily OHLCV from Yahoo Finance
"""

import os
import pandas as pd
import yfinance as yf

# Path is relative to the project root (where app.py lives)
_TICKERS_CSV = os.path.join(
    os.path.dirname(__file__), "..", "assets", "dataCleaning", "cryptoTickers.csv"
)


def read_crypto_tickers() -> list[dict]:
    """
    Read the pre-built CSV of top-2500 tickers (produced by CoinGeckoToCsv.ipynb).

    Returns
    -------
    list of dicts  [{"ticker": "BTC-USD", "name": "Bitcoin"}, ...]
    """
    df = pd.read_csv(_TICKERS_CSV)

    required = {"ticker", "name"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV is missing columns: {missing}")

    # Drop rows where either field is NaN / empty
    df = df.dropna(subset=list(required))
    df = df[df["ticker"].str.strip() != ""]

    return df[["ticker", "name"]].to_dict(orient="records")


def download_ohlcv(ticker: str) -> tuple[pd.DataFrame, str]:
    """
    Download full daily OHLCV history from Yahoo Finance for `ticker`.

    Returns
    -------
    (DataFrame with DatetimeIndex, name-of-close-column)
    """
    raw = yf.download(ticker, period="max", interval="1d", auto_adjust=True)

    if raw.empty:
        raise ValueError(f"Yahoo Finance returned no data for ticker '{ticker}'.")

    # yfinance ≥ 0.2 uses MultiIndex columns when auto_adjust=True
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = ["_".join(col).strip() for col in raw.columns.values]

    # Identify the Close column
    if "Close" in raw.columns:
        close_col = "Close"
    elif f"Close_{ticker}" in raw.columns:
        close_col = f"Close_{ticker}"
    else:
        available = list(raw.columns)
        raise ValueError(
            f"Could not find a 'Close' column for '{ticker}'. "
            f"Available columns: {available}"
        )

    df = raw.dropna(subset=[close_col])

    if len(df) < 61:
        raise ValueError(
            f"Not enough data for '{ticker}' — need at least 61 rows, got {len(df)}."
        )

    return df, close_col
