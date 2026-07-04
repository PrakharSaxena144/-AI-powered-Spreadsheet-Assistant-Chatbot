@echo off
REM One-time setup. Uses Python 3.10 specifically via the py launcher.
REM This project is built and tested against 3.10 (and also works on 3.12).
REM Avoid Python 3.14 - too new, some dependencies here (duckdb,
REM google-generativeai) don't reliably ship pre-built wheels for it yet.

echo Creating virtual environment with Python 3.10 ...
py -3.10 -m venv venv
if errorlevel 1 (
    echo Could not find Python 3.10 via the py launcher. Edit this file and
    echo replace "py -3.10" with the full path to your Python 3.10, e.g.
    echo D:\Users\LENOVO\AppData\Local\Programs\Python\Python310\python.exe
    pause
    exit /b 1
)

call venv\Scripts\activate.bat
echo Installing dependencies ...
python -m pip install --upgrade pip
pip install -r requirements.txt

if not exist ".env" (
    copy .env.example .env
    echo.
    echo Created .env from the template. Open .env and paste in a free
    echo Groq API key from https://console.groq.com/keys before running the app.
)

echo.
echo Setup complete. Next, run:  run.bat
pause
