"""Future Community Cloud entry point. This process serves recorded data only."""

import os
import sys
from pathlib import Path

os.environ["SENTINELOPS_PUBLIC_RECORDED"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sentinelops.dashboard.app import main  # noqa: E402

main()
