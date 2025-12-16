#!/bin/bash

# Start Flask backend
python server.py &

# Start React frontend (in dev mode)
cd frontend
npm install
npm start