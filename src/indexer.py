from __future__ import annotations

import ast
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


PREFERRED_TEST_FILES = (
    "tests/test_basic.py",
    "tests/test_formatting.py",
    "tests/test_defaults.py",
    "tests/test_arguments.py",
    "tests/test_options.py",
    "tests/test_commands.py",
    "tests/test_context.py",
    "tests/test_chain.py",
    "tests/test_custom_classes.py",
    "tests/test_normalization.py",
    "tests/test_info_dict.py",
    "tests/test_exceptions/",
    "tests/test_types/",
    "tests/test_utils/",
)

EXCLUDED_TEST_TOKENS = (
    "test_expand_args",
    "test__expand_args",
    "winconsole",
    "windows",
    "locale",
    "encoding",
    "terminal_size",
    "tty",
    "color",
    "shell_completion",
    "compat",
    "deprecation",
)


@dataclass
class FunctionInfo:
    name: str
    signature: str
    doc_summary: str = ""


@dataclass
class ClassInfo:
    name: str
    bases: list[str]
    methods: list[FunctionInfo]
    doc_summary: str = ""


@dataclass
class ModuleInfo:
    rel_path: str
    classes: list[ClassInfo]
    functions: list[FunctionInfo]


@dataclass
class RepoIndex:
    repo_path: str
    base_commit: str
    modules: list[ModuleInfo]
    repo_map_text: str
    pass_to_pass: list[str]


def _first_doc_line(node: ast.AST) -> str:
    doc = ast.get_docstring(node) or ""
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return ""


def _unparse_safe(node: ast.AST | None) -> str:
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except Exception:
        return "..."


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = node.args
    parts: list[str] = []

    pos_only = list(args.posonlyargs)
    regular = list(args.args)
    all_pos = pos_only + regular
    num_pos = len(all_pos)
    num_defaults = len(args.defaults)
    default_offset = num_pos - num_defaults

    for idx, arg in enumerate(all_pos):
        if idx == len(pos_only) and pos_only:
            parts.append("/")
        text = arg.arg
        if arg.annotation is not None:
            text += f": {_unparse_safe(arg.annotation)}"
        if idx >= default_offset:
            default_node = args.defaults[idx - default_offset]
            text += f" = {_unparse_safe(default_node)}"
        parts.append(text)

    if pos_only and not regular:
        parts.append("/")

    if args.vararg is not None:
        var_text = f"*{args.vararg.arg}"
        if args.vararg.annotation is not None:
            var_text += f": {_unparse_safe(args.vararg.annotation)}"
        parts.append(var_text)
    elif args.kwonlyargs:
        parts.append("*")

    for kw_arg, kw_default in zip(args.kwonlyargs, args.kw_defaults):
        text = kw_arg.arg
        if kw_arg.annotation is not None:
            text += f": {_unparse_safe(kw_arg.annotation)}"
        if kw_default is not None:
            text += f" = {_unparse_safe(kw_default)}"
        parts.append(text)

    if args.kwarg is not None:
        kw_text = f"**{args.kwarg.arg}"
        if args.kwarg.annotation is not None:
            kw_text += f": {_unparse_safe(args.kwarg.annotation)}"
        parts.append(kw_text)

    ret = f" -> {_unparse_safe(node.returns)}" if node.returns is not None else ""
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    return f"{prefix}{node.name}({', '.join(parts)}){ret}"


def _is_public_method(name: str) -> bool:
    return (not name.startswith("_")) or name in {"__init__", "__call__", "__repr__"}


def _scan_module(file_path: Path, repo_root: Path) -> ModuleInfo:
    source = file_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(file_path))
    rel_path = file_path.relative_to(repo_root).as_posix()

    classes: list[ClassInfo] = []
    functions: list[FunctionInfo] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                functions.append(
                    FunctionInfo(
                        name=node.name,
                        signature=_format_signature(node),
                        doc_summary=_first_doc_line(node),
                    )
                )
        elif isinstance(node, ast.ClassDef):
            if not node.name.startswith("_"):
                bases = [_unparse_safe(b) for b in node.bases]
                methods: list[FunctionInfo] = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_public_method(item.name):
                        methods.append(
                            FunctionInfo(
                                name=item.name,
                                signature=_format_signature(item),
                                doc_summary=_first_doc_line(item),
                            )
                        )
                classes.append(
                    ClassInfo(
                        name=node.name,
                        bases=bases,
                        methods=methods,
                        doc_summary=_first_doc_line(node),
                    )
                )

    return ModuleInfo(rel_path=rel_path, classes=classes, functions=functions)


def build_repo_map(repo_path: str | Path) -> list[ModuleInfo]:
    """AST-scan src/click/*.py into structured module metadata."""
    repo_root = Path(repo_path).resolve()
    click_dir = repo_root / "src" / "click"
    if not click_dir.is_dir():
        raise FileNotFoundError(f"Expected Click source directory at {click_dir}")

    modules: list[ModuleInfo] = []
    for py_file in sorted(click_dir.glob("*.py")):
        modules.append(_scan_module(py_file, repo_root))
    return modules


