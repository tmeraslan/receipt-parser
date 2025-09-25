FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# שים לב: כאן חובה לכלול python-multipart
RUN pip install --no-cache-dir \
    fastapi \
    "uvicorn[standard]" \
    openai \
    aiohttp \
    python-dotenv \
    pydantic \
    python-multipart

COPY app/ ./app/

RUN useradd -m -u 10001 appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
