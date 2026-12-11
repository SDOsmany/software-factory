import tomllib

from software_factory import config
from software_factory.cli import _parse_set


def test_defaults_roundtrip_through_toml():
    assert tomllib.loads(config.dumps(config.DEFAULTS)) == config.DEFAULTS


def test_nested_tables_roundtrip():
    data = {"adapter": {"name": "claude", "review": {"model": "x"}}, "verify": {"commands": ["pytest -q"]}}
    assert tomllib.loads(config.dumps(data)) == data


def test_deep_merge_does_not_mutate():
    base = {"a": {"b": 1, "c": 2}}
    out = config.deep_merge(base, {"a": {"c": 3}})
    assert out == {"a": {"b": 1, "c": 3}} and base == {"a": {"b": 1, "c": 2}}


def test_load_reads_project_file_and_overrides(tmp_path):
    (tmp_path / "factory.toml").write_text('[models]\ndev = "claude-sonnet-5-5"\n')
    cfg = config.load(tmp_path, {"loop": {"isolation": "none"}})
    assert cfg["models"]["dev"] == "claude-sonnet-5-5"
    assert cfg["loop"]["isolation"] == "none"
    assert cfg["loop"]["max_review_cycles"] == 3


def test_parse_set():
    assert _parse_set(["loop.isolation=none", "loop.max_review_cycles=2", "loop.verify=[\"pytest\"]"]) == {
        "loop": {"isolation": "none", "max_review_cycles": 2, "verify": ["pytest"]}}
