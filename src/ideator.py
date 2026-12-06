from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from src.indexer import RepoIndex, format_repo_map
from src.llm import parse_structured


@dataclass(frozen=True)
class SubsystemSlot:
    task_id: str
    subsystem: str
    primary_file: str
    guidance: str


SUBSYSTEM_SLOTS: tuple[SubsystemSlot, ...] = (
    SubsystemSlot(
        task_id="task_01",
        subsystem="Parameter types / validation",
        primary_file="src/click/types.py",
        guidance=(
            "Introduce a new ParamType subclass or new validation/conversion capability on "
            "an existing ParamType in src/click/types.py (and optionally export in src/click/__init__.py "
            "if it is a new top-level type)."
        ),
    ),
    SubsystemSlot(
        task_id="task_02",
        subsystem="Help text / formatting",
        primary_file="src/click/formatting.py",
        guidance=(
            "Introduce a new HelpFormatter method or formatting capability in src/click/formatting.py "
            "(for example, structured formatting helpers, wrapping/alignment options, or new section/definition rendering)."
        ),
    ),
    SubsystemSlot(
        task_id="task_03",
        subsystem="Command / Group behavior",
        primary_file="src/click/core.py",
        guidance=(
            "Introduce a new behavioral feature in Command, Group, or MultiCommand-style dispatch/execution "
            "in src/click/core.py (for example, hooks, command aliasing/resolution options, or execution metadata/controls)."
        ),
    ),
    SubsystemSlot(
        task_id="task_04",
        subsystem="Utilities / stream and path helpers",
        primary_file="src/click/utils.py",
        guidance=(
            "Introduce a purely OS-independent helper function in src/click/utils.py "
            "(and optionally export it in src/click/__init__.py) for parsing key=value string pairs "
            "into a dictionary (e.g., handling whitespace, custom separators, and validation errors). "
            "MUST be a standalone pure function ONLY — NO filesystem path helpers, NO `os.path`, "
            "NO string truncation/character-counting helpers, NO context managers, NO generators (`yield`), and NO decorators."
        ),
    ),
    SubsystemSlot(
        task_id="task_05",
        subsystem="Exceptions / error reporting",
        primary_file="src/click/exceptions.py",
        guidance=(
            "Introduce a new exception class, structured error formatting capability, or contextual "
            "error-reporting feature in src/click/exceptions.py."
        ),
    ),
)


class FeatureProposal(BaseModel):
    task_id: str = Field(..., description="Exact slot task_id, e.g. task_01")
    subsystem: str = Field(..., description="Target Click subsystem name")
    primary_file: str = Field(..., description="Primary source file path relative to repo root")
    target_files: list[str] = Field(
        ...,
        min_length=1,
        description="Relative source file paths to inspect and modify (must include primary_file)",
    )
    title: str = Field(..., min_length=5, description="Concise feature title")
    summary: str = Field(..., min_length=20, description="Clear 2-3 sentence overview of the new feature")
    api_design: str = Field(
        ...,
        min_length=30,
        description="Exact public classes/functions/methods/parameters, signatures, defaults, and behavior",
    )
    acceptance_criteria: list[str] = Field(
        ...,
        min_length=3,
        description="Concrete new-feature behavioral requirements that FAIL on Click 8.5.1 and PASS once implemented (do not include pure backward-compatibility criteria)",
    )


class IdeationResponse(BaseModel):
    proposals: list[FeatureProposal]


def _validate_proposals(
    proposals: list[FeatureProposal],
    slots: tuple[SubsystemSlot, ...],
    repo_root: Path,
) -> list[str]:
    errors: list[str] = []
    if len(proposals) != len(slots):
        errors.append(f"Expected {len(slots)} proposals, got {len(proposals)}.")
        return errors

    seen_titles: set[str] = set()
    for slot, prop in zip(slots, proposals):
        if prop.task_id != slot.task_id:
            errors.append(f"Proposal task_id mismatch: expected {slot.task_id}, got {prop.task_id}.")
        if prop.primary_file != slot.primary_file:
            errors.append(
                f"{slot.task_id}: primary_file must be {slot.primary_file}, got {prop.primary_file}."
            )
        if slot.primary_file not in prop.target_files:
            errors.append(f"{slot.task_id}: target_files must include {slot.primary_file}.")
        for rel in prop.target_files:
            if not rel.startswith("src/click/") or not (repo_root / rel).is_file():
                errors.append(f"{slot.task_id}: invalid target file '{rel}'.")
        norm_title = prop.title.strip().lower()
        if norm_title in seen_titles:
            errors.append(f"Duplicate feature title detected: '{prop.title}'.")
        seen_titles.add(norm_title)
    return errors


