#!/bin/sh
# Runs mad.py with Python 3, or says so on the caller's screen when Python 3
# is missing (an error from the #! line would reach only the gateway's log).
if ! command -v python3 >/dev/null 2>&1; then
    echo "M.A.D. needs Python 3,"
    echo "which is not installed on this gateway."
    exit 1
fi
exec python3 "$(dirname "$0")/mad.py"
