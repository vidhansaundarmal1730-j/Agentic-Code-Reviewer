FROM python:3.12-slim

# Prevent Python from creating bytecode files
ENV PYTHONDONTWRITEBYTECODE=1

# Show logs immediately
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install project dependencies
COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir .

# Copy application and database migrations
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY alembic.ini ./

# Create a dedicated non-root application user
RUN groupadd --system app && \
    useradd --system --gid app --create-home --home-dir /app app && \
    chown -R app:app /app

# Run the application without root privileges
USER app

# API port
EXPOSE 8000

# Start FastAPI
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
