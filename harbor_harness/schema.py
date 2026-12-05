from pydantic import BaseModel, Field


class GeneratedTaskSpec(BaseModel):
    task_id: str = Field(..., pattern=r"^[a-zA-Z0-9._-]+$", description="Folder name under tasks/")
    repo: str = Field(default="pallets/click", description="Target repository in org/repo format")
    base_commit: str = Field(..., min_length=7, description="Pinned git commit SHA")
    license: str = Field(default="BSD-3-Clause")
    instruction_md: str = Field(..., min_length=20, description="Task prompt shown to the evaluated agent")
    solve_sh: str = Field(..., description="Bash script applying the reference solution")
    test_file_name: str = Field(..., pattern=r"^test_[a-zA-Z0-9_]+\.py$")
    test_file_content: str = Field(..., description="Pytest suite verifying the task")
    fail_to_pass: list[str] = Field(..., min_length=1, description="Node IDs that fail before solve.sh and pass after")
    pass_to_pass: list[str] = Field(
        default_factory=lambda: ["tests/test_utils.py::test_echo_with_capsys"],
        description="Existing regression tests that must always pass"
    )
