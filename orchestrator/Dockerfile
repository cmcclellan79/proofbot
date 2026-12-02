# Proof Bot orchestrator: one image, two entrypoints.
#   API (default):  uvicorn proofbot.api:app
#   Worker:         python -m proofbot.worker
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY proofbot ./proofbot

ENV PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 proofbot
USER proofbot

EXPOSE 8000
CMD ["uvicorn", "proofbot.api:app", "--host", "0.0.0.0", "--port", "8000"]
