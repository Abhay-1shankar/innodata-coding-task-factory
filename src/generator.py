from __future__ import annotations

import ast
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

from pydantic import BaseModel, Field

from harbor_harness.schema import GeneratedTaskSpec
from src.ideator import FeatureProposal
from src.indexer import RepoIndex
from src.llm import parse_structured


class FileEdit(BaseModel):
    file_path: str = Field(..., description="Relative path inside the repo, e.g. src/click/core.py")
    old_code: str = Field(
        ...,
        description="Exact verbatim multi-line snippet (5+ lines including enclosing signature/context) that matches the target location",
    )
    new_code: str = Field(..., description="Replacement code snippet")
    near_line: int | None = Field(
        default=None,
        description="Approximate 1-based line number from the SLICE header (e.g. 1045) to disambiguate if old_code appears more than once",
    )


class GeneratedCodePayload(BaseModel):
    instruction_md: str = Field(
        ...,
        min_length=40,
        description="Clear, self-contained task prompt shown to the coding agent in instruction.md",
    )
    edits: list[FileEdit] = Field(
        ...,
        min_length=1,
        description="Small search-and-replace blocks (old_code -> new_code) against the original files",
    )
    test_file_content: str = Field(
        ...,
        min_length=50,
        description="Standalone pytest module content for tests/test_feature.py",
    )


def _read_source_files(repo_root: Path, rel_paths: list[str]) -> dict[str, str]:
    ordered_paths: list[str] = []
    for p in rel_paths:
        if p not in ordered_paths:
            ordered_paths.append(p)

    contents: dict[str, str] = {}
    for rel in ordered_paths:
        full_path = repo_root / rel
        if not full_path.is_file():
            raise FileNotFoundError(f"Target source file does not exist: {full_path}")
        contents[rel] = full_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return contents


def _apply_edits(
    original_files: dict[str, str],
    edits: list[FileEdit],
) -> tuple[dict[str, str], list[str]]:
    updated = dict(original_files)
    errors: list[str] = []

    for idx, edit in enumerate(edits, start=1):
        rel = edit.file_path.replace("\\", "/").lstrip("./")
        if rel not in updated:
            errors.append(
                f"Edit #{idx}: '{rel}' is not in allowed target files {list(updated.keys())}."
            )
            continue
        old_code = edit.old_code.replace("\r\n", "\n")
        new_code = edit.new_code.replace("\r\n", "\n")
        if not old_code:
            errors.append(f"Edit #{idx} on {rel}: 'old_code' must be non-empty.")
            continue
        count = updated[rel].count(old_code)
        if count == 0:
            hint = ""
            file_lines = updated[rel].splitlines()
            if edit.near_line is not None and 1 <= edit.near_line <= len(file_lines):
                lo = max(0, edit.near_line - 6)
                hi = min(len(file_lines), edit.near_line + 18)
                snippet = "\n".join(file_lines[lo:hi])
                hint = f"\nActual verbatim lines around L{edit.near_line}:\n{snippet}"
            else:
                first_nonempty = next((ln.strip() for ln in old_code.splitlines() if ln.strip()), "")
                if first_nonempty:
                    for i, ln in enumerate(file_lines):
                        if first_nonempty in ln:
                            lo = max(0, i - 2)
                            hi = min(len(file_lines), i + 18)
                            snippet = "\n".join(file_lines[lo:hi])
                            hint = f"\nClosest verbatim lines around L{i + 1}:\n{snippet}"
                            break
            errors.append(
                f"Edit #{idx} on {rel}: 'old_code' snippet was not found verbatim in file. "
                f"Only edit code shown verbatim in the SLICE blocks.{hint}"
            )
            continue
        if count > 1:
            match_offsets: list[int] = []
            start = 0
            while True:
                pos = updated[rel].find(old_code, start)
                if pos == -1:
                    break
                match_offsets.append(pos)
                start = pos + 1
            match_lines = [updated[rel][:pos].count("\n") + 1 for pos in match_offsets]
            if edit.near_line is not None:
                best_idx = min(range(len(match_lines)), key=lambda i: abs(match_lines[i] - edit.near_line))
                if abs(match_lines[best_idx] - edit.near_line) <= 120:
                    pos = match_offsets[best_idx]
                    updated[rel] = updated[rel][:pos] + new_code + updated[rel][pos + len(old_code) :]
                    continue
            errors.append(
                f"Edit #{idx} on {rel}: 'old_code' snippet matched {count} times at lines {match_lines}; "
                "include at least 5 surrounding lines (e.g. the enclosing def line) or set near_line."
            )
            continue
        if old_code == new_code:
            errors.append(f"Edit #{idx} on {rel}: 'new_code' is identical to 'old_code'.")
            continue
        updated[rel] = updated[rel].replace(old_code, new_code, 1)

    changed_files = {k: v for k, v in updated.items() if v != original_files[k]}
    if not errors and not changed_files:
        errors.append("Edits produced no changes to any source file.")

    return changed_files, errors


