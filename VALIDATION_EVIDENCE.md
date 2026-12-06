# Validation & Mutation Evidence

- **Target Repository:** `pallets/click` (release `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- **Validation Summary (`validation_report.json`):** `5/5` tasks valid (`nop_reward == 0.0`, `oracle_reward == 1.0`, `0` failed tasks)
- **Mutation Summary (`mutation_report.json`):** `5/5` mutants killed (`mutation_kill_rate == 1.0`, `0` survived mutants)
- **Regression Suite:** 20 fast, deterministic `pass_to_pass` Click tests per task (excluding `test_expand_args`)

## Harbor Validation & Mutation Matrix

| task_id | subsystem | nop_reward | oracle_reward | mutation_reward | retries_used | Harbor Log Paths |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `task_01` | Parameter types / validation (`src/click/types.py`) | `0.0` | `1.0` | `0.1667` | `1` | nop: `out/validation/task_01/nop/2026-12-06__12-09-47`<br>oracle: `out/validation/task_01/oracle/2026-12-06__12-10-17`<br>mutation: `out/mutation/task_01/oracle/2026-12-06__14-29-53` |
| `task_02` | Help text / formatting (`src/click/formatting.py`) | `0.0` | `1.0` | `0.3333` | `0` | nop: `out/validation/task_02/nop/2026-12-06__12-11-01`<br>oracle: `out/validation/task_02/oracle/2026-12-06__12-11-36`<br>mutation: `out/mutation/task_02/oracle/2026-12-06__14-30-46` |
| `task_03` | Command / Group behavior (`src/click/core.py`) | `0.0` | `1.0` | `0.0` | `0` | nop: `out/validation/task_03/nop/2026-12-06__13-38-31`<br>oracle: `out/validation/task_03/oracle/2026-12-06__13-39-09`<br>mutation: `out/mutation/task_03/oracle/2026-12-06__14-31-32` |
| `task_04` | Utilities / stream and path helpers (`src/click/utils.py`) | `0.0` | `1.0` | `0.0` | `0` | nop: `out/validation/task_04/nop/2026-12-06__14-24-32`<br>oracle: `out/validation/task_04/oracle/2026-12-06__14-25-13`<br>mutation: `out/mutation/task_04/oracle/2026-12-06__14-32-06` |
| `task_05` | Exceptions / error reporting (`src/click/exceptions.py`) | `0.0` | `1.0` | `0.2` | `0` | nop: `out/validation/task_05/nop/2026-12-06__12-20-14`<br>oracle: `out/validation/task_05/oracle/2026-12-06__12-20-44`<br>mutation: `out/mutation/task_05/oracle/2026-12-06__14-32-41` |

## Diagnosed & Fixed Failure Cases

1. **`task_01` Harbor Self-Repair (`0.6667 -> 1.0`, `retries_used: 1`):**
   - On the initial Harbor run, `task_01` (`RegexParamType`) passed `nop` (`0.0`) but scored `0.6667` on `oracle`. `factory.py` collected Harbor failure logs plus diagnostic `pytest -vv` tracebacks and invoked `repair_task` in `src/generator.py`, which corrected the implementation/test mismatch and passed Harbor (`oracle=1.0`) on retry 1.
2. **Windows CRLF vs. Linux LF Patch Mismatch:**
   - Passing `git apply` patches via Python `subprocess.run(..., text=True)` on Windows translated `\n` to `\r\n` on stdin against LF-indexed `repos/click` worktrees. Fixed in `src/generator.py` and `factory.py` by configuring `core.autocrlf=false` and passing raw UTF-8 `bytes` to `git apply`.
3. **Click `SyntaxWarning` Escalation & Import Isolation in Docker:**
   - Click's `pyproject.toml` treats warnings as errors (`SyntaxWarning` on unescaped regexes like `'\d'` caused collection errors), and `from src.click import ...` succeeded only locally in the worktree while failing inside Docker's `pip install -e .` environment. Added compile-time `SyntaxWarning` checks and AST import validation (`from src.*` rejection) in `src/generator.py`.
4. **NOP Contamination Prevention (`nop == 0.0`):**
   - Standalone backward-compatibility tests that omit new feature arguments pass on unmodified Click 8.5.1 and inflate `nop_reward > 0.0`. The local pre-flight check in `src/generator.py` runs each `fail_to_pass` node ID against unmodified base Click and rejects any test that passes before `solve.sh`.
5. **Token-Efficient AST Slicing for `src/click/core.py`:**
   - Full `core.py` (3,825 lines) inflated prompt costs and risked subclass-override misses. AST slicing in `src/generator.py` reduced `core.py` prompt context by ~89% while keeping targeted `Command` / `Group` method slices and `near_line` disambiguation, enabling `task_03` to pass Harbor on attempt 1 (`nop=0.0`, `oracle=1.0`).
