# --- Flask dev image ---
    FROM python:3.11-slim

    WORKDIR /app
    
    # Faster installs & clean image
    ENV PYTHONUNBUFFERED=1 \
        PIP_NO_CACHE_DIR=1
    
    COPY requirements.txt .
    RUN pip install -r requirements.txt
    
    # Copy backend code
    COPY . .
    
    # Expose Flask port
    EXPOSE 5000
    
    # Enable auto‑reload with Flask’s dev server
    ENV FLASK_APP=server.py FLASK_ENV=development
    
    CMD ["flask", "run", "--host=0.0.0.0", "--port=5000"]