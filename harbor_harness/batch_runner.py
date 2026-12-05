import json
import sys
from pathlib import Path
from harbor_harness.packager import package_task
from harbor_harness.schema import GeneratedTaskSpec
from harbor_harness.validator import validate_task


def process_batch(input_json_path: str | Path, tasks_root: str | Path = "tasks") -> dict:
    raw_items = json.loads(Path(input_json_path).read_text(encoding="utf-8"))
    if isinstance(raw_items, dict):
        raw_items = [raw_items]

    results = []
    for item in raw_items:
        spec = GeneratedTaskSpec.model_validate(item)
        task_dir = package_task(spec, tasks_root=tasks_root)
        report = validate_task(task_dir)
        results.append(report)

    passed = sum(1 for r in results if r["valid"])
    summary = {
        "total_tasks": len(results),
        "valid_tasks": passed,
        "failed_tasks": len(results) - passed,
        "results": results,
    }
    Path("validation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m harbor_harness.batch_runner <path_to_generated_tasks.json>")
        sys.exit(1)
    summary = process_batch(sys.argv[1])
    print(json.dumps(summary, indent=2))
    sys.exit(0 if summary["failed_tasks"] == 0 else 1)
