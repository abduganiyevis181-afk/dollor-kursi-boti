@echo off
chcp 65001 >nul
echo ============================================
echo   UZCURRENCY - Telegram Currency Platform
echo ============================================

if not exist ".env" (
    echo [INFO] .env topilmadi, .env.example dan nusxa olinmoqda...
    copy .env.example .env >nul
    echo [ESLATMA] Iltimos .env fayliga BOT_TOKEN va ADMIN_IDS ni kiriting!
)

if exist ".venv\Scripts\python.exe" (
    echo [INFO] Virtual muhit orqali ishga tushirilmoqda...
    ".venv\Scripts\python.exe" main.py
) else (
    echo [INFO] Tizim Python orqali ishga tushirilmoqda...
    python main.py
)
pause
