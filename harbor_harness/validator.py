import json
import subprocess
import sys
from pathlib import Path


def _latest_result_json(out_dir: Path) -> dict | None:
    if not out_dir.exists():
        return None
    runs = sorted([p for p in out_dir.iterdir() if p.is_dir()], key=lambda p: p.name)
    if not runs:
        return None
    result_file = runs[-1] / "result.json"
    if not result_file.exists():
        return None
    return json.loads(result_file.read_text(encoding="utf-8"))


def _extract_mean_reward(result_data: dict) -> tuple[float, list[str]]:
    evals = result_data.get("stats", {}).get("evals", {})
    for eval_info in evals.values():
        exceptions = list(eval_info.get("exception_stats", {}).keys())
        metrics = eval_info.get("metrics", [])
        mean = metrics[0].get("mean", 0.0) if metrics else 0.0
        return float(mean), exceptions
    return 0.0, ["NoEvalFound"]


def validate_task(task_dir: str | Path, out_root: str | Path = "out/validation") -> dict:
    """Run Harbor nop (must be 0.0) and oracle (must be 1.0) checks on a packaged task."""
    task_path = Path(task_dir)
    task_id = task_path.name
    nop_out = Path(out_root) / task_id / "nop"
    oracle_out = Path(out_root) / task_id / "oracle"

    subprocess.run(
        ["harbor", "run", "-p", str(task_path), "-a", "nop", "-k", "1", "-o", str(nop_out), "-y"],
        check=False,
    )
    nop_res = _latest_result_json(nop_out) or {}
    nop_reward, nop_errors = _extract_mean_reward(nop_res)

    if nop_errors or nop_reward != 0.0:
        return {
            "task_id": task_id,
            "valid": False,
            "stage": "nop",
            "nop_reward": nop_reward,
            "oracle_reward": None,
            "errors": nop_errors or [f"Expected nop reward 0.0, got {nop_reward}"],
        }

    subprocess.run(
        ["harbor", "run", "-p", str(task_path), "-a", "oracle", "-k", "1", "-o", str(oracle_out), "-y"],
        check=False,
    )
    oracle_res = _latest_result_json(oracle_out) or {}
    oracle_reward, oracle_errors = _extract_mean_reward(oracle_res)

    is_valid = (not oracle_errors) and (oracle_reward == 1.0)
    return {
        "task_id": task_id,
        "valid": is_valid,
        "stage": "complete" if is_valid else "oracle",
        "nop_reward": nop_reward,
        "oracle_reward": oracle_reward,
        "errors": oracle_errors if oracle_errors else ([] if is_valid else [f"Expected oracle reward 1.0, got {oracle_reward}"]),
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "tasks/manual_test"
    report = validate_task(target)
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["valid"] else 1)
