# Innodata Coding Task Factory

Automated SWE-bench-style coding task packaging and Harbor Docker validation harness.

## Repository Structure

- harbor_harness/schema.py: Pydantic contract (GeneratedTaskSpec) shared between generator and harness.
- harbor_harness/packager.py: Materializes GeneratedTaskSpec into a Harbor task directory.
- harbor_harness/validator.py: Runs Harbor evaluation against nop (0.0) and oracle (1.0).
- harbor_harness/batch_runner.py: Validates a JSON batch of generated tasks and outputs validation_summary.json.
- tasks/: Validated Harbor task directories.

## Usage

- Validate single task: python -m harbor_harness.validator tasks/manual_test
- Validate batch JSON: python -m harbor_harness.batch_runner generated_tasks.json
