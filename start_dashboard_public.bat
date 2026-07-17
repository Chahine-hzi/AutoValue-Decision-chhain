@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"

where cloudflared >nul 2>nul
if errorlevel 1 (
  echo cloudflared n'est pas installe.
  echo Lance : winget install --id Cloudflare.cloudflared
  echo Puis relance ce fichier.
  pause
  exit /b 1
)

start "AutoValue Streamlit" cmd /k "cd /d ""%~dp0"" ^&^& if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat ^&^& python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501"
timeout /t 8 /nobreak >nul

echo.
echo Un lien public temporaire va apparaitre ci-dessous.
echo Garde cette fenetre et la fenetre Streamlit ouvertes.
echo.
cloudflared tunnel --url http://127.0.0.1:8501
endlocal
