FROM python:3.11-slim
WORKDIR /app
# Copy ai-layer first so the editable install in requirements.txt resolves correctly
COPY ai-layer/ /ai-layer/
RUN pip install --no-cache-dir -e /ai-layer
COPY fastapi-service/requirements.txt .
RUN grep -v "ai-layer" requirements.txt | pip install --no-cache-dir -r /dev/stdin
COPY fastapi-service/ .
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
