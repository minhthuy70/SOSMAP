Write-Host "Starting SOSMAP AI RAG Backend (Port 8000) and Frontend Server (Port 5500)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$PSScriptRoot'; py -3.11 -m uvicorn app.main:app --app-dir ai_backend --host 0.0.0.0 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$PSScriptRoot'; py -3.11 -m http.server 5500"
Write-Host "Frontend: http://localhost:5500 | AI Swagger Docs: http://localhost:8000/docs" -ForegroundColor Green
