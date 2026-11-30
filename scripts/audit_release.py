"""Flag credential signatures and personal emails without printing candidate values."""

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIGNATURES = {
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "private-key": re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
    "token": re.compile(
        r"\b(?:gsk_[\w-]{20,}|gh[pousr]_[\w-]{20,}|github_pat_[\w-]{20,}|AKIA[A-Z0-9]{16}|sk-(?:proj-)?[\w-]{20,})\b"
    ),
    "credential-assignment": re.compile(
        r"""(?im)^[ \t]*(?:SENTINELOPS_OPERATOR_SECRET|GROQ_API_KEY|OPENAI_API_KEY)\s*="""
        r"""\s*["']?[A-Za-z0-9_./+=-]{20,}"""
    ),
    "private-path": re.compile(r"/home/[a-z][\w-]*/|/Users/[a-z][\w-]*/"),
}


def scan(paths):
    findings = []
    for path in sorted(set(paths)):
        if path.suffix.lower() in {".png", ".svg", ".pdf", ".pyc"}:
            continue
        text = path.read_bytes().decode("utf-8", errors="ignore")
        for name, pattern in SIGNATURES.items():
            count = sum(
                1
                for match in pattern.finditer(text)
                if name != "email" or not match.group().endswith(("@example.com", "@example.org"))
            )
            if count:
                findings.append((str(path.relative_to(ROOT)), name, count))
    return findings


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--local-records", action="store_true")
    options = cli.parse_args()
    names = (
        subprocess.check_output(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
        )
        .decode()
        .split("\0")
    )
    paths = {ROOT / name for name in names if name}
    if options.local_records:
        paths.update(path for path in (ROOT / "results").rglob("*") if path.is_file())
    findings = scan(paths)
    for finding in findings:
        print(*finding)
    print(
        f"Examined {len(paths)} paths, including binary/image exclusions. "
        f"Findings: {len(findings)}."
    )
    raise SystemExit(bool(findings))
