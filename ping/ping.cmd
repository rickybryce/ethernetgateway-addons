@echo off
setlocal EnableDelayedExpansion
rem Ping for Windows.  The host is checked before use: only letters,
rem digits, dots, colons and dashes, so nothing typed can reach cmd's
rem parser.  (SET prints the value without parsing it.)
rem The host is then expanded with !...! in quotes, which cmd never
rem parses either.  The .exe is named because the gateway runs this in
rem its own folder, where a bare name would find this file first.
echo PING
echo.
:ask
set "EGHOST_="
set /p "EGHOST_=Ping which host? (Enter quits) "
if not defined EGHOST_ goto :eof
set EGHOST_ | findstr /r /x /c:"EGHOST_=[a-zA-Z0-9][a-zA-Z0-9.:-]*" >nul
if errorlevel 1 (
    echo Letters, digits, dots, colons and
    echo dashes only.
    goto ask
)
ping.exe -n 4 "!EGHOST_!"
echo.
goto ask
