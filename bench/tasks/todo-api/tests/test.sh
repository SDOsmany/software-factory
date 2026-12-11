#!/bin/bash
# Hidden acceptance tests. Harbor copies this folder to /tests only after the
# agent has finished, so neither arm can see it while working.
mkdir -p /logs/verifier
cd /app
python3 -m pytest /tests -q -rA -p no:cacheprovider --junitxml=/logs/verifier/junit.xml
python3 /tests/score.py /logs/verifier/junit.xml > /logs/verifier/reward.txt
cat /logs/verifier/reward.txt