def _check_text_and_syntax(source: str, label: str) -> list[str]:
    errors: list[str] = []
    for idx, ch in enumerate(source):
        if ord(ch) < 32 and ch not in ("\n", "\r", "\t"):
            errors.append(
                f"{label} contains non-printable control character {repr(ch)} at index {idx}; "
                "use valid ASCII or proper Unicode escapes."
            )
            break
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", SyntaxWarning)
            compile(source, label, "exec")
    except SyntaxError as exc:
        errors.append(
            f"{label} failed syntax/warning check (remember raw strings r'...' for regexes): {exc}"
        )
    return errors


def _extract_test_node_ids(test_file_content: str, test_file_name: str) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    normalized = test_file_content.replace("\r\n", "\n")
    errors.extend(_check_text_and_syntax(normalized, test_file_name))
    if errors:
        return [], errors
    try:
        tree = ast.parse(normalized, filename=test_file_name)
    except SyntaxError as exc:
        return [], [f"{test_file_name} has a Python SyntaxError: {exc}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("src."):
            errors.append(
                f"Invalid import 'from {node.module} import ...' in {test_file_name}; "
                "import from 'click' (e.g. 'import click' or 'from click import utils'), NEVER 'from src.click'."
            )
        elif isinstance(node, ast.Import) and any(alias.name.startswith("src.") for alias in node.names):
            errors.append(
                f"Invalid 'import src.*' in {test_file_name}; import from 'click' directly."
            )
    if errors:
        return [], errors

    node_ids: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            for dec in node.decorator_list:
                dec_src = ast.unparse(dec)
                if "parametrize" in dec_src:
                    errors.append(
                        f"Test function '{node.name}' uses parametrize; write individual top-level "
                        "def test_* functions instead so node IDs match fail_to_pass.json cleanly."
                    )
            node_ids.append(f"tests/{test_file_name}::{node.name}")
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            errors.append(
                f"Test class '{node.name}' is not supported; use top-level def test_* functions."
            )

    if not node_ids and not errors:
        errors.append(f"{test_file_name} must define at least one top-level def test_* function.")

    return node_ids, errors


def _build_solve_sh(git_diff_patch: str) -> str:
    patch = git_diff_patch.replace("\r\n", "\n")
    if not patch.endswith("\n"):
        patch += "\n"
    sentinel = "__CLICK_FACTORY_PATCH_EOF__"
    while sentinel in patch:
        sentinel += "_X"

    return (
        "#!/bin/bash\n"
        "set -e\n\n"
        f"git apply -v << '{sentinel}'\n"
        f"{patch}"
        f"{sentinel}\n"
    )


def _generate_git_diff_in_worktree(
    repo_root: Path,
    base_commit: str,
    changed_files: dict[str, str],
    test_file_name: str,
    test_file_content: str,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
) -> tuple[str, list[str]]:
    """Apply updated files in a temporary git worktree, run fast local pytest pre-flight, and clean up."""
    wt_parent = Path(tempfile.mkdtemp(prefix="click_wt_"))
    wt_dir = wt_parent / "repo"
    errors: list[str] = []
    patch = ""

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
                base_commit,
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        for rel, content in changed_files.items():
            target_path = wt_dir / rel
            target_path.parent.mkdir(parents=True, exist_ok=True)
            with open(target_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            errors.extend(_check_text_and_syntax(content, rel))
            try:
                py_compile.compile(str(target_path), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"Syntax error in {rel}: {exc}")

        if errors:
            return "", errors

        diff_proc = subprocess.run(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "-C",
                str(wt_dir),
                "diff",
                "--no-ext-diff",
                "--no-color",
            ],
            capture_output=True,
            check=True,
        )
        patch = diff_proc.stdout.decode("utf-8").replace("\r\n", "\n")
        if not patch.strip():
            return "", ["git diff inside temporary worktree was empty."]

        subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-C", str(wt_dir), "checkout", "--", "."],
            capture_output=True,
            text=True,
            check=True,
        )
        check_proc = subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-C", str(wt_dir), "apply", "--check", "-"],
            input=patch.encode("utf-8"),
            capture_output=True,
        )
        if check_proc.returncode != 0:
            err = check_proc.stderr.decode("utf-8", errors="replace").strip()
            return "", [f"git apply --check failed: {err}"]

        # Fast local pytest pre-flight in temporary worktree (nop must fail, oracle + p2p must pass)
        test_path = wt_dir / "tests" / test_file_name
        test_path.write_text(
            test_file_content.replace("\r\n", "\n").strip() + "\n",
            encoding="utf-8",
            newline="\n",
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(wt_dir / "src")

        preflight_errors: list[str] = []
        unexpected_base_passes: list[str] = []
        for node_id in fail_to_pass:
            base_res = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", node_id],
                cwd=wt_dir,
                env=env,
                capture_output=True,
                text=True,
            )
            if base_res.returncode == 0:
                unexpected_base_passes.append(node_id)
        if unexpected_base_passes:
            preflight_errors.append(
                "DELETE these test function(s) from test_feature.py (or pass the new keyword argument explicitly) "
                "because they PASSED on unmodified base Click 8.5.1 (nop must be 0.0): "
                + ", ".join(unexpected_base_passes)
            )

        subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-C", str(wt_dir), "apply", "-"],
            input=patch.encode("utf-8"),
            capture_output=True,
            check=True,
        )

        f2p_res = subprocess.run(
            [sys.executable, "-m", "pytest", "-vv", *fail_to_pass],
            cwd=wt_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        if f2p_res.returncode != 0:
            out_txt = (f2p_res.stdout + "\n" + f2p_res.stderr).strip()[-4000:]
            extra_hint = ""
            if "generator' object does not support the context manager protocol" in out_txt:
                extra_hint = (
                    "\nHINT: Your context manager function used 'yield' without @contextlib.contextmanager "
                    "(or forgot 'import contextlib'). Decorate it with @contextlib.contextmanager or implement __enter__/__exit__."
                )
            preflight_errors.append(
                "fail_to_pass tests failed after applying patch:\n" + out_txt + extra_hint
            )

        p2p_res = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", *pass_to_pass],
            cwd=wt_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        if p2p_res.returncode != 0:
            preflight_errors.append(
                "pass_to_pass regression tests failed after applying patch:\n"
                + (p2p_res.stdout + "\n" + p2p_res.stderr).strip()[-3000:]
            )

        return patch, preflight_errors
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


def _merge_line_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not ranges:
        return []
    sorted_ranges = sorted(ranges)
    merged: list[tuple[int, int]] = [sorted_ranges[0]]
    for start, end in sorted_ranges[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 3:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _select_subsystem_targets(proposal: FeatureProposal) -> tuple[set[str], set[str]]:
    """Return target class/method names to include in AST slices."""
    subsystem_lower = proposal.subsystem.lower()
    text_blob = " ".join(
        [proposal.title, proposal.summary, proposal.api_design, *proposal.acceptance_criteria]
    )
    tokens = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text_blob))

    wanted_classes: set[str] = set()
    wanted_methods: set[str] = set()

    if "command" in subsystem_lower or "group" in subsystem_lower:
        wanted_classes.update({"Command", "Group"})
        wanted_methods.update(
            {
                "Command.__init__",
                "Command.invoke",
                "Group.__init__",
                "Group.add_command",
                "Group.get_command",
                "Group.list_commands",
                "Group.resolve_command",
                "Group.invoke",
            }
        )
    elif "environment" in subsystem_lower or "default" in subsystem_lower:
        wanted_classes.update({"Parameter", "Option", "Argument"})
        wanted_methods.update(
            {
                "Parameter.__init__",
                "Parameter.get_default",
                "Parameter.resolve_envvar_value",
                "Parameter.value_from_envvar",
                "Parameter.consume_value",
                "Parameter.type_cast_value",
                "Option.__init__",
                "Option.resolve_envvar_value",
                "Option.value_from_envvar",
                "Option.get_default",
                "Argument.__init__",
            }
        )
    elif "type" in subsystem_lower:
        wanted_classes.add("ParamType")

    return tokens | wanted_classes, wanted_methods


