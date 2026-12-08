#!/usr/bin/env bash
# Create (or rebuild) the project virtual environment reproducibly.
#
# macOS + Python 3.15 note: site.py skips *.pth files carrying the UF_HIDDEN
# flag. Some tools set that flag on everything under dot-directories, which
# would silently break the editable install. We clear the flag and also install
# a small sitecustomize shim so `src/` stays importable either way.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"

"$PYTHON" -m venv .venv
chflags -R nohidden .venv 2>/dev/null || true

.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -e ".[dev]"

SITE_PACKAGES="$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
cat > "$SITE_PACKAGES/sitecustomize.py" <<'PY'
"""Make the project's src/ directory importable in editable development.

This is a safety net for macOS where Python 3.15 skips hidden ``*.pth`` files;
the normal editable install remains the primary mechanism.
"""
from pathlib import Path
import sys

for _parent in Path(__file__).resolve().parents:
    if (_parent / "pyproject.toml").is_file() and (_parent / "src").is_dir():
        _src = _parent / "src"
        if str(_src) not in sys.path:
            sys.path.insert(0, str(_src))
        break
PY
chflags nohidden "$SITE_PACKAGES/sitecustomize.py" 2>/dev/null || true

.venv/bin/python -c "import osint_monitor; print('osint_monitor import OK:', osint_monitor.__version__)"
.venv/bin/python -m pip check
