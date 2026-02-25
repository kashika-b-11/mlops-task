"""
MLOps Batch Job: Rolling Mean Signal Generator
Mirrors MetaStackerBandit trading-signal pipelines.
"""

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging(log_file: str) -> logging.Logger:
    logger = logging.getLogger("mlops_job")
    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    fh = logging.FileHandler(log_file)
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(formatter)

    ch = logging.StreamHandler(sys.stderr)
    ch.setLevel(logging.INFO)
    ch.setFormatter(formatter)

    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def write_metrics(output_path: str, payload: dict) -> None:
    with open(output_path, "w") as f:
        json.dump(payload, f, indent=2)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config(config_path: str, logger: logging.Logger) -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(path) as f:
        config = yaml.safe_load(f)
    if not isinstance(config, dict):
        raise ValueError("Config must be a YAML mapping.")
    required = {"seed", "window", "version"}
    missing = required - config.keys()
    if missing:
        raise ValueError(f"Config missing required fields: {missing}")
    if not isinstance(config["seed"], int):
        raise ValueError("Config field 'seed' must be an integer.")
    if not isinstance(config["window"], int) or config["window"] < 1:
        raise ValueError("Config field 'window' must be a positive integer.")
    if not isinstance(config["version"], str):
        raise ValueError("Config field 'version' must be a string.")
    logger.info(
        f"Config loaded and validated — "
        f"seed={config['seed']}, window={config['window']}, version={config['version']}"
    )
    return config


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

def load_dataset(input_path: str, logger: logging.Logger) -> pd.DataFrame:
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    try:
        df = pd.read_csv(path)
    except Exception as e:
        raise ValueError(f"Failed to parse CSV: {e}")
    if df.empty:
        raise ValueError("Input CSV is empty.")
    if "close" not in df.columns:
        raise ValueError(
            f"Required column 'close' not found. "
            f"Columns present: {list(df.columns)}"
        )
    logger.info(f"Dataset loaded — {len(df)} rows, columns: {list(df.columns)}")
    return df


# ---------------------------------------------------------------------------
# Rolling mean
# ---------------------------------------------------------------------------

def compute_rolling_mean(series: pd.Series, window: int, logger: logging.Logger) -> pd.Series:
    """
    Compute rolling mean with min_periods=window.
    First (window-1) rows will be NaN — these rows receive signal=0
    but ARE counted in rows_processed (all rows are processed).
    """
    rolling_mean = series.rolling(window=window, min_periods=window).mean()
    nan_count = int(rolling_mean.isna().sum())
    logger.info(
        f"Rolling mean computed — window={window}, "
        f"NaN warm-up rows: {nan_count} (first window-1 rows, assigned signal=0)"
    )
    return rolling_mean


# ---------------------------------------------------------------------------
# Signal
# ---------------------------------------------------------------------------

def compute_signal(close: pd.Series, rolling_mean: pd.Series, logger: logging.Logger) -> pd.Series:
    """
    signal = 1 if close > rolling_mean, else 0.
    NaN rolling_mean rows (warm-up) -> signal = 0.
    All rows are included in rows_processed and signal_rate.
    """
    signal = (close > rolling_mean).astype(int)   # NaN comparison -> False -> 0
    signal = signal.fillna(0).astype(int)          # belt-and-suspenders
    logger.info(
        f"Signal generated — total rows: {len(signal)}, "
        f"signal=1: {int(signal.sum())}, signal=0: {int((signal == 0).sum())}"
    )
    return signal


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="MLOps Rolling Mean Signal Job")
    parser.add_argument("--input",    required=True, help="Path to input CSV file")
    parser.add_argument("--config",   required=True, help="Path to YAML config file")
    parser.add_argument("--output",   required=True, help="Path for output metrics JSON")
    parser.add_argument("--log-file", required=True, help="Path for log file")
    args = parser.parse_args()

    logger = setup_logging(args.log_file)
    start_time = time.time()

    logger.info(f"Job started at {datetime.now(timezone.utc).isoformat()}")
    logger.info(
        f"Arguments — input={args.input}, config={args.config}, "
        f"output={args.output}, log_file={args.log_file}"
    )

    version = "unknown"

    try:
        # 1. Load + validate config
        config  = load_config(args.config, logger)
        version = config["version"]
        seed    = config["seed"]
        window  = config["window"]

        # 2. Set reproducibility seed
        np.random.seed(seed)
        logger.info(f"NumPy random seed set to {seed}")

        # 3. Load + validate dataset
        df = load_dataset(args.input, logger)

        # 4. Compute rolling mean
        logger.info("Starting rolling mean computation...")
        rolling_mean = compute_rolling_mean(df["close"], window, logger)

        # 5. Compute signal
        logger.info("Starting signal generation...")
        signal = compute_signal(df["close"], rolling_mean, logger)

        # 6. Compute metrics — rows_processed = ALL rows in the dataset
        rows_processed = len(df)
        signal_rate    = float(signal.mean())
        latency_ms     = int((time.time() - start_time) * 1000)

        metrics = {
            "version":        version,
            "rows_processed": rows_processed,
            "metric":         "signal_rate",
            "value":          round(signal_rate, 4),
            "latency_ms":     latency_ms,
            "seed":           seed,
            "status":         "success",
        }

        write_metrics(args.output, metrics)
        logger.info(
            f"Metrics — rows_processed={rows_processed}, "
            f"signal_rate={signal_rate:.4f}, latency_ms={latency_ms}ms"
        )
        logger.info(f"Metrics written to {args.output}")
        logger.info(f"Job completed successfully at {datetime.now(timezone.utc).isoformat()}")

        print(json.dumps(metrics, indent=2))
        sys.exit(0)

    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.exception(f"Job failed: {e}")
        error_metrics = {
            "version":       version,
            "status":        "error",
            "error_message": str(e),
        }
        try:
            write_metrics(args.output, error_metrics)
            logger.info(f"Error metrics written to {args.output}")
        except Exception as write_err:
            logger.error(f"Could not write error metrics: {write_err}")
        logger.info(f"Job ended with error at {datetime.now(timezone.utc).isoformat()}")
        print(json.dumps(error_metrics, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
