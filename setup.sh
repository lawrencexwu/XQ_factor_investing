#!/usr/bin/env bash
# One-shot local setup. Run from the repo root:  bash setup.sh
set -euo pipefail

PY="${PYTHON:-python3}"
echo ">> Creating virtual env (venv/) with $PY ..."
"$PY" -m venv venv

# shellcheck disable=SC1091
source venv/bin/activate
echo ">> Upgrading pip and installing requirements ..."
pip install --upgrade pip >/dev/null
pip install -r requirements.txt

echo ">> Copying .env.example -> .env (if missing) ..."
[ -f .env ] || cp .env.example .env

echo ">> Verifying the engine with the offline self-test ..."
python -m tests.test_evaluation

cat <<'EOF'

============================================================
 Setup complete.

 Next steps:
   1. (optional) put your FinMind token in  .env
   2. Activate the env:   source venv/bin/activate
   3a. Offline engine check:   python -m tests.test_evaluation
   3b. Full grid (needs net):  python run_grid_research.py --start 2017-01-01 --end 2024-12-31

 In VS Code: open the folder, pick the venv interpreter, press F5.
============================================================
EOF