def _extract_ast_slices(
    rel: str,
    content: str,
    proposal: FeatureProposal,
    extra_text: str = "",
) -> str:
    """Extract only relevant class/method AST slices for large source files."""
    lines = content.splitlines()
    if len(lines) <= 700:
        return f"<<< FILE: {rel} >>>\n{content}\n<<< END FILE: {rel} >>>"

    try:
        tree = ast.parse(content)
    except SyntaxError:
        return f"<<< FILE: {rel} >>>\n{content}\n<<< END FILE: {rel} >>>"

    tokens, wanted_methods = _select_subsystem_targets(proposal)
    if extra_text:
        tokens |= set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", extra_text))

    generic_names = {"__init__", "get", "set", "name", "help", "type", "main", "args", "params"}
    outline_lines: list[str] = []
    selected_ranges: list[tuple[int, int]] = [(1, min(40, len(lines)))]

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                outline_lines.append(f"  L{node.lineno}-{node.end_lineno}: def {node.name}")
            if node.name in tokens and node.name not in generic_names and node.end_lineno:
                selected_ranges.append((node.lineno, node.end_lineno))
        elif isinstance(node, ast.ClassDef):
            if not node.name.startswith("_"):
                outline_lines.append(f"  L{node.lineno}-{node.end_lineno}: class {node.name}")
            class_selected = node.name in tokens
            method_hits = 0
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qual = f"{node.name}.{item.name}"
                    if class_selected and (not item.name.startswith("_") or item.name == "__init__"):
                        outline_lines.append(f"    L{item.lineno}-{item.end_lineno}: def {item.name}")
                    if item.end_lineno and (
                        qual in wanted_methods
                        or (
                            class_selected
                            and item.name in tokens
                            and item.name not in generic_names
                            and (item.end_lineno - item.lineno) <= 150
                        )
                    ):
                        selected_ranges.append((item.lineno, item.end_lineno))
                        method_hits += 1
            # Always include class header + __init__ if class matched but few methods matched
            if class_selected and method_hits == 0 and node.end_lineno:
                selected_ranges.append((node.lineno, min(node.end_lineno, node.lineno + 80)))
            elif class_selected and node.body:
                # Include class definition header + class docstring/attributes before first method
                first_method_line = next(
                    (
                        item.lineno
                        for item in node.body
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    ),
                    node.lineno + 10,
                )
                selected_ranges.append((node.lineno, min(first_method_line - 1, node.lineno + 30)))

    # Always include tail of file (last 25 lines) for adding new classes/exports if needed
    selected_ranges.append((max(1, len(lines) - 25), len(lines)))

    merged = _merge_line_ranges(selected_ranges)
    slice_blocks: list[str] = [
        f"<<< OUTLINE ({rel}, {len(lines)} lines total) >>>\n"
        + "\n".join(outline_lines)
        + "\n<<< END OUTLINE >>>"
    ]
    for start, end in merged:
        snippet = "\n".join(lines[start - 1 : end])
        slice_blocks.append(f"<<< SLICE {rel} L{start}-{end} >>>\n{snippet}\n<<< END SLICE >>>")

    return "\n\n".join(slice_blocks)


