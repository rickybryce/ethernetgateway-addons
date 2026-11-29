@echo off
rem Port Scanner for Windows: runs portscan.py with Python 3 (py, else python).
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0portscan.py"
    exit /b
)
rem 9009: no python at all, or only the Microsoft Store stub.
python "%~dp0portscan.py"
if %errorlevel%==9009 (
    echo The Port Scanner needs Python 3,
    echo which is not installed on this gateway.
    exit /b 1
)
