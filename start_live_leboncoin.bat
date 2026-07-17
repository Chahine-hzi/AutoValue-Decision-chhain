@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"

echo ==============================================
echo AUTOVALUE - IMPORT LIVE LEBONCOIN VIA PILOTERR
echo ==============================================
echo.
echo Assure-toi d'avoir mis PILOTERR_API_KEY dans le fichier .env
echo Colle ci-dessous une URL complete de recherche automobile Leboncoin.
echo.
set /p SEARCH_URL=URL de recherche : 
set /p PAGES=Nombre de pages API a recuperer (1 conseille) : 
if "%PAGES%"=="" set PAGES=1
python fetch_live_leboncoin.py --search-url "%SEARCH_URL%" --pages %PAGES%
pause
