"""The demo must produce identical output on a second run.

A demo that is only ever run once is blind to accumulated state. This is the
test that keeps it honest -- and the reason ``scripts/demo.py`` is not allowed
to delete anything to get itself a clean slate. When the ledger lands in stage
3, an ``unknown`` reservation will hold quota indefinitely by design; if that
leaks between scenarios, this test goes red instead of the demo quietly
reporting different statuses on Tuesday.
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO = REPO_ROOT / "scripts" / "demo.py"


def run_demo() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(DEMO)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )


def test_demo_succeeds():
    result = run_demo()
    assert result.returncode == 0, f"demo failed:\n{result.stdout}\n{result.stderr}"


def test_demo_output_is_byte_identical_across_runs():
    first = run_demo()
    second = run_demo()

    assert first.stdout == second.stdout, (
        "two consecutive demo runs produced different output; "
        "something is carrying state between runs"
    )


def test_demo_reports_every_scenario():
    result = run_demo()
    # Each scenario prints its own verdict, so one failure cannot silence the
    # diagnosis of the others.
    assert result.stdout.count("expected  ") == result.stdout.count("got       ")
    assert "scenarios behaved as documented" in result.stdout
