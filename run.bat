@echo off
echo ========================================
echo     图书馆管理系统 - 一键启动
echo ========================================
echo.

REM 检查 Flask 检查 Python 是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

REM 检查依赖
python -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo [信息] Flask 未安装，正在安装依赖...
    python -m pip install flask
)

REM 初始化数据库（如果不存在）
if not exist "library.db" (
    echo [信息] 正在初始化数据库...
    python init_db.py
)

echo.
echo [完成] 正在启动服务，浏览器将在 127.0.0.1:5000
echo [提示] 按 Ctrl+C 可停止服务
echo.
python app.py
pause
