"""Check static package boundaries without importing application resources."""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "src" / "supportpilot_ai"
ALLOWED = {
    "core": {"core"},
    "infrastructure": {"core", "infrastructure"},
    "ai": {"core", "infrastructure", "ai"},
    "modules": {"core", "infrastructure", "ai", "modules"},
    "runtime": {"core", "infrastructure", "ai", "modules"},
}
PUBLIC = (
    "ai.llm",
    "modules.ticket_classification",
    "modules.chat",
    "modules.ingestion",
    "modules.quotas",
    "core",
    "infrastructure.observability",
    "infrastructure",
)


def imports(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                yield node.lineno, name.name
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            for name in node.names:
                # Include the target for imports such as "from .. import api".
                target = f"{module}.{name.name}"
                if (
                    ROOT.parent.joinpath(*target.split("."))
                    .with_suffix(".py")
                    .is_file()
                    or ROOT.parent.joinpath(*target.split(".")).is_dir()
                ):
                    yield node.lineno, target
                else:
                    yield node.lineno, module


def violation(source, target):
    layer = source.split(".")[0]
    if layer in ALLOWED and target.split(".")[0] in {"fastapi", "starlette"}:
        return "HTTP imports belong in the API layer"
    if not target.startswith("supportpilot_ai."):
        return None
    path = target.removeprefix("supportpilot_ai.")
    if layer in ALLOWED and path.split(".")[0] not in ALLOWED[layer]:
        return "reversed dependency"
    if path == "infrastructure.observability.metrics":
        # This module is explicitly exported by observability.
        return None
    for package in PUBLIC:
        if path == package or source.startswith(package + "."):
            break
        if path.startswith(package + "."):
            return f"import from {package} through its public exports"
    return None


def test_application_imports():
    errors = []
    for file in ROOT.rglob("*.py"):
        relative = file.relative_to(ROOT)
        source = ".".join(relative.with_suffix("").parts)
        package = ".".join((ROOT.name, *relative.parent.parts))
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for line, target in imports(tree, package):
            if reason := violation(source, target):
                errors.append(f"{relative}:{line} imports {target} - {reason}")
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize(
    "source,statement",
    [
        ("ai.llm.breaker", "from ...modules.chat import stream_chat"),
        ("core.config", "from .. import api"),
        ("modules.chat.services", "import fastapi"),
        (
            "api.transport",
            "from supportpilot_ai.modules.chat.admission import StreamExpired",
        ),
    ],
)
def test_forbidden_imports_are_detected(source, statement):
    package = "supportpilot_ai." + source.rsplit(".", 1)[0]
    assert any(
        violation(source, name) for _, name in imports(ast.parse(statement), package)
    )
