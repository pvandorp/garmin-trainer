#!/usr/bin/env python3
"""Tests for garmin_login.py's CLI wiring.

garmin_login.py is a human-run-only, interactive script (getpass/MFA
prompts) by deliberate design -- see .memlog.md / the skill's Design Notes
for why. It has no pure logic to unit test and must never be driven
end-to-end here (that would require a live Garmin account and would defeat
the point of the script by feeding it credentials programmatically). What's
covered instead: the argparse contract -- --help works, and --token-dir is
actually required.
Run with: python3 -m pytest test_garmin_login.py
(or plain `python3 test_garmin_login.py` for a lightweight self-check).
"""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "garmin_login.py"


def test_help_exits_zero():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True
    )
    assert result.returncode == 0
    assert "--token-dir" in result.stdout


def test_missing_token_dir_is_rejected():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True
    )
    assert result.returncode != 0
    assert "--token-dir" in result.stderr


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {t.__name__}: {exc}")
    sys.exit(1 if failures else 0)
