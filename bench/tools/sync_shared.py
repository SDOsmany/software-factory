"""Copy bench/_shared into every task, so all tasks use one identical base image
and grader. Run after editing anything in _shared; `--check` fails if a task
has drifted (CI runs it)."""
import shutil
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
SHARED = BENCH / "_shared"
TARGETS = {"Dockerfile": "environment/Dockerfile", "test.sh": "tests/test.sh",
           "score.py": "tests/score.py", "harness.py": "tests/harness.py"}


def main() -> int:
    check = "--check" in sys.argv
    drift = []
    for task in sorted(p for p in (BENCH / "tasks").iterdir() if (p / "task.toml").exists()):
        for src, rel in TARGETS.items():
            dest = task / rel
            want = (SHARED / src).read_bytes()
            if dest.exists() and dest.read_bytes() == want:
                continue
            if check:
                drift.append(str(dest.relative_to(BENCH)))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SHARED / src, dest)
            if dest.suffix == ".sh":
                dest.chmod(0o755)
    if drift:
        print("out of sync with bench/_shared:\n  " + "\n  ".join(drift))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
