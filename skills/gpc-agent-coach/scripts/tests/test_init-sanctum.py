#!/usr/bin/env python3
"""Tests for init-sanctum.py's pure/file-parsing logic: YAML config parsing
(including the _bmad/core/config.yaml path fix), frontmatter extraction,
variable substitution, and capability discovery/registry generation. Doesn't
touch the real sanctum -- everything runs against temp files.
Run with: python3 -m pytest test_init_sanctum.py
(or plain `python3 test_init_sanctum.py` for a lightweight self-check).
"""
import importlib.util
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "init-sanctum.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("init_sanctum", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parse_yaml_config_reads_simple_scalars():
    mod = _load_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_path = Path(tmp) / "config.yaml"
        config_path.write_text("user_name: Patriek\ncommunication_language: English\n# a comment\n\nempty_value:\n")
        config = mod.parse_yaml_config(config_path)
        assert config == {"user_name": "Patriek", "communication_language": "English"}


def test_parse_yaml_config_missing_file_returns_empty():
    mod = _load_module()
    assert mod.parse_yaml_config(Path("/nonexistent/config.yaml")) == {}


def test_parse_yaml_config_strips_quotes():
    mod = _load_module()
    with tempfile.TemporaryDirectory() as tmp:
        config_path = Path(tmp) / "config.yaml"
        config_path.write_text('project_name: "Garmin Trainer"\n')
        config = mod.parse_yaml_config(config_path)
        assert config["project_name"] == "Garmin Trainer"


def test_parse_frontmatter_extracts_yaml_block():
    mod = _load_module()
    with tempfile.TemporaryDirectory() as tmp:
        md_path = Path(tmp) / "cap.md"
        md_path.write_text("---\nname: check-in\ncode: CHK\ndescription: Have today's conversation\n---\n\n# Body\n")
        meta = mod.parse_frontmatter(md_path)
        assert meta == {"name": "check-in", "code": "CHK", "description": "Have today's conversation"}


def test_parse_frontmatter_no_block_returns_empty():
    mod = _load_module()
    with tempfile.TemporaryDirectory() as tmp:
        md_path = Path(tmp) / "plain.md"
        md_path.write_text("# Just a heading\n")
        assert mod.parse_frontmatter(md_path) == {}


def test_substitute_vars_replaces_all_occurrences():
    mod = _load_module()
    result = mod.substitute_vars("Hello {user_name}, born {birth_date}. Hi {user_name}!", {"user_name": "Patriek", "birth_date": "2026-07-13"})
    assert result == "Hello Patriek, born 2026-07-13. Hi Patriek!"


def test_discover_capabilities_skips_skill_only_files():
    mod = _load_module()
    with tempfile.TemporaryDirectory() as tmp:
        refs = Path(tmp)
        (refs / "check-in.md").write_text("---\nname: check-in\ncode: CHK\ndescription: d\n---\n")
        (refs / "first-breath.md").write_text("---\nname: first-breath\ndescription: no code field\n---\n")
        capabilities = mod.discover_capabilities(refs, "references")
        assert [c["code"] for c in capabilities] == ["CHK"]


def test_discover_capabilities_requires_name_and_code():
    mod = _load_module()
    with tempfile.TemporaryDirectory() as tmp:
        refs = Path(tmp)
        (refs / "no-code.md") .write_text("---\nname: something\ndescription: d\n---\n")
        assert mod.discover_capabilities(refs, "references") == []


def test_generate_capabilities_md_builtin_only():
    mod = _load_module()
    caps = [{"code": "CHK", "name": "check-in", "description": "d", "source": "references/check-in.md"}]
    content = mod.generate_capabilities_md(caps, evolvable=False)
    assert "| [CHK] | check-in | d | `references/check-in.md` |" in content
    assert "## Learned" not in content


def test_generate_capabilities_md_evolvable_adds_learned_section():
    mod = _load_module()
    content = mod.generate_capabilities_md([], evolvable=True)
    assert "## Learned" in content
    assert "capability-authoring.md" in content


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
    import sys
    sys.exit(1 if failures else 0)
