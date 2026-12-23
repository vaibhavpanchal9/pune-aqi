"""Tests for the one rule in conftest.py: where PYTEST_NO_SKIPS is set, a run in which a test was skipped fails.

    pytest tests/test_no_skips.py -v

Each of the first tests writes tiny test files into an empty folder, puts a copy of the repository's conftest.py
beside them, and runs pytest there in a process of its own, with the variable set or not. The last two read the
repository: CI sets the variable, and the database tests are the only ones that can be skipped.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

THREE_TESTS = '''
import pytest


def test_that_passes():
    assert True


@pytest.mark.skipif(True, reason="no database here")
def test_that_a_mark_skips():
    assert True


def test_that_skips_itself():
    pytest.skip("not today")
'''
ONE_TEST = "def test_that_passes():\n    assert True\n"
A_FILE_THAT_SKIPS_ITSELF = 'import pytest\n\npytest.skip("the whole file", allow_module_level=True)\n'


def run(folder, no_skips, *options, **files):
    """(exit code, what pytest printed) for the given test files in `folder`, with or without the variable."""
    shutil.copy(ROOT / "conftest.py", folder / "conftest.py")
    for name, body in files.items():
        (folder / f"{name}.py").write_text(body, encoding="utf-8")
    env = {name: value for name, value in os.environ.items() if name != "PYTEST_NO_SKIPS"}
    if no_skips:
        env["PYTEST_NO_SKIPS"] = "1"
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *options, str(folder)],
                          cwd=folder, env=env, capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout


def test_without_the_variable_skipped_tests_are_skipped_and_the_run_is_green(tmp_path):
    code, out = run(tmp_path, no_skips=False, test_three=THREE_TESTS)
    assert code == 0 and "1 passed, 2 skipped" in out


def test_with_the_variable_the_same_run_fails_and_says_why(tmp_path):
    code, out = run(tmp_path, no_skips=True, test_three=THREE_TESTS)
    assert code == 1 and "1 passed, 2 skipped" in out                    # counted as before, but the run is red
    assert "2 skipped, and PYTEST_NO_SKIPS is set: the run fails" in out


def test_with_the_variable_the_reasons_are_printed_when_asked_for_as_ci_does(tmp_path):
    code, out = run(tmp_path, True, "-rs", test_three=THREE_TESTS)
    assert code == 1 and "no database here" in out and "not today" in out


def test_with_the_variable_a_run_in_which_nothing_is_skipped_is_green(tmp_path):
    code, out = run(tmp_path, no_skips=True, test_one=ONE_TEST)
    assert code == 0 and "1 passed" in out and "failed" not in out


def test_a_whole_file_that_skips_itself_is_green_without_the_variable_and_red_with_it(tmp_path):
    code, out = run(tmp_path, no_skips=False, test_one=ONE_TEST, test_whole_file=A_FILE_THAT_SKIPS_ITSELF)
    assert code == 0 and "1 passed, 1 skipped" in out
    code, out = run(tmp_path, no_skips=True, test_one=ONE_TEST, test_whole_file=A_FILE_THAT_SKIPS_ITSELF)
    assert code == 1 and "1 skipped, and PYTEST_NO_SKIPS is set: the run fails" in out


def test_a_run_that_is_red_for_another_reason_keeps_its_own_exit_code(tmp_path):
    code, out = run(tmp_path, no_skips=True, test_bad="def test_that_fails():\n    assert False\n", test_three=THREE_TESTS)
    assert code == 1 and "1 failed, 1 passed, 2 skipped" in out


def test_ci_sets_the_variable_where_the_python_tests_run():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    tests_job = workflow[workflow.index("\n  tests:"):workflow.index("\n  image:")]
    assert 'PYTEST_NO_SKIPS: "1"' in tests_job and "TEST_DATABASE_URL:" in tests_job
    assert "python -m pytest" in tests_job


def test_the_database_tests_are_the_only_tests_that_can_be_skipped():
    """So on a laptop "48 skipped" means the database tests and nothing else, and in CI nothing may be skipped."""
    ways = re.compile(r"skipif\(|pytest\.skip\(|importorskip\(|mark\.skip\b|xfail")
    found = {path.name: len(ways.findall(path.read_text(encoding="utf-8")))
             for path in sorted((ROOT / "tests").glob("*.py")) if path.name != Path(__file__).name}
    assert {name: n for name, n in found.items() if n} == {"test_db_integration.py": 1}
