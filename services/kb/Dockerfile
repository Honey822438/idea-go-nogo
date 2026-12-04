FROM python:3.12.8-slim AS build
WORKDIR /app
COPY services/kb/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.8-slim
# apply published security fixes on top of the pinned base image
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
# fastembed pins a Pillow release with critical vulnerabilities; only text models are used here
RUN pip install --no-cache-dir --no-deps pillow==13.0.0
COPY services/common ./common
COPY services/kb/src ./src
# the cluster has no internet access for this pod, so the models are baked into the image
ENV FASTEMBED_CACHE_PATH=/app/models
RUN python -c "from src import embed; embed.warm_up()" && chmod -R a+rX /app/models
ENV HF_HUB_OFFLINE=1
USER 10001
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
