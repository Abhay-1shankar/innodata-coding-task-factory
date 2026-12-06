from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from harbor_harness.packager import package_task
from harbor_harness.schema import GeneratedTaskSpec
from harbor_harness.validator import validate_task
from src.generator import generate_task, repair_task
from src.ideator import ideate_features
from src.indexer import index_repo


def _read_latest_harbor_logs(out_root: Path, task_id: str, stage: str) -> str:
    """Collect any available Harbor logs from the latest validation trial directory."""
    stage_dir = out_root / task_id / stage
    if not stage_dir.is_dir():
        return f"No Harbor output directory found at {stage_dir}"

    runs = sorted([p for p in stage_dir.iterdir() if p.is_dir()], key=lambda p: p.name)
    if not runs:
        return f"No run directories found under {stage_dir}"

    latest_run = runs[-1]
    chunks: list[str] = [f"Harbor run dir: {latest_run}"]

    for rel in ("job.log", "result.json"):
        p = latest_run / rel
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                chunks.append(f"--- {rel} ---\n{text[-4000:]}")

    trial_dirs = [p for p in latest_run.iterdir() if p.is_dir() and p.name.startswith(f"{task_id}__")]
    for trial_dir in trial_dirs[:1]:
        for rel in ("agent/oracle.txt", "verifier/test-stdout.txt", "trial.log"):
            p = trial_dir / rel
            if p.is_file():
                text = p.read_text(encoding="utf-8", errors="replace").strip()
                if text:
                    chunks.append(f"--- {rel} ---\n{text[-6000:]}")

    return "\n\n".join(chunks)


def _extract_patch_from_solve_sh(solve_sh: str) -> str | None:
    match = re.search(
        r"git apply[^\n]*<<\s*'([^']+)'\r?\n(.*?)\r?\n\1",
        solve_sh,
        flags=re.DOTALL,
    )
    if not match:
        return None
    return match.group(2) + "\n"


