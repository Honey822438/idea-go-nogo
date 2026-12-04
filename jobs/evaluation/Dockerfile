# Evaluation image: harness, replay and drift report (run as a K8s Job / CronJob).
FROM python:3.12.8-slim AS build
WORKDIR /app
COPY jobs/evaluation/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.8-slim
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/common ./services/common
COPY services/agentlib ./services/agentlib
COPY services/validators ./services/validators
COPY services/__init__.py ./services/__init__.py
COPY jobs ./jobs
COPY eval ./eval
COPY rubrics ./rubrics
RUN chown -R 10001 /app/eval
USER 10001
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/services
CMD ["python", "jobs/evaluation/run_eval.py", "--only-labelled"]
