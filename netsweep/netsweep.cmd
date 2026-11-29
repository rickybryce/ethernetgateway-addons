@echo off
rem Network Sweep for Windows: runs netsweep.py with Python 3 (py, else python).
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0netsweep.py"
    exit /b
)
rem 9009: no python at all, or only the Microsoft Store stub.
python "%~dp0netsweep.py"
if %errorlevel%==9009 (
    echo The Network Sweep needs Python 3,
    echo which is not installed on this gateway.
    exit /b 1
)
