FROM python:3.12-slim
WORKDIR /app

# Desliga a telemetria do deepeval/deepteam (e evita o bug do sentry).
ENV DEEPEVAL_TELEMETRY_OPT_OUT=YES DO_NOT_TRACK=YES

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/data /app/logs
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
