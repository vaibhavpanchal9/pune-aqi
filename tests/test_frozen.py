"""Tests for the fingerprint check that every rule script asks first. Small files in an empty folder.

    pytest tests/test_frozen.py -v
"""

import pytest

from aqi import frozen


@pytest.fixture
def repo(monkeypatch, tmp_path):
    """An empty repository: data/, a log, and one frozen file whose sha256 is in the log."""
    root = tmp_path.resolve()
    (root / "data").mkdir()
    (root / "docs").mkdir()
    monkeypatch.setattr(frozen, "ROOT", root)
    monkeypatch.setattr(frozen, "LIST", root / "data" / "SHA256SUMS")
    monkeypatch.setattr(frozen, "LOG", root / "docs" / "decisions.md")
    frozen.LOG.write_text("# Decisions\n")
    return root


def freeze(path, text, in_log=True):
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    sha = frozen.add([path])[frozen.name_of(path)]
    if in_log:
        frozen.LOG.write_text(frozen.LOG.read_text() + f"`{sha}`\n")
    return path, sha


def test_a_frozen_file_passes_and_gives_its_sha256(repo):
    path, sha = freeze(repo / "data" / "a.csv", "1,2\n")
    assert frozen.check(path) == sha and len(sha) == 64


def test_one_changed_character_stops_the_work(repo):
    path, _ = freeze(repo / "data" / "a.csv", "1,2\n")
    path.write_text("1,3\n")
    with pytest.raises(frozen.NotFrozen, match="not the frozen file"):
        frozen.check(path)


def test_a_sha256_that_is_not_in_the_log_stops_the_work(repo):
    path, _ = freeze(repo / "data" / "a.csv", "1,2\n", in_log=False)
    with pytest.raises(frozen.NotFrozen, match="not in docs/decisions.md"):
        frozen.check(path)


def test_a_file_that_was_never_frozen_or_is_gone_stops_the_work(repo):
    (repo / "data" / "b.csv").write_text("1\n")
    with pytest.raises(frozen.NotFrozen, match="not in the list"):
        frozen.check(repo / "data" / "b.csv")
    path, _ = freeze(repo / "data" / "a.csv", "1,2\n")
    path.unlink()
    with pytest.raises(frozen.NotFrozen, match="not there"):
        frozen.check(path)


def test_two_frozen_files_that_were_swapped_are_noticed(repo):
    a, _ = freeze(repo / "data" / "a.csv", "1\n")
    b, _ = freeze(repo / "data" / "b.csv", "2\n")
    a.write_text("2\n")                                       # its sha256 is in the log, but as another file's
    with pytest.raises(frozen.NotFrozen, match="a.csv is not the frozen file"):
        frozen.check(a)


def test_a_frozen_file_cannot_be_frozen_again_with_other_content(repo):
    path, sha = freeze(repo / "data" / "a.csv", "1,2\n")
    path.write_text("1,3\n")
    with pytest.raises(frozen.NotFrozen, match="already"):
        frozen.add([path])
    assert frozen.read_list(frozen.LIST) == {"data/a.csv": sha}


@pytest.fixture
def folder(repo):
    """Two snapshots with a list of their own, and the list's sha256 in the log."""
    f = repo / "data" / "snapshots"
    f.mkdir()
    for n in "12":
        (f / f"{n}.json").write_text(n)
    (sha,) = frozen.add_folder(f).values()
    frozen.LOG.write_text(f"`{sha}`\n")
    return f


def test_a_folder_passes_when_every_file_is_the_listed_one(folder):
    assert len(frozen.check_folder(folder)) == 64


@pytest.mark.parametrize("change, words", [
    (lambda f: (f / "1.json").write_text("9"), "not the frozen file"),
    (lambda f: (f / "1.json").unlink(), "not there"),
    (lambda f: (f / "3.json").write_text("3"), "not in the list"),
    (lambda f: (f / "SHA256SUMS").write_text(""), "not the frozen file"),
])
def test_a_folder_stops_when_a_file_changed_went_or_came(folder, change, words):
    change(folder)
    with pytest.raises(frozen.NotFrozen, match=words):
        frozen.check_folder(folder)


def test_the_command_checks_everything_and_says_which_file_is_wrong(folder, repo, capsys):
    path, _ = freeze(repo / "data" / "a.csv", "1,2\n")
    assert frozen.main([]) == 0
    path.write_text("1,3\n")
    assert frozen.main([]) == 1
    shown = capsys.readouterr().out
    assert "NOT  data/a.csv" in shown and "ok   data/snapshots/SHA256SUMS" in shown


# ------------------------------------------------------------------ the real list (both files are in git)
def test_data_readme_has_a_row_for_every_frozen_file_with_its_full_sha256():
    """The README says data/README.md lists the measurement files with their fingerprints: every line of the real
    data/SHA256SUMS needs a table row in data/README.md that names the file and its full sha256."""
    readme = (frozen.ROOT / "data" / "README.md").read_text(encoding="utf-8")
    rows = [line for line in readme.splitlines() if line.startswith("|")]
    missing = [name for name, sha in frozen.read_list(frozen.LIST).items()
               if not any(f"`{name.removeprefix('data/')}`" in row and f"`{sha}`" in row for row in rows)]
    assert missing == []
