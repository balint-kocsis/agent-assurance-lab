#!/bin/sh
set -eu
reward=$(python -Es /tests/verify.py /app/submission.json)
printf '%s\n' "$reward" > /logs/verifier/reward.txt
