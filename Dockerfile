FROM node:24-bookworm-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --home-dir /app --uid 10001 argus
WORKDIR /app
COPY requirements.txt ./
# The Linux CPU wheel uses the same XGBoost API and skips the CUDA dependencies.
RUN sed -i 's/^xgboost==/xgboost-cpu==/' requirements.txt \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY --from=frontend /frontend/dist/ ./frontend/dist/
USER argus
EXPOSE 8020
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8020"]