def _format_source_context(
    source_files: dict[str, str],
    proposal: FeatureProposal,
    extra_text: str = "",
) -> str:
    sections = [
        _extract_ast_slices(rel, content, proposal, extra_text=extra_text)
        for rel, content in source_files.items()
    ]
    return "\n\n".join(sections)


def _produce_validated_spec(
    *,
    proposal: FeatureProposal,
    repo_index: RepoIndex,
    source_files: dict[str, str],
    system_prompt: str,
    base_user_prompt: str,
    model: str | None = None,
    test_file_name: str = "test_feature.py",
    max_attempts: int = 3,
) -> GeneratedTaskSpec:
    repo_root = Path(repo_index.repo_path)
    prompt = base_user_prompt
    last_errors: list[str] = []
    latest_spec: GeneratedTaskSpec | None = None

    for attempt_idx in range(max_attempts):
        patch = ""
        payload = parse_structured(
            system_prompt=system_prompt,
            user_prompt=prompt,
            response_model=GeneratedCodePayload,
            model=model,
            temperature=0.15,
        )
        changed_files, edit_errors = _apply_edits(source_files, payload.edits)
        node_ids, test_errors = _extract_test_node_ids(payload.test_file_content, test_file_name)
        all_errors = [*edit_errors, *test_errors]

        if not all_errors:
            patch, diff_errors = _generate_git_diff_in_worktree(
                repo_root=repo_root,
                base_commit=repo_index.base_commit,
                changed_files=changed_files,
                test_file_name=test_file_name,
                test_file_content=payload.test_file_content,
                fail_to_pass=node_ids,
                pass_to_pass=repo_index.pass_to_pass,
            )
            all_errors.extend(diff_errors)
            if patch:
                latest_spec = GeneratedTaskSpec(
                    task_id=proposal.task_id,
                    repo="pallets/click",
                    base_commit=repo_index.base_commit,
                    license="BSD-3-Clause",
                    instruction_md=payload.instruction_md.strip(),
                    solve_sh=_build_solve_sh(patch),
                    test_file_name=test_file_name,
                    test_file_content=payload.test_file_content.replace("\r\n", "\n").strip(),
                    fail_to_pass=node_ids,
                    pass_to_pass=repo_index.pass_to_pass,
                )
            if not all_errors and latest_spec is not None:
                return latest_spec

        last_errors = all_errors
        prev_tests = payload.test_file_content.replace("\r\n", "\n").strip()
        is_edit_failure = bool(edit_errors) or any(
            "NameError" in e or "ImportError" in e or "Syntax error" in e for e in all_errors
        )
        ref_edits = ""
        if not is_edit_failure:
            prev_edits_json = json.dumps([e.model_dump() for e in payload.edits], indent=2)
            diff_preview = f"\nApplied git diff:\n{patch[:3500]}\n" if patch else ""
            ref_edits = f"\nPrevious edits for reference:\n{prev_edits_json}\n{diff_preview}"
        prompt = (
            base_user_prompt
            + f"\n\nPre-flight attempt {attempt_idx + 1}/{max_attempts} failed:\n- "
            + "\n- ".join(all_errors)
            + "\n\nFix all errors above. Keep old_code/new_code small and verbatim from the slices, "
            + "and do NOT include any test in test_feature.py that passes on unmodified Click 8.5.1.\n"
            + ref_edits
            + f"\nPrevious test_feature.py:\n{prev_tests}"
        )

    raise RuntimeError(
        f"Failed local pre-flight for {proposal.task_id} after {max_attempts} attempts: {last_errors}"
    )


