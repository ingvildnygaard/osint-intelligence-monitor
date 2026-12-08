"""Console-script launcher for the Streamlit dashboard.

Streamlit pages must be executed by the Streamlit runtime, so this entry point
delegates to ``streamlit run`` instead of importing and calling the page module
directly. The ``osint dashboard`` CLI command offers the same behaviour with
port/address options.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    app_path = Path(__file__).resolve().with_name("app.py")
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app_path)])


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
