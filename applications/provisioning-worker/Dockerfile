FROM python:3.9-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY applications/provisioning-worker/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY applications/platform-api/app/ ./app/
COPY applications/provisioning-worker/worker.py ./worker.py

CMD ["python", "worker.py"]