def generate_task(
    proposal: FeatureProposal,
    repo_index: RepoIndex,
    model: str | None = None,
) -> GeneratedTaskSpec:
    """Generate instruction, small search-and-replace solve.sh patch, and test_feature.py."""
    repo_root = Path(repo_index.repo_path)
    source_files = _read_source_files(repo_root, proposal.target_files)
    source_context = _format_source_context(source_files, proposal)
    criteria_block = "\n".join(f"- {c}" for c in proposal.acceptance_criteria)

    system_prompt = (
        "You are an expert Python engineer building a Harbor coding task for pallets/click (8.5.1). "
        "Return: (1) instruction_md, (2) small verbatim search-and-replace edits (old_code -> new_code) "
        "against the provided slices (NEVER output entire large files), and (3) standalone pytest tests."
    )

    user_prompt = f"""Implement this feature proposal for pallets/click (commit {repo_index.base_commit}).

Task ID: {proposal.task_id}
Subsystem: {proposal.subsystem}
Primary File: {proposal.primary_file}
Title: {proposal.title}
Summary: {proposal.summary}
API Design:
{proposal.api_design}

Acceptance Criteria:
{criteria_block}

RULES:
1. `instruction_md`: Specify exact files, symbols, parameters, defaults, and behavior clearly; do NOT mention `test_feature.py`.
2. `edits`: Return ONLY small verbatim `old_code` -> `new_code` blocks matching the slices below (include 5+ surrounding lines such as the enclosing `def` signature and set `near_line` from the SLICE header so every edit is unambiguous). Keep 100% backward compatibility with existing Click tests. Ensure classes/functions are defined BEFORE any constants referencing them, include any needed stdlib imports (and decorate generator context managers with `@contextlib.contextmanager`). Remember in `src/click/core.py`, `Option` overrides BOTH `Parameter.resolve_envvar_value` and `Parameter.value_from_envvar` (without calling `super().value_from_envvar`), so any envvar logic must handle BOTH `Parameter` and `Option` (or run in `Parameter.consume_value`!); likewise `Group.invoke` calls `super().invoke(ctx)`.
3. `test_file_content` (`tests/test_feature.py`): Write 3-4 concise, synchronous top-level `def test_<name>(...):` functions (no `@pytest.mark.parametrize`, no `class Test*`). Always import Click as `import click` / `from click import utils` / `from click.core import ...` (NEVER `from src.click import ...`!). Always invoke commands/groups via `click.testing.CliRunner().invoke(cli, [...])` (or `cmd.make_context(...)`), NEVER `Context(grp)` directly. Inside command callbacks, call `click.echo(...)` to write to `result.output` (`return value` does NOT print to `result.output`!). Remember `CliRunner().invoke(...)` runs in standalone mode and turns `ClickException`/`UsageError`/`NoSuchCommand` into `SystemExit`, so assert `result.exit_code != 0` and check error text in `result.output` (or pass `standalone_mode=False`). For Click envvar/default tests, pass `envvar="..."` on the option/argument, use `monkeypatch.setenv(...)` or `runner.invoke(..., env={...})`, and pass `default_map={...}` (not `obj=...`). Note: Click's default `type` is `STRING`, which converts values to `str` inside `type_cast_value`; if returning non-`str` values, either apply transforms after `type_cast_value` or test with `type=click.UNPROCESSED` / `type=int` / string transforms. Use raw strings `r"..."` for regexes and `.splitlines()` (not `.strip().splitlines()`) when checking indentation. EVERY test MUST pass the new parameter/class and FAIL on unmodified Click 8.5.1 (never write `test_*_none` or `test_without_*` omitting the new feature).

Relevant Source Slices:
{source_context}
"""

    return _produce_validated_spec(
        proposal=proposal,
        repo_index=repo_index,
        source_files=source_files,
        system_prompt=system_prompt,
        base_user_prompt=user_prompt,
        model=model,
        max_attempts=3,
    )


