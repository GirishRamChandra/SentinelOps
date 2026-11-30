"""Copy the recorded demo and locked dependencies to a fresh release staging directory."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "deploy/public_manifest.json"
BASE = (
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "pyproject.toml",
    "uv.lock",
    "requirements.txt",
    "deploy/requirements.txt",
    "deploy/streamlit_public.py",
    MANIFEST,
)


def stage(target: Path):
    manifest = json.loads((ROOT / MANIFEST).read_bytes())
    for relative, expected in manifest.items():
        source = (ROOT / relative).resolve()
        if (
            not source.is_relative_to(ROOT)
            or hashlib.sha256(source.read_bytes()).hexdigest() != expected
        ):
            raise ValueError(f"Demo artifact integrity failure: {relative}")
    target.mkdir(parents=True, exist_ok=False)
    files = [*BASE, *manifest]
    files.extend(str(path.relative_to(ROOT)) for path in (ROOT / "src/sentinelops").rglob("*.py"))
    for relative in files:
        out = target / relative
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes((ROOT / relative).read_bytes())
    config = (ROOT / ".streamlit/config.toml").read_text()
    (target / ".streamlit").mkdir()
    (target / ".streamlit/config.toml").write_text(
        "\n".join(line for line in config.splitlines() if not line.startswith("address =")) + "\n"
    )
    return len(files) + 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(f"Staged {stage(args.destination)} files for the recorded-only demonstration.")