def _run_diagnostic_pytest(spec: GeneratedTaskSpec, repo_root: Path) -> str:
    """Run local pytest diagnostics in a temporary worktree for base (nop) and patched (oracle)."""
    patch = _extract_patch_from_solve_sh(spec.solve_sh)
    wt_parent = Path(tempfile.mkdtemp(prefix="click_diag_"))
    wt_dir = wt_parent / "repo"
    logs: list[str] = []

    try:
        subprocess.run(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "-C",
                str(repo_root),
                "worktree",
                "add",
                "--detach",
                str(wt_dir),
                spec.base_commit,
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        test_target = wt_dir / "tests" / spec.test_file_name
        test_target.write_text(spec.test_file_content + "\n", encoding="utf-8", newline="\n")

        env = os.environ.copy()
        env["PYTHONPATH"] = str(wt_dir / "src")

        base_res = subprocess.run(
            [sys.executable, "-m", "pytest", "-vv", "--tb=short", f"tests/{spec.test_file_name}"],
            cwd=wt_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        logs.append(
            f"--- Local Base (nop) pytest on tests/{spec.test_file_name} (rc={base_res.returncode}) ---\n"
            f"{base_res.stdout}\n{base_res.stderr}".strip()
        )

        if patch is None:
            logs.append("Could not extract git diff patch from solve.sh.")
            return "\n\n".join(logs)

        apply_res = subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-C", str(wt_dir), "apply", "-v", "-"],
            input=patch.replace("\r\n", "\n").encode("utf-8"),
            capture_output=True,
        )
        if apply_res.returncode != 0:
            out_s = apply_res.stdout.decode("utf-8", errors="replace")
            err_s = apply_res.stderr.decode("utf-8", errors="replace")
            logs.append(
                f"--- git apply failed (rc={apply_res.returncode}) ---\n"
                f"{out_s}\n{err_s}".strip()
            )
            return "\n\n".join(logs)

        oracle_f2p = subprocess.run(
            [sys.executable, "-m", "pytest", "-vv", "--tb=short", *spec.fail_to_pass],
            cwd=wt_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        logs.append(
            f"--- Local Patched (oracle) fail_to_pass pytest (rc={oracle_f2p.returncode}) ---\n"
            f"{oracle_f2p.stdout}\n{oracle_f2p.stderr}".strip()
        )

        oracle_p2p = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", *spec.pass_to_pass],
            cwd=wt_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        if oracle_p2p.returncode != 0:
            logs.append(
                f"--- Local Patched pass_to_pass regression pytest (rc={oracle_p2p.returncode}) ---\n"
                f"{oracle_p2p.stdout}\n{oracle_p2p.stderr}".strip()
            )
    except Exception as exc:
        logs.append(f"Diagnostic pytest error: {exc}")
    finally:
        subprocess.run(
            ["git", "-C", str(repo_root), "worktree", "remove", "--force", str(wt_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        shutil.rmtree(wt_parent, ignore_errors=True)
        subprocess.run(
            ["git", "-C", str(repo_root), "worktree", "prune"],
            capture_output=True,
            text=True,
            check=False,
        )

    return "\n\n".join(logs)


def collect_failure_logs(
    spec: GeneratedTaskSpec,
    report: dict,
    repo_root: Path,
    out_validation: Path,
) -> str:
    stage = report.get("stage", "oracle")
    if stage not in ("nop", "oracle"):
        stage = "oracle"
    harbor_logs = _read_latest_harbor_logs(out_validation, spec.task_id, stage)
    diag_logs = _run_diagnostic_pytest(spec, repo_root)
    return (
        f"Validation Report:\n{json.dumps(report, indent=2)}\n\n"
        f"{harbor_logs}\n\n"
        f"{diag_logs}"
    )


def _load_existing_specs(path: Path) -> dict[str, GeneratedTaskSpec]:
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = [raw]
    return {item["task_id"]: GeneratedTaskSpec.model_validate(item) for item in raw}


def _load_existing_reports(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {item["task_id"]: item for item in raw.get("results", []) if "task_id" in item}


def run_factory(
    *,
    repo_path: str | Path,
    num_tasks: int,
    output_dir: str | Path,
    model: str | None = None,
    max_retries: int = 2,
    only_tasks: set[str] | None = None,
    out_validation: str | Path = "out/validation",
    tasks_json_path: str | Path = "generated_tasks.json",
    report_json_path: str | Path = "validation_report.json",
) -> dict:
    load_dotenv(override=False)
    scripts_dir = str(Path(sys.executable).resolve().parent)
    if scripts_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = scripts_dir + os.pathsep + os.environ.get("PATH", "")
    repo_root = Path(repo_path).resolve()
    out_val_path = Path(out_validation)
    tasks_json = Path(tasks_json_path)
    report_json = Path(report_json_path)

    existing_specs = _load_existing_specs(tasks_json) if only_tasks else {}
    existing_reports = _load_existing_reports(report_json) if only_tasks else {}

    print(f"[1/4] Indexing repository at {repo_root}...")
    repo_index = index_repo(repo_root)
    print(
        f"      Pinned commit: {repo_index.base_commit} | "
        f"Modules: {len(repo_index.modules)} | "
        f"pass_to_pass tests: {len(repo_index.pass_to_pass)}"
    )

    scope_label = f"selected tasks {sorted(only_tasks)}" if only_tasks else f"{num_tasks} distinct new feature tasks"
    print(f"[2/4] Ideating {scope_label} across Click subsystems...")
    proposals = ideate_features(repo_index, num_tasks=num_tasks, model=model, only_tasks=only_tasks)
    for p in proposals:
        print(f"      - {p.task_id} [{p.subsystem}] ({p.primary_file}): {p.title}")

    new_specs: dict[str, GeneratedTaskSpec] = {}
    new_reports: dict[str, dict] = {}

    print(f"[3/4] Generating, packaging, and Harbor-validating {len(proposals)} tasks...")
    for proposal in proposals:
        print(f"\n=== {proposal.task_id}: {proposal.title} ===")
        spec = generate_task(proposal, repo_index, model=model)
        retries_used = 0
        report: dict = {}

        for attempt in range(max_retries + 1):
            task_dir = package_task(spec, tasks_root=output_dir)
            print(
                f"  -> Attempt {attempt + 1}/{max_retries + 1}: "
                f"packaged at {task_dir}, running Harbor validator..."
            )
            report = validate_task(task_dir, out_root=out_val_path)
            print(
                f"     Result: valid={report['valid']} stage={report['stage']} "
                f"nop={report['nop_reward']} oracle={report['oracle_reward']}"
            )
            if report["valid"]:
                break

            if attempt < max_retries:
                retries_used += 1
                print(
                    f"  -> Validation failed ({report.get('errors')}); "
                    f"collecting logs and invoking self-repair ({retries_used}/{max_retries})..."
                )
                failure_logs = collect_failure_logs(spec, report, repo_root, out_val_path)
                spec = repair_task(spec, proposal, failure_logs, repo_index, model=model)

        report_with_meta = {
            **report,
            "title": proposal.title,
            "subsystem": proposal.subsystem,
            "primary_file": proposal.primary_file,
            "retries_used": retries_used,
        }
        new_specs[spec.task_id] = spec
        new_reports[spec.task_id] = report_with_meta

        # Persist progress incrementally so passing tasks are never lost
        ordered_ids = [f"task_{i:02d}" for i in range(1, num_tasks + 1)]
        merged_specs_map = {**existing_specs, **new_specs}
        merged_reports_map = {**existing_reports, **new_reports}
        cur_specs = [merged_specs_map[tid] for tid in ordered_ids if tid in merged_specs_map]
        cur_reports = [merged_reports_map[tid] for tid in ordered_ids if tid in merged_reports_map]
        tasks_json.write_text(
            json.dumps([s.model_dump() for s in cur_specs], indent=2) + "\n",
            encoding="utf-8",
        )
        cur_valid = sum(1 for r in cur_reports if r["valid"])
        cur_summary = {
            "repo": "pallets/click",
            "base_commit": repo_index.base_commit,
            "total_tasks": len(cur_reports),
            "valid_tasks": cur_valid,
            "failed_tasks": len(cur_reports) - cur_valid,
            "results": cur_reports,
        }
        report_json.write_text(json.dumps(cur_summary, indent=2) + "\n", encoding="utf-8")

    merged_specs_map = {**existing_specs, **new_specs}
    merged_reports_map = {**existing_reports, **new_reports}
    ordered_ids = [f"task_{i:02d}" for i in range(1, num_tasks + 1)]
    specs = [merged_specs_map[tid] for tid in ordered_ids if tid in merged_specs_map]
    validation_results = [merged_reports_map[tid] for tid in ordered_ids if tid in merged_reports_map]

    print(f"\n[4/4] Writing {tasks_json_path} and {report_json_path}...")
    tasks_json.write_text(
        json.dumps([s.model_dump() for s in specs], indent=2) + "\n",
        encoding="utf-8",
    )

    valid_count = sum(1 for r in validation_results if r["valid"])
    summary = {
        "repo": "pallets/click",
        "base_commit": repo_index.base_commit,
        "total_tasks": len(validation_results),
        "valid_tasks": valid_count,
        "failed_tasks": len(validation_results) - valid_count,
        "results": validation_results,
    }
    report_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Automated LLM Coding Task Factory for Harbor")
    parser.add_argument("--repo", default="repos/click", help="Path to target git repository")
    parser.add_argument("--num-tasks", type=int, default=5, help="Number of tasks to generate (1-5)")
    parser.add_argument("--output", default="tasks", help="Output tasks root directory")
    parser.add_argument("--model", default=None, help="Optional OpenAI model override")
    parser.add_argument("--max-retries", type=int, default=2, help="Self-repair retries per task")
    parser.add_argument(
        "--only-tasks",
        default=None,
        help="Comma-separated task IDs to regenerate/validate (e.g. task_03,task_04)",
    )
    parser.add_argument(
        "--out-validation",
        default="out/validation",
        help="Harbor validation output directory",
    )
    parser.add_argument(
        "--tasks-json",
        default="generated_tasks.json",
        help="Output JSON path for generated GeneratedTaskSpec list",
    )
    parser.add_argument(
        "--report-json",
        default="validation_report.json",
        help="Output JSON path for Harbor validation report",
    )
    args = parser.parse_args()

    only_tasks = (
        {t.strip() for t in args.only_tasks.split(",") if t.strip()}
        if args.only_tasks
        else None
    )

    summary = run_factory(
        repo_path=args.repo,
        num_tasks=args.num_tasks,
        output_dir=args.output,
        model=args.model,
        max_retries=args.max_retries,
        only_tasks=only_tasks,
        out_validation=args.out_validation,
        tasks_json_path=args.tasks_json,
        report_json_path=args.report_json,
    )
    print(json.dumps(summary, indent=2))
    return 0 if summary["failed_tasks"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
