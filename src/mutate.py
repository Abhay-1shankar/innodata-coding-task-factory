from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from harbor_harness.validator import _extract_mean_reward, _latest_result_json


def _mutate_solve_sh(solve_sh: str) -> tuple[str, str, str]:
    """Deliberately break one executable logic line in solve.sh's git diff patch.

    Returns (mutated_solve_sh, original_line, mutated_line).
    """
    lines = solve_sh.splitlines(keepends=True)
    in_docstring = False

    def _is_candidate_added_line(line: str) -> bool:
        nonlocal in_docstring
        if not line.startswith("+") or line.startswith("+++"):
            return False
        body = line[1:]
        stripped = body.strip()
        if not stripped or stripped.startswith("#"):
            return False
        if '"""' in stripped or "'''" in stripped:
            quotes = stripped.count('"""') + stripped.count("'''")
            if quotes % 2 == 1:
                in_docstring = not in_docstring
            return False
        if in_docstring:
            return False
        if stripped.startswith(("import ", "from ", "def ", "class ", "@")):
            return False
        return True

    # Pass 1: flip an `if <cond>:` or `if not <cond>:` statement
    in_docstring = False
    for idx, line in enumerate(lines):
        if not _is_candidate_added_line(line):
            continue
        body = line[1:]
        eol = "\n" if line.endswith("\n") else ""
        m = re.match(r"^(\s*)if\s+(.+):(\s*(?:#.*)?)$", body.rstrip("\r\n"))
        if m:
            indent, cond, comment = m.groups()
            if cond.startswith("not "):
                new_cond = cond[4:].strip()
            else:
                new_cond = f"not ({cond})"
            new_line = f"+{indent}if {new_cond}:{comment}{eol}"
            mutated = list(lines)
            mutated[idx] = new_line
            return "".join(mutated), line.rstrip("\r\n"), new_line.rstrip("\r\n")

    # Pass 2: fallback to replacing a `return <expr>` line with `return None`
    in_docstring = False
    for idx, line in enumerate(lines):
        if not _is_candidate_added_line(line):
            continue
        body = line[1:]
        eol = "\n" if line.endswith("\n") else ""
        m = re.match(r"^(\s*)return\s+(.+)$", body.rstrip("\r\n"))
        if m:
            indent, expr = m.groups()
            if expr.strip() != "None":
                new_line = f"+{indent}return None{eol}"
                mutated = list(lines)
                mutated[idx] = new_line
                return "".join(mutated), line.rstrip("\r\n"), new_line.rstrip("\r\n")

    raise RuntimeError("Could not find a suitable '+' logic line to mutate in solve.sh.")


def run_mutation_suite(
    tasks_root: str | Path = "tasks",
    out_root: str | Path = "out/mutation",
    report_path: str | Path = "mutation_report.json",
) -> dict:
    """Copy each task to a temp dir, mutate solve.sh, and run Harbor oracle check."""
    scripts_dir = str(Path(sys.executable).resolve().parent)
    if scripts_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = scripts_dir + os.pathsep + os.environ.get("PATH", "")

    tasks_dir = Path(tasks_root)
    mutation_out_root = Path(out_root)
    task_ids = [f"task_{i:02d}" for i in range(1, 6)]

    results: list[dict] = []
    for task_id in task_ids:
        src_task = tasks_dir / task_id
        if not src_task.is_dir():
            raise FileNotFoundError(f"Task directory not found: {src_task}")

        tmp_parent = Path(tempfile.mkdtemp(prefix=f"mutate_{task_id}_"))
        tmp_task = tmp_parent / task_id
        try:
            shutil.copytree(src_task, tmp_task)
            solve_path = tmp_task / "solution" / "solve.sh"
            orig_solve = solve_path.read_text(encoding="utf-8")
            mutated_solve, orig_line, mutated_line = _mutate_solve_sh(orig_solve)
            solve_path.write_text(mutated_solve, encoding="utf-8", newline="\n")

            oracle_out = mutation_out_root / task_id / "oracle"
            print(f"[Mutation] Running Harbor oracle check on mutated {task_id}...")
            print(f"           {orig_line}  -->  {mutated_line}")
            subprocess.run(
                [
                    "harbor",
                    "run",
                    "-p",
                    str(tmp_task),
                    "-a",
                    "oracle",
                    "-k",
                    "1",
                    "-o",
                    str(oracle_out),
                    "-y",
                ],
                check=False,
            )

            res_data = _latest_result_json(oracle_out) or {}
            mutation_reward, mutation_errors = _extract_mean_reward(res_data)
            runs = sorted([p for p in oracle_out.iterdir() if p.is_dir()], key=lambda p: p.name) if oracle_out.exists() else []
            latest_run_dir = str(runs[-1].as_posix()) if runs else None

            killed = (not mutation_errors) and (mutation_reward < 1.0)
            results.append(
                {
                    "task_id": task_id,
                    "killed": killed,
                    "mutation_reward": mutation_reward,
                    "errors": mutation_errors,
                    "original_line": orig_line,
                    "mutated_line": mutated_line,
                    "harbor_log_dir": latest_run_dir,
                }
            )
            print(
                f"           Result: killed={killed} mutation_reward={mutation_reward} errors={mutation_errors}"
            )
        finally:
            shutil.rmtree(tmp_parent, ignore_errors=True)

    killed_count = sum(1 for r in results if r["killed"])
    total = len(results)
    summary = {
        "total_tasks": total,
        "killed_mutants": killed_count,
        "survived_mutants": total - killed_count,
        "mutation_kill_rate": round(killed_count / total, 4) if total else 0.0,
        "results": results,
    }
    Path(report_path).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    report = run_mutation_suite()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["survived_mutants"] == 0 else 1)
