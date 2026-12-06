# Technical Explanation: Automated LLM Coding Task Factory

## 1. Target Repository Selection (`pallets/click` 8.5.1)

We targeted `pallets/click` pinned at release `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) for four practical engineering reasons:
1. **Clean Modular Architecture:** Click's core logic is cleanly partitioned across focused Python modules (`types.py`, `formatting.py`, `core.py`, `utils.py`, `exceptions.py`) with well-defined public abstractions (`ParamType`, `HelpFormatter`, `Command`, `Group`, `ClickException`).
2. **Deterministic, Fast Execution:** Pure-Python implementation with zero external service dependencies allows `pytest` verification in under a second locally and ~20 seconds inside `python:3.11-slim` Docker containers.
3. **Rich Regression Coverage:** Click 8.5.1 ships an extensive existing test suite (`repos/click/tests/`), enabling reliable selection of 20 fast, cross-platform `pass_to_pass` regression checks (`src/indexer.py`).
4. **Editable Packaging in Harbor:** Harbor's Dockerfile runs `pip install --no-cache-dir -e . pytest`, so patches applied by `solution/solve.sh` via `git apply` take effect immediately without rebuilding wheels.

## 2. Five-Subsystem Variation Strategy

To avoid redundant or overlapping benchmark tasks, `src/ideator.py` enforces five distinct subsystem slots (`SUBSYSTEM_SLOTS`):
- **`task_01` — Parameter types / validation (`src/click/types.py`):** `RegexParamType` for pattern-constrained string validation with regex flags and customizable error messages, exported via `src/click/__init__.py`.
- **`task_02` — Help text / formatting (`src/click/formatting.py`):** `HelpFormatter.write_table` for aligned tabular rendering with column spacing and left/right/center alignment.
- **`task_03` — Command / Group behavior (`src/click/core.py`):** Command aliasing with `aliases`, `alias_priority`, and `alias_fallback` resolution in `Command` and `Group.get_command`.
- **`task_04` — Utilities / stream and path helpers (`src/click/utils.py`):** `parse_key_value_pairs` pure helper for parsing delimited `key=value` strings into validated dictionaries.
- **`task_05` — Exceptions / error reporting (`src/click/exceptions.py`):** `ContextualTracebackException` extending `ClickException` with optional formatted traceback rendering.

Before ideation, `src/indexer.py` AST-scans `src/click/*.py` to build a compact repo map of all existing public classes, functions, and method signatures so the LLM never proposes features that already exist in Click 8.5.1.

## 3. `GeneratedTaskSpec` and `harbor_harness` Architecture

The pipeline separates task synthesis (`src/`) from container packaging and grading (`harbor_harness/`):
1. **Contract (`harbor_harness/schema.py`):** `GeneratedTaskSpec` defines the strict Pydantic schema (`task_id`, `repo`, `base_commit`, `instruction_md`, `solve_sh`, `test_file_name`, `test_file_content`, `fail_to_pass`, `pass_to_pass`).
2. **Packager (`harbor_harness/packager.py`):** `package_task` validates `task.toml` via Harbor's `TaskConfig.model_validate_toml` and materializes `environment/Dockerfile`, `instruction.md`, `solution/solve.sh`, and `tests/` (`test_feature.py`, `fail_to_pass.json`, `pass_to_pass.json`, `test.sh`).
3. **Validator (`harbor_harness/validator.py`):** `validate_task` runs two isolated Docker evaluations via `harbor run`:
   - **`nop` agent (`expected == 0.0`):** Confirms every `fail_to_pass` test fails on unmodified Click 8.5.1.
   - **`oracle` agent (`expected == 1.0`):** Applies `solution/solve.sh` and confirms 100% of `fail_to_pass` and all 20 `pass_to_pass` tests pass.

## 4. Token-Efficient AST Slicing, Worktree Diffing, and Self-Repair

Generating patches against large files like `src/click/core.py` (3,825 lines, ~149 KB) naively incurs high token cost and truncation errors. Our generator (`src/generator.py`) solves this in three layers:
1. **AST Slicing & Small Edits:** For files over 700 lines (`core.py`, `types.py`), `_extract_ast_slices` uses Python's `ast` module to extract a compact symbol/line-number outline plus only relevant class/method line ranges (reducing `core.py` prompt context by ~83–89%). The LLM emits small verbatim `old_code -> new_code` blocks with optional `near_line` disambiguation instead of rewriting whole files.
2. **Isolated `git worktree` & Cross-Platform Line Endings:** `_generate_git_diff_in_worktree` creates a detached temporary worktree at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` with `core.autocrlf=false` (preventing Windows CRLF vs. Linux LF `git apply` mismatches), compiles syntax with `SyntaxWarning` promoted to error, and verifies `git apply --check` using raw UTF-8 bytes before removing the worktree. `repos/click` remains completely untouched.
3. **Two-Tier Self-Repair Loop:**
   - **Local Pre-Flight (up to 2 retries):** Inside the temporary worktree, `src/generator.py` enforces AST checks (banning `from src.click` imports, parametrized tests, and control characters) and runs `pytest` on both base (`nop`) and patched (`oracle` + `pass_to_pass`) states before launching Docker.
   - **Harbor Outer Repair (up to 2 retries):** In `factory.py`, if Harbor validation fails, `collect_failure_logs` combines Harbor trial logs with diagnostic `pytest -vv` tracebacks and invokes `repair_task` to regenerate and re-validate.

## 5. Mutation Testing Methodology and Findings

Passing `nop=0.0` and `oracle=1.0` does not guarantee that tests assert meaningful behavior rather than trivial smoke checks. `src/mutate.py` closes this gap by copying each validated task (`task_01`–`task_05`) to a temporary directory, programmatically mutating one executable `+` logic line in `solution/solve.sh` (e.g., inverting `if` conditions while keeping patch hunk headers intact), and running Harbor's `oracle` check. Across all five tasks, every mutated patch applied cleanly and dropped `oracle_reward` below `1.0` (100% mutation kill rate), demonstrating that each generated `test_feature.py` suite genuinely verifies the implemented feature logic.
