@echo off
REM Alternative to setup.bat - use this ONLY if "py -3.10" in setup.bat
REM did not work on your machine. This points directly at the Python 3.10
REM path you have installed.

set PY310="D:\Users\LENOVO\AppData\Local\Programs\Python\Python310\python.exe"

echo Creating virtual environment with %PY310% ...
%PY310% -m venv venv
if errorlevel 1 (
    echo Failed. Double-check the PY310 path at the top of this file matches
    echo where python.exe actually lives on your machine, then try again.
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
