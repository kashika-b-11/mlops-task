# MLOps Batch Job — Rolling Mean Signal Generator

A minimal MLOps-style batch job that computes a rolling mean signal over OHLCV data,
demonstrating reproducibility, observability, and deployment readiness.

---

## Project Structure

```
.
├── run.py           # Main batch job script
├── config.yaml      # Job configuration (seed, window, version)
├── data.csv         # Input OHLCV dataset (10,000 rows)
├── requirements.txt # Python dependencies
├── Dockerfile       # Container definition
├── metrics.json     # Sample output from a successful run
├── run.log          # Sample log from a successful run
└── README.md        # This file
```

---

## Local Run Instructions

### Prerequisites

- Python 3.9+
- pip

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the job

```bash
python run.py --input data.csv --config config.yaml --output metrics.json --log-file run.log
```

This will:
- Print final metrics JSON to **stdout**
- Write `metrics.json` with structured results
- Write `run.log` with detailed timestamped logs

---

## Docker Build & Run

### Build the image

```bash
docker build -t mlops-task .
```

### Run the container

```bash
docker run --rm mlops-task
```

The container:
- Includes `data.csv` and `config.yaml`
- Produces `metrics.json` and `run.log` inside `/app`
- Prints final metrics JSON to stdout
- Exits with code **0** on success, non-zero on failure

### Copy output files out of the container (optional)

```bash
# Create a named container, copy files, then remove it
docker run --name mlops-run mlops-task
docker cp mlops-run:/app/metrics.json ./metrics.json
docker cp mlops-run:/app/run.log ./run.log
docker rm mlops-run
```

---

## Configuration (`config.yaml`)

| Field     | Type    | Description                              |
|-----------|---------|------------------------------------------|
| `seed`    | integer | NumPy random seed for reproducibility   |
| `window`  | integer | Rolling mean window size                |
| `version` | string  | Pipeline version tag                    |

---

## Signal Logic

- Compute `rolling_mean` on the `close` column using `window` from config.
- First `window - 1` rows produce NaN rolling means → assigned `signal = 0`.
- All rows are counted in `rows_processed` and `signal_rate`.
- `signal = 1` if `close > rolling_mean`, else `signal = 0`.
- `signal_rate = mean(signal)` over all rows.

---

## Example `metrics.json`

```json
{
  "version": "v1",
  "rows_processed": 10000,
  "metric": "signal_rate",
  "value": 0.4989,
  "latency_ms": 18,
  "seed": 42,
  "status": "success"
}
```

### Error output format

```json
{
  "version": "v1",
  "status": "error",
  "error_message": "Description of what went wrong"
}
```

Metrics JSON is always written — in **both** success and error cases.

---

## Reproducibility

Running with the same `config.yaml` always produces identical `signal_rate` and
`rows_processed` values, regardless of environment.

---

## Observability

`run.log` contains timestamped entries for:
- Job start
- Config loaded and validated (seed / window / version)
- Rows loaded
- Rolling mean computation
- Signal generation summary
- Final metrics
- Job completion status
- Any exceptions or validation errors
