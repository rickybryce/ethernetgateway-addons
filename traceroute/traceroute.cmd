@echo off
setlocal EnableDelayedExpansion
rem Traceroute for Windows (tracert).  The host is checked before use:
rem only letters, digits, dots, colons and dashes, so nothing typed can
rem reach cmd's parser.  (SET prints the value without parsing it.)
rem The host is then expanded with !...! in quotes, which cmd never
rem parses either.  The .exe is named because the gateway runs this in
rem its own folder, where a bare name would find this file first.
echo TRACEROUTE
echo.
:ask
set "EGHOST_="
set /p "EGHOST_=Trace to which host? (Enter quits) "
if not defined EGHOST_ goto :eof
set EGHOST_ | findstr /r /x /c:"EGHOST_=[a-zA-Z0-9][a-zA-Z0-9.:-]*" >nul
if errorlevel 1 (
    echo Letters, digits, dots, colons and
    echo dashes only.
    goto ask
)
echo Up to 20 hops; * is a router that
echo did not answer.
rem -d: addresses only (no name lookups); -w: two seconds per hop.
tracert.exe -d -h 20 -w 2000 "!EGHOST_!"
echo.
goto ask
