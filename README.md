# Innodata Coding Task Factory

Automated LLM-driven SWE-bench-style coding task synthesis, packaging, Harbor Docker validation, mutation testing, and inspection dashboard targeting `pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

## Prerequisites

- **Docker** (Docker Desktop / Docker Engine running locally for Harbor container validation)
- **Python 3.11+** (tested with Python 3.13 + `venv`)
- **Harbor 0.25.x** (`harbor==0.25.0` installed in the Python virtual environment)
- **Node.js 18+** and **npm** (for the Express + React dashboard)
- **Git** (for isolated `git worktree` patch generation and Docker `git clone`)

## Repository Structure

- `src/indexer.py` — AST-scans `repos/click/src/click/*.py` into a compact repo map and collects 20 fast, stable `pass_to_pass` pytest node IDs (excluding `test_expand_args`).
- `src/ideator.py` — Proposes 5 distinct new feature tasks across 5 Click subsystems (`types.py`, `formatting.py`, `core.py`, `utils.py`, `exceptions.py`).
- `src/generator.py` — Uses AST slicing + small `old_code -> new_code` edits, an isolated temporary `git worktree` at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, and a fast local `pytest` pre-flight check to produce `GeneratedTaskSpec` payloads and repair failing tasks.
- `src/llm.py` — Loads `.env` via `python-dotenv` and invokes OpenAI structured outputs (`gpt-4.1-mini` default, configurable via `OPENAI_MODEL`).
- `src/mutate.py` — Mutation testing suite that deliberately breaks one logic line in each task's `solution/solve.sh` and confirms Harbor oracle reward drops below `1.0`.
- `factory.py` — End-to-end CLI orchestrator (`index -> ideate -> generate -> package -> Harbor validate -> self-repair -> report`).
- `harbor_harness/` — Pydantic contract (`schema.py`), Harbor task packager (`packager.py`), Harbor Docker validator (`validator.py`), and batch runner (`batch_runner.py`).
- `tasks/` — Validated Harbor-compliant task directories (`task_01` through `task_05`).
- `dashboard/` — Full-stack Express.js (`dashboard/server`) + React/Vite/Tailwind CSS (`dashboard/client`) task & metrics explorer.

## Setup

1. Activate the Python virtual environment (or prefix commands with `venv\Scripts\python.exe`):
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. Create `.env` in the repository root:
   ```env
   OPENAI_API_KEY=sk-...
   # Optional override (defaults to gpt-4.1-mini)
   # OPENAI_MODEL=gpt-4.1-mini
   ```

## Usage

### 1. Run the Full Task Factory Pipeline
Generate, package, and Harbor-validate all 5 tasks in one command:
```bash
python factory.py --repo repos/click --num-tasks 5 --output tasks/
```
To regenerate and validate specific task slots while preserving other validated tasks:
```bash
python factory.py --repo repos/click --num-tasks 5 --output tasks/ --only-tasks task_03,task_04
```
Outputs `generated_tasks.json` and `validation_report.json`.

### 2. Run Mutation Testing
Verify that every task's test suite catches a broken reference solution (`mutation_reward < 1.0`):
```bash
python src/mutate.py
```
Outputs `mutation_report.json`.

### 3. Validate Existing Tasks via Harbor Harness
```bash
python -m harbor_harness.validator tasks/task_01
python -m harbor_harness.batch_runner generated_tasks.json
```

### 4. Start the Full-Stack Dashboard
Start the Express API server (port `5000`):
```bash
cd dashboard/server
npm install
npm start
```
In a second terminal, start the React + Vite frontend (port `5173`):
```bash
cd dashboard/client
npm install
npm run dev
```
Open `http://localhost:5173` in your browser to inspect KPIs, validation/mutation badges, `instruction.md`, `solve.sh` diffs, and `fail_to_pass` / `pass_to_pass` pytest suites.
