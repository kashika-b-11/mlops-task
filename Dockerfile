FROM python:3.9-slim

WORKDIR /app

# Install dependencies (layer-cached)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all required files
COPY run.py      .
COPY config.yaml .
COPY data.csv    .

# Run the batch job
# - metrics.json and run.log are written inside /app inside the container
# - stdout receives the final metrics JSON
# - exit code 0 on success, non-zero on failure
CMD ["python", "run.py", \
     "--input",    "data.csv", \
     "--config",   "config.yaml", \
     "--output",   "metrics.json", \
     "--log-file", "run.log"]