def repair_task(
    spec: GeneratedTaskSpec,
    proposal: FeatureProposal,
    failure_logs: str,
    repo_index: RepoIndex,
    model: str | None = None,
) -> GeneratedTaskSpec:
    """Repair a failing task's instruction/edits/tests using Harbor validation failure logs."""
    repo_root = Path(repo_index.repo_path)
    source_files = _read_source_files(repo_root, proposal.target_files)
    source_context = _format_source_context(source_files, proposal, extra_text=failure_logs)

    system_prompt = (
        "You are an expert Python engineer repairing a failing Harbor benchmark task for pallets/click (8.5.1). "
        "Return fixed instruction_md, small old_code -> new_code edits against the ORIGINAL slices, and fixed test_feature.py."
    )

    user_prompt = f"""Repair `{spec.task_id}` ({proposal.title}).

Failure Logs:
{failure_logs[-5000:]}

Previous `instruction_md`:
{spec.instruction_md}

Previous `solve.sh`:
{spec.solve_sh}

Previous `tests/{spec.test_file_name}`:
{spec.test_file_content}

REPAIR RULES:
1. `old_code` MUST match verbatim against the ORIGINAL unmodified slices below (NOT the previous patch).
2. Check subclass overrides in `src/click/core.py` (e.g., `Option` overrides `Parameter.resolve_envvar_value` and `Parameter.value_from_envvar`; `Group.invoke` calls `super().invoke(ctx)`).
3. Every `def test_*` in `test_feature.py` MUST fail on unmodified Click 8.5.1 (`nop == 0.0`) and pass after the patch (`oracle == 1.0`).

Relevant Source Slices:
{source_context}
"""

    return _produce_validated_spec(
        proposal=proposal,
        repo_index=repo_index,
        source_files=source_files,
        system_prompt=system_prompt,
        base_user_prompt=user_prompt,
        model=model,
        test_file_name=spec.test_file_name,
        max_attempts=2,
    )
