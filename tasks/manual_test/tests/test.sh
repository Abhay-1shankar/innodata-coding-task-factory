#!/bin/bash
mkdir -p /logs/verifier

cp /tests/test_echo_upper.py /app/tests/test_echo_upper.py

python3 - << 'EOF'
import json
import subprocess

with open("/tests/fail_to_pass.json") as f:
    f2p = json.load(f)

with open("/tests/pass_to_pass.json") as f:
    p2p = json.load(f)

def check_test(node_id: str) -> bool:
    res = subprocess.run(["pytest", "-q", node_id], cwd="/app", capture_output=True)
    return res.returncode == 0

p2p_ok = all(check_test(t) for t in p2p)
if not p2p_ok or not f2p:
    reward = 0.0
else:
    passed_f2p = sum(1 for t in f2p if check_test(t))
    reward = passed_f2p / len(f2p)

with open("/logs/verifier/reward.txt", "w") as out:
    out.write(f"{reward:.4f}\n")
EOF
