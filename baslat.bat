@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Sanal ortam olusturuluyor...
    where py >nul 2>nul
    if %errorlevel%==0 (
        py -m venv .venv
    ) else (
        python -m venv .venv
    )
    if %errorlevel% neq 0 (
        echo HATA: Python bulunamadi. Lutfen Python kurulumunu kontrol edin.
        pause
        exit /b 1
    )
    echo Gerekli kutuphaneler yukleniyor ^(yalnizca ilk seferde^)...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo HATA: Kutuphaneler yuklenirken bir sorun olustu.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -m streamlit run app.py
