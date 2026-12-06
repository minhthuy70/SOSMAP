@echo off
echo ======================================================
echo   SOSMAP - Khoi chay AI Multimodal RAG + Web Frontend
echo ======================================================
start "SOSMAP AI RAG Backend (Port 8000)" cmd /k "py -3.11 -m uvicorn app.main:app --app-dir ai_backend --host 0.0.0.0 --port 8000 --reload"
start "SOSMAP Frontend Static Server (Port 5500)" cmd /k "py -3.11 -m http.server 5500"
echo Da mo AI Backend (http://localhost:8000/docs) va Frontend (http://localhost:5500)
