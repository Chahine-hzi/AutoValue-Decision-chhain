@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
echo.
echo Le dashboard sera accessible sur ce PC et le reseau local.
echo Utilise l'adresse Network URL affichee par Streamlit sur l'autre ordinateur.
echo Les deux ordinateurs doivent etre sur le meme reseau.
echo.
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
pause
