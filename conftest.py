"""Settings for every test of the repository.

That this file is here also puts the repository's folder on Python's path, so a test can say `import forecast`.

One rule lives here. Where PYTEST_NO_SKIPS is set, a run in which any test was skipped fails. CI sets it. The
database tests are skipped on a laptop that has no local Postgres; in CI they must run, and with this rule the
job turns red if they, or any other test, are skipped there. Until December 2026 the coverage floor was meant
to show that. It no longer does (docs/testing.md; docs/decisions.md, 2026-12-24 (2)).
"""

import os


def skipped_where_nothing_may_be(reporter):
    """How many tests were skipped, if PYTEST_NO_SKIPS is set; otherwise 0. An expected failure is not a skip."""
    if not reporter or not os.getenv("PYTEST_NO_SKIPS"):
        return 0
    return len(reporter.stats.get("skipped", []))


def pytest_sessionfinish(session, exitstatus):
    """At the end of a run that was green so far: red, if a test was skipped where none may be."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if exitstatus == 0 and skipped_where_nothing_may_be(reporter):
        session.exitstatus = 1


def pytest_terminal_summary(terminalreporter):
    """One line that says why such a run is red."""
    skipped = skipped_where_nothing_may_be(terminalreporter)
    if skipped:
        terminalreporter.write_sep("=", f"{skipped} skipped, and PYTEST_NO_SKIPS is set: the run fails", red=True, bold=True)
