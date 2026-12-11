import tomllib

from software_factory import config
from software_factory.pipeline import write_policy


def test_write_policy_merges_plan_and_config(tmp_path):
    (tmp_path / ".bmad-loop").mkdir()
    (tmp_path / ".bmad-loop" / "policy.toml").write_text(
        '# comment\n[limits]\nmax_review_cycles = 3\nartifact_file_max_mb = 5\n[stories]\nsource = "sprint-status"\n')
    cfg = config.load(tmp_path, {"models": {"dev": "m1", "review": "m2", "effort": "high"},
                                 "loop": {"verify": ["ruff check ."], "isolation": "none"}})
    write_policy(tmp_path, cfg, {"verify": ["pytest -q"]}, headless_mode=True)
    policy = tomllib.loads((tmp_path / ".bmad-loop" / "policy.toml").read_text())
    assert policy["stories"]["source"] == "tickets"
    assert policy["verify"]["commands"] == ["pytest -q", "ruff check ."]
    assert policy["limits"]["artifact_file_max_mb"] == 5  # untouched keys survive
    assert policy["adapter"]["model"] == "m1"
    assert policy["adapter"]["review"]["model"] == "m2"
    assert "--effort" in policy["adapter"]["extra_args"]
    assert policy["scm"]["isolation"] == "none"
    assert policy["notify"]["desktop"] is False
    assert policy["gates"]["mode"] == "none"
