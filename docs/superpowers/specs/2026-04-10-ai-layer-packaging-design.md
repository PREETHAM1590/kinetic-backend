# ai-layer Python Package Hardening — Design Spec
_Date: 2026-04-10_

## Problem
`ai-layer` already has a `pyproject.toml` and is installed via `-e ../ai-layer` in `fastapi-service/requirements.txt`. However:
1. `ai-layer/tests/test_south_asian_health.py` still uses `sys.path.insert` to locate package code, which should be unnecessary given the editable install.
2. There is no `conftest.py` at the `ai-layer` root to configure pytest path resolution, so tests are fragile when run from different working directories.
3. `pyproject.toml` has no `[tool.pytest.ini_options]` section — test discovery relies on default pytest behaviour.
4. Dev/test dependencies are not declared in `pyproject.toml` (`pytest` etc.), making the package harder to install for contributors.

## Goal
Make `ai-layer` a self-contained, properly installable Python package where:
- Tests run from any working directory without path hacks.
- `sys.path.insert` calls are removed from test files.
- `pytest` + test deps are declared as optional `dev` extras.
- Dockerfile verifies the package installs cleanly.

---

## Architecture

### Changes
| File | Change |
|------|--------|
| `ai-layer/pyproject.toml` | Add `[tool.pytest.ini_options]` (testpaths, root), add `[project.optional-dependencies] dev` with pytest + pytest-asyncio |
| `ai-layer/tests/test_south_asian_health.py` | Remove `sys.path.insert` — package import works via editable install |
| `ai-layer/tests/conftest.py` (new) | Empty marker file — ensures pytest treats `tests/` as a package and the project root is on sys.path |
| `fastapi-service/requirements.txt` | Already has `-e ../ai-layer`; ensure this stays |
| `fastapi-service/Dockerfile` | Verify `pip install -e ./ai-layer` step exists or add it |

### pyproject.toml additions
```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
]
```

### Why `pythonpath = ["."]`
With `pythonpath = ["."]` in pytest config, pytest adds the project root (where `trainer_service/`, `prompts/` etc. live) to `sys.path` automatically — the same effect the old `sys.path.insert` hack achieved, but declared declaratively and without mutation.

---

## Error Handling
- If `GEMINI_API_KEY` is absent in test env, existing mocks handle it.
- The editable install (`-e .`) means package code is always importable from the source tree without explicit path manipulation.

---

## Testing
- Run `pytest` from `ai-layer/` directory — all existing tests must pass.
- Run `pytest` from `kinetic-backend/` directory with `-p ai-layer` — tests must also resolve correctly.

---

## Out of Scope
- Converting `calorie-ai` to a package (separate project, different owner).
- Publishing to PyPI.
