#!/bin/bash

# Terminate any process running on port 5001
echo "Terminating processes on port 5001..."
lsof -ti:5001 | xargs kill -9 2>/dev/null || echo "No processes found on port 5001"

# Clear __pycache__ directory
echo "Clearing __pycache__ directories..."
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || echo "No __pycache__ directories found"

# Clear .pyc files
echo "Clearing .pyc files..."
find . -name "*.pyc" -delete 2>/dev/null || echo "No .pyc files found"

# Wait a moment for cleanup
sleep 1

# Restart server.py
echo "Starting server.py..."
cd backend
python3 server.py