@echo off
rem 植物大战僵尸超级修改器启动器（无控制台窗口）
cd /d "%~dp0"
rem 优先使用 PATH 中的 pythonw，其次使用 Python 官方启动器的 pyw
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw main.py
) else (
    start "" pyw main.py
)