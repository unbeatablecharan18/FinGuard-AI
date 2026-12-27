FROM node:24-bookworm-slim AS frontend
WORKDIR /src
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 FINGUARD_DATA=/data
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 appuser && mkdir /data && chown appuser:appuser /data
COPY finguard/ ./finguard/
COPY --from=frontend /src/dist ./frontend/dist
USER appuser
EXPOSE 8000
CMD ["python","-m","uvicorn","finguard.api:app","--host","0.0.0.0","--port","8000","--workers","1","--proxy-headers","--forwarded-allow-ips","172.29.93.2"]
