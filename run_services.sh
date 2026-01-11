#!/bin/bash

# Simple script to run backend and frontend services

cd "$(dirname "$0")"
source venv/bin/activate

# Start backend
echo "Starting backend on port 8000..."
cd backend
nohup uvicorn config.asgi:application --host 127.0.0.1 --port 8000 > ../logs/backend.log 2>&1 &
BACKEND_PID=$!
echo "Backend PID: $BACKEND_PID"

# Wait for backend to be ready
echo "Waiting for backend to be ready..."
for i in {1..30}; do
    if curl -s http://127.0.0.1:8000/api/auth/me/ > /dev/null 2>&1; then
        echo "✓ Backend is ready!"
        break
    fi
    echo -n "."
    /bin/sleep 1
done

# Start frontend
cd ../frontend
echo "Starting frontend on port 5173..."
nohup npm run dev > ../logs/frontend.log 2>&1 &
FRONTEND_PID=$!
echo "Frontend PID: $FRONTEND_PID"

echo ""
echo "✓ Services started!"
echo "  Backend:  http://127.0.0.1:8000"
echo "  Frontend: http://127.0.0.1:5173"
echo ""
echo "Logs:"
echo "  Backend:  logs/backend.log"
echo "  Frontend: logs/frontend.log"
