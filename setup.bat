@echo off
REM ClaimDesk one-time setup (Windows)
python -m venv backend\.venv || goto :error
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt || goto :error
call npm install || goto :error
echo.
echo Setup complete. Run: npm run dev
goto :eof

:error
echo Setup failed. Check the output above.
exit /b 1
