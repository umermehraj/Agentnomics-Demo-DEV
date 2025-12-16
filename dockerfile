# Stage 1: Build React frontend
FROM node:18 AS frontend

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Backend + static build
FROM python:3.11-slim AS backend

WORKDIR /app

# Install system dependencies for PostgreSQL and compilation
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install backend dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY backend/ ./backend/

# Copy other necessary files (excluding SQLite database)
COPY stores/ ./stores/
COPY *.py ./

# Copy frontend static files to be served by Flask
COPY --from=frontend /app/frontend/build ./frontend/build

# Create environment file for runtime
RUN echo "FLASK_ENV=production" > .env

# PostgreSQL will be configured via environment variables at runtime
EXPOSE 5001

# Start Flask server from backend directory
WORKDIR /app/backend
CMD ["python", "server.py"]