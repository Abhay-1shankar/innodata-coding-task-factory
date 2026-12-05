import json
import shutil
from pathlib import Path
from harbor.models.task.config import TaskConfig
from harbor_harness.schema import GeneratedTaskSpec


def package_task(spec: GeneratedTaskSpec, tasks_root: str | Path = "tasks") -> Path:
    """Materialize a validated GeneratedTaskSpec into a Harbor-compliant task directory."""
    task_dir = Path(tasks_root) / spec.task_id
    if task_dir.exists():
        shutil.rmtree(task_dir)

    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "solution").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(parents=True, exist_ok=True)

    org = spec.repo.split("/")[0] if "/" in spec.repo else "local"
    package_name = f"{org}/{spec.task_id}"

    task_toml = f"""schema_version = "1.4"

[task]
name = "{package_name}"

[metadata]
repo = "{spec.repo}"
base_commit = "{spec.base_commit}"
license = "{spec.license}"

[verifier]
timeout_sec = 300.0

[agent]
timeout_sec = 600.0
"""
    # Validate TOML structure with Harbor's own TaskConfig before writing
    TaskConfig.model_validate_toml(task_toml)

    dockerfile = f"""FROM python:3.11-slim

RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN git clone https://github.com/{spec.repo}.git . && git checkout {spec.base_commit}
RUN pip install --no-cache-dir -e . pytest
"""

    test_sh = f"""#!/bin/bash
mkdir -p /logs/verifier

cp /tests/{spec.test_file_name} /app/tests/{spec.test_file_name}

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
    out.write(f"{{reward:.4f}}\\n")
EOF
"""

    files = {
        task_dir / "task.toml": task_toml,
        task_dir / "instruction.md": spec.instruction_md.strip() + "\n",
        task_dir / "environment" / "Dockerfile": dockerfile,
        task_dir / "solution" / "solve.sh": spec.solve_sh.replace("\r\n", "\n").strip() + "\n",
        task_dir / "tests" / spec.test_file_name: spec.test_file_content.replace("\r\n", "\n").strip() + "\n",
        task_dir / "tests" / "fail_to_pass.json": json.dumps(spec.fail_to_pass, indent=2) + "\n",
        task_dir / "tests" / "pass_to_pass.json": json.dumps(spec.pass_to_pass, indent=2) + "\n",
        task_dir / "tests" / "test.sh": test_sh,
    }

    for file_path, content in files.items():
        with open(file_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

    return task_dir
