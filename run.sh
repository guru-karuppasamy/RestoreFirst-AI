#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python download_dataset.py
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8003