def ideate_features(
    repo_index: RepoIndex,
    num_tasks: int = 5,
    model: str | None = None,
    only_tasks: set[str] | None = None,
) -> list[FeatureProposal]:
    """Propose substantively distinct NEW Click 8.5.1 features across 5 subsystems."""
    if num_tasks < 1 or num_tasks > len(SUBSYSTEM_SLOTS):
        raise ValueError(f"num_tasks must be between 1 and {len(SUBSYSTEM_SLOTS)}, got {num_tasks}")

    slots = SUBSYSTEM_SLOTS[:num_tasks]
    if only_tasks:
        slots = tuple(s for s in slots if s.task_id in only_tasks)
        if not slots:
            raise ValueError(f"No matching subsystem slots for only_tasks={sorted(only_tasks)}")
    repo_root = Path(repo_index.repo_path)

    needed_files = {s.primary_file for s in slots} | {"src/click/__init__.py"}
    if only_tasks:
        filtered_modules = [m for m in repo_index.modules if m.rel_path in needed_files]
        repo_map_text = format_repo_map(filtered_modules)
    else:
        repo_map_text = repo_index.repo_map_text

    slot_lines = "\n".join(
        f"- {s.task_id} | subsystem: {s.subsystem} | primary_file: {s.primary_file}\n  Guidance: {s.guidance}"
        for s in slots
    )

    system_prompt = (
        "You are a senior Python library architect designing benchmark coding tasks for pallets/click "
        "(version 8.5.1). Every task you propose MUST be a genuinely NEW, well-scoped, self-contained "
        "feature that does NOT already exist in Click 8.5.1, is NOT a bug fix or refactor, preserves "
        "100% backward compatibility with existing Click APIs and tests, and can be thoroughly verified "
        "with standalone pytest tests (without network access, external tools, or OS-specific APIs)."
    )

    target_count = len(slots)
    base_user_prompt = f"""Propose exactly {target_count} substantively distinct NEW feature tasks for pallets/click (base commit {repo_index.base_commit}).

Required subsystem slots (you MUST return one proposal per slot in this exact order):
{slot_lines}

Rules:
1. Inspect the Click 8.5.1 AST repo map below carefully. Do NOT propose any class, parameter, method, or behavior that already exists in Click 8.5.1.
2. No bug fixes, no documentation-only changes, no refactoring-only tasks.
3. Keep `target_files` minimal and focused (include `primary_file`, and only add `src/click/__init__.py` if the feature explicitly exports a new top-level symbol in `click`).
4. Any new parameters added to existing Click classes or methods MUST have backward-compatible defaults (`None`, `False`, etc.) so all existing Click tests continue to pass untouched.
5. Specify exact symbol names, parameter names, types, defaults, and edge cases in `api_design` so an engineer can implement it unambiguously.
6. Keep every feature focused, self-contained, and synchronous (no async hooks/coroutines or OS-specific APIs). For `task_04` (`src/click/utils.py`), the proposed feature MUST be a purely OS-independent helper function for parsing `key=value` string pairs into a dictionary (handling whitespace, custom separators, and validation errors) — NO filesystem path helpers, NO `os.path`, NO string truncation, NO context managers, NO generators, and NO decorators.
7. Every item in `acceptance_criteria` MUST test the NEW feature so it fails on unmodified Click 8.5.1 (do NOT add an acceptance criterion like "existing behavior without new args still works", since backward compatibility is tested separately).

Click 8.5.1 AST Repo Map:
{repo_map_text}
"""

    prompt = base_user_prompt
    last_errors: list[str] = []
    for attempt in range(3):
        result = parse_structured(
            system_prompt=system_prompt,
            user_prompt=prompt,
            response_model=IdeationResponse,
            model=model,
            temperature=0.3,
        )
        errors = _validate_proposals(result.proposals, slots, repo_root)
        if not errors:
            # Normalize subsystem label to match slot cleanly
            normalized: list[FeatureProposal] = []
            for slot, prop in zip(slots, result.proposals):
                normalized.append(prop.model_copy(update={"subsystem": slot.subsystem}))
            return normalized
        last_errors = errors
        prompt = (
            base_user_prompt
            + "\n\nYour previous response failed validation:\n- "
            + "\n- ".join(errors)
            + "\nFix all issues and try again."
        )

    raise RuntimeError(f"Ideation failed validation after 3 attempts: {last_errors}")
