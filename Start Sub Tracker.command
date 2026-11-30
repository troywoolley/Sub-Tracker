#!/bin/bash
# Double-click to start the Sub Tracker. First run sets up Python packages.
# LM Studio must be open with the model loaded and its server on port 1234.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up (this takes a minute)..."
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt || { echo "Setup failed."; read -r; exit 1; }
fi
if ! curl -s -m 3 http://localhost:1234/v1/models > /dev/null; then
  echo "LM Studio's server isn't answering on port 1234."
  if [ -x "$HOME/.lmstudio/bin/lms" ]; then
    echo "Starting it..."; "$HOME/.lmstudio/bin/lms" server start
  else
    echo "Open LM Studio, load the model, and start the server, then run this again."; read -r; exit 1
  fi
fi
echo "Sub Tracker is running at http://127.0.0.1:5050  (close this window to stop it)"
exec .venv/bin/python -m app
