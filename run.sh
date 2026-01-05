#!/bin/bash

echo "Installing dependencies..."
pip install -r requirements.txt

echo ""
echo "Starting LLM Cleaning Service..."
echo "Service running on: http://localhost:5000"
echo "Health check: http://localhost:5000/health"
echo ""

python app_service.py
