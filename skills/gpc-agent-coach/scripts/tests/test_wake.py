#!/usr/bin/env python3
"""Tests for wake.py's mode detection -- run as a subprocess against a temp
project root, the way the agent actually invokes it, rather than importing
(the script is a CLI entry point, not a library of pure functions).
Run with: python3 -m pytest test_wake.py
(or plain `python3 test_wake.py` for a lightweight self-check).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "wake.py"


def _run(project_root):
    return subprocess.run([sys.executable, str(SCRIPT), str(project_root)], capture_output=True, text=True)


def test_no_sanctum_reports_first_breath():
    with tempfile.TemporaryDirectory() as tmp:
        result = _run(tmp)
        assert result.returncode == 0
        assert "MODE: FIRST_BREATH" in result.stdout
        assert "first-breath.md" in result.stdout


def test_sanctum_with_core_files_reports_waking_and_dumps_identity():
    with tempfile.TemporaryDirectory() as tmp:
        sanctum = Path(tmp) / "_bmad" / "memory" / "gpc-agent-coach"
        sanctum.mkdir(parents=True)
        (sanctum / "CREED.md").write_text("# Creed\nBe honest.")
        (sanctum / "MEMORY.md").write_text("# Memory\nNothing yet.")
        (sanctum / "PERSONA.md").write_text("# Persona\nCoach.")

        result = _run(tmp)
        assert result.returncode == 0
        assert "MODE: WAKING" in result.stdout
        assert "===== CREED.md =====" in result.stdout
        assert "Be honest." in result.stdout
        assert "===== BOND.md =====" in result.stdout
        assert "(missing: BOND.md)" in result.stdout  # BOND.md wasn't created -- reported, not a crash


def test_sanctum_missing_core_files_still_reports_first_breath():
    with tempfile.TemporaryDirectory() as tmp:
        sanctum = Path(tmp) / "_bmad" / "memory" / "gpc-agent-coach"
        sanctum.mkdir(parents=True)
        (sanctum / "PERSONA.md").write_text("# Persona\n")  # CREED.md/MEMORY.md missing -> not a real sanctum yet
        result = _run(tmp)
        assert "MODE: FIRST_BREATH" in result.stdout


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
