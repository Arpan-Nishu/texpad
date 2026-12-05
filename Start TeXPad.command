#!/bin/bash
# TeXPad launcher for macOS — double-click this file.
#
# TeXPad now lives in ~/Applications/TeXPad (the canonical copy), so that it can
# also be started automatically at login. This file is kept where you are used to
# finding it and simply hands over to that copy.
#
# If TeXPad is ALREADY running (for example because it started at login), this
# script just opens the browser instead of starting a second copy that would
# fail with "address already in use".

APP="$HOME/Applications/TeXPad"

# ---- find Python
if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo
  echo "  Python 3 was not found on this computer."
  echo "  Install it once with:   brew install python3"
  echo "  (or download it from https://www.python.org/downloads/)"
  echo "  then double-click this file again."
  echo
  exit 1
fi

if [ ! -f "$APP/server.py" ]; then
  echo
  echo "  TeXPad was not found at:  $APP"
  echo "  Expected $APP/server.py to exist."
  echo
  exit 1
fi

# ---- what port does it use?
PORT=$("$PY" - "$APP/config.json" <<'PYEOF'
import json, sys
try:
    print(int(json.load(open(sys.argv[1])).get("port", 8765)))
except Exception:
    print(8765)
PYEOF
)

URL="http://127.0.0.1:${PORT}/"

# ---- already running? then just open the browser
if curl -s -o /dev/null --max-time 2 "$URL"; then
  echo "  TeXPad is already running — opening $URL"
  open "$URL"
  exit 0
fi

# ---- warn if no LaTeX engine is on PATH
if ! command -v pdflatex >/dev/null 2>&1 && ! command -v latexmk >/dev/null 2>&1; then
  echo "  Warning: no LaTeX engine (pdflatex/latexmk) was found on your PATH."
  echo "  Compiling will not work until MacTeX / TeX Live is installed."
  echo
fi

echo "  Starting TeXPad... your browser will open automatically."
echo "  Keep this window open while you work. Close it to stop TeXPad."
echo
cd "$APP" || exit 1
"$PY" server.py
status=$?
echo
echo "  TeXPad stopped (exit $status)."
exit $status