def format_repo_map(modules: list[ModuleInfo]) -> str:
    """Format AST repo map into a compact, LLM-friendly text summary."""
    lines: list[str] = []
    for mod in modules:
        lines.append(f"=== {mod.rel_path} ===")
        if mod.functions:
            lines.append("Functions:")
            for fn in mod.functions:
                doc = f"  # {fn.doc_summary}" if fn.doc_summary else ""
                lines.append(f"  {fn.signature}{doc}")
        if mod.classes:
            lines.append("Classes:")
            for cls in mod.classes:
                base_str = f"({', '.join(cls.bases)})" if cls.bases else ""
                doc = f"  # {cls.doc_summary}" if cls.doc_summary else ""
                lines.append(f"  class {cls.name}{base_str}:{doc}")
                for method in cls.methods:
                    lines.append(f"    {method.signature}")
        lines.append("")
    return "\n".join(lines).strip()


def _is_candidate_node_id(node_id: str) -> bool:
    if "::" not in node_id:
        return False
    lower = node_id.lower()
    if any(token in lower for token in EXCLUDED_TEST_TOKENS):
        return False
    # Prefer unparametrized test node IDs so selection is clean and deterministic across platforms
    if "[" in node_id or "]" in node_id:
        return False
    return True


def _verify_node_ids_pass(repo_root: Path, node_ids: list[str]) -> list[str]:
    """Run pytest on candidate node IDs and keep only those that pass quickly."""
    if not node_ids:
        return []
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *node_ids],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        return node_ids

    passing: list[str] = []
    for nid in node_ids:
        res = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", nid],
            cwd=repo_root,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            passing.append(nid)
    return passing


def collect_pass_to_pass_tests(
    repo_path: str | Path,
    min_count: int = 15,
    max_count: int = 20,
) -> list[str]:
    """Collect 15-20 fast, stable existing pytest node IDs (excluding test_expand_args)."""
    repo_root = Path(repo_path).resolve()
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )

    raw_nodes = [
        line.strip().replace("\\", "/")
        for line in proc.stdout.splitlines()
        if "::" in line and not line.startswith("<")
    ]
    candidates = [n for n in raw_nodes if _is_candidate_node_id(n)]

    # Group by test file prefix to pick a balanced, fast spread across subsystems
    by_bucket: dict[str, list[str]] = {}
    for node in candidates:
        matched_prefix = next(
            (prefix for prefix in PREFERRED_TEST_FILES if node.startswith(prefix)),
            None,
        )
        if matched_prefix is None:
            continue
        by_bucket.setdefault(matched_prefix, []).append(node)

    selected: list[str] = []
    idx = 0
    while len(selected) < max_count:
        added_in_round = False
        for prefix in PREFERRED_TEST_FILES:
            bucket = by_bucket.get(prefix, [])
            if idx < len(bucket):
                selected.append(bucket[idx])
                added_in_round = True
                if len(selected) >= max_count:
                    break
        if not added_in_round:
            break
        idx += 1

    # Fallback: top up from remaining candidates if fewer than min_count
    if len(selected) < min_count:
        seen = set(selected)
        for node in candidates:
            if node not in seen:
                selected.append(node)
                seen.add(node)
                if len(selected) >= max_count:
                    break

    verified = _verify_node_ids_pass(repo_root, selected[:max_count])
    if len(verified) < min_count:
        # Try additional candidates if any selected ones failed
        seen = set(selected)
        extras = [n for n in candidates if n not in seen][: max_count * 2]
        verified_extras = _verify_node_ids_pass(repo_root, extras)
        for item in verified_extras:
            if len(verified) >= min_count:
                break
            verified.append(item)

    if len(verified) < min_count:
        raise RuntimeError(
            f"Only collected {len(verified)} passing pass_to_pass tests (expected >= {min_count})."
        )
    return verified[:max_count]


def get_head_commit(repo_path: str | Path) -> str:
    repo_root = Path(repo_path).resolve()
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def index_repo(repo_path: str | Path, min_tests: int = 15, max_tests: int = 20) -> RepoIndex:
    """Build AST repo map and collect stable pass_to_pass pytest node IDs."""
    repo_root = Path(repo_path).resolve()
    modules = build_repo_map(repo_root)
    repo_map_text = format_repo_map(modules)
    pass_to_pass = collect_pass_to_pass_tests(repo_root, min_count=min_tests, max_count=max_tests)
    base_commit = get_head_commit(repo_root)
    return RepoIndex(
        repo_path=str(repo_root),
        base_commit=base_commit,
        modules=modules,
        repo_map_text=repo_map_text,
        pass_to_pass=pass_to_pass,
    )
