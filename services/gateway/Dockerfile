FROM python:3.12.8-slim AS build
WORKDIR /app
COPY services/gateway/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.8-slim
# apply published security fixes on top of the pinned base image
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/common ./common
COPY services/gateway/src ./src
COPY services/gateway/alembic.ini .
COPY services/gateway/migrations ./migrations
USER 10001
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
