@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Prvo pokretanje: instaliram potrebne delove, sacekaj par minuta...
  py -m venv .venv
  if errorlevel 1 (
    echo Python nije instaliran. Preuzmi ga sa https://www.python.org i pokreni ponovo.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Instalacija nije uspela. Proveri internet konekciju i pokreni ponovo.
    pause
    exit /b 1
  )
)
start "" ".venv\Scripts\pythonw.exe" main.py
