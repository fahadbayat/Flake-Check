import ast
import subprocess

import pytest

from flakecheck import cli
from flakecheck.analyzer import analyze_tree


def outcomes(fails, total=20):
    return ["FAIL"] * fails + ["PASS"] * (total - fails)


def test_stable():
    assert cli.get_status(outcomes(0), outcomes(0)) == "STABLE"


def test_always_fails():
    status = cli.get_status(outcomes(20), outcomes(20))
    assert status.startswith("ALWAYS FAILS")


def test_always_fails_at_threshold():
    status = cli.get_status(outcomes(18), outcomes(18))
    assert status.startswith("ALWAYS FAILS")


def test_flaky_below_threshold():
    status = cli.get_status(outcomes(18), outcomes(17))
    assert status.startswith("FLAKY")


def test_suspect_when_failed_only_shuffled():
    status = cli.get_status(outcomes(0), outcomes(10))
    assert status.startswith("SUSPECT")


def test_flaky_when_normal_runs_fail():
    status = cli.get_status(outcomes(5), outcomes(5))
    assert status.startswith("FLAKY")


def test_suspect_for_rare_shuffled_failure():
    status = cli.get_status(outcomes(0), outcomes(1))
    assert status.startswith("SUSPECT")


def causes_of(source):
    return analyze_tree(ast.parse(source))["test_x"]


def test_detects_random():
    source = "import random\ndef test_x():\n    assert random.random() > 0.3\n"
    assert causes_of(source) == ["uses random"]


def test_detects_time():
    source = "import time\ndef test_x():\n    time.sleep(1)\n"
    assert causes_of(source) == ["depends on time"]


def test_detects_network():
    source = "import requests\ndef test_x():\n    requests.get('http://example.com')\n"
    assert causes_of(source) == ["uses network"]


def test_detects_shared_state():
    source = "shared = []\ndef test_x():\n    shared.append(1)\n"
    assert causes_of(source) == ["uses shared module-level state"]


def test_clean_test_has_no_causes():
    source = "def test_x():\n    assert 1 + 1 == 2\n"
    assert causes_of(source) == []


def test_recheck_confirmed():
    line = cli.describe_recheck("SUSPECT: failed only when shuffled", 100, 100)
    assert "confirmed" in line


def test_recheck_rare_flake():
    line = cli.describe_recheck("SUSPECT: failed only when shuffled", 0, 100)
    assert "rare flake" in line


def test_recheck_partial_for_flaky():
    line = cli.describe_recheck("FLAKY (normal: 5/20, shuffled: 5/20)", 29, 100)
    assert line == "alone: failed 29/100"


def test_parse_args_defaults(tmp_path):
    result = cli.parse_args(["flakecheck", str(tmp_path)])
    assert result == (str(tmp_path), 10, 100)


def test_parse_args_values(tmp_path):
    result = cli.parse_args(["flakecheck", str(tmp_path), "20", "50"])
    assert result == (str(tmp_path), 20, 50)


def test_parse_args_no_arguments():
    with pytest.raises(ValueError, match="Usage"):
        cli.parse_args(["flakecheck"])


def test_parse_args_rejects_non_number(tmp_path):
    with pytest.raises(ValueError, match="whole numbers"):
        cli.parse_args(["flakecheck", str(tmp_path), "50\\"])


def test_parse_args_rejects_missing_path():
    with pytest.raises(ValueError, match="not found"):
        cli.parse_args(["flakecheck", "no_such_folder"])


def test_missing_report_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError):
        cli.run_tests_once("x.py", 0, False, str(tmp_path))


def test_stale_report_is_not_reused(tmp_path, monkeypatch):
    (tmp_path / "report_0.xml").write_text("<testsuites></testsuites>")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError):
        cli.run_tests_once("x.py", 0, False, str(tmp_path))


def test_parse_args_rejects_zero_runs(tmp_path):
    with pytest.raises(ValueError, match="at least 1"):
        cli.parse_args(["flakecheck", str(tmp_path), "0"])


def test_parse_args_rejects_negative_alone_runs(tmp_path):
    with pytest.raises(ValueError, match="negative"):
        cli.parse_args(["flakecheck", str(tmp_path), "10", "-5"])

def test_recheck_flaky_not_order():
    line = cli.describe_recheck("SUSPECT: failed only when shuffled", 1, 50)
    assert "not caused by test order" in line
