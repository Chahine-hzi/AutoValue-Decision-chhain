@echo off
cd /d "%~dp0"
echo ==============================================
echo AUTOVALUE DECISION V3 - INSTALLATION
echo ==============================================

if not exist ".venv\Scripts\python.exe" (
    echo Creation de l'environnement virtuel...
    python -m venv .venv
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt

if not exist ".env" copy ".env.example" ".env" >nul

if exist "data\autovalue.db" (
    echo Migration et enrichissement de la base...
    python migrate_v3.py
) else (
    echo Aucune base complete presente. La base cloud sera utilisee si disponible.
)

echo.
echo Installation terminee.
echo Dashboard local : start_dashboard.bat
echo Partage reseau : start_dashboard_network.bat
echo Partage public : start_dashboard_public.bat
pause
