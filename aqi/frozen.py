"""Is a file still exactly the one that was frozen? Every script that decides a rule asks this first.

    python -m aqi.frozen                        # check every file in data/SHA256SUMS
    python -m aqi.frozen --add FILE ...         # freeze files: write their sha256 into data/SHA256SUMS
    python -m aqi.frozen --add-folder FOLDER    # freeze all .json files of a folder with a list of its own

The order is fixed (docs/decisions.md, 2026-12-18 (5)): the full sha256 goes into the decisions log, then
commit and push, then the rule runs. So check() wants three things: the file is in the list, its sha256 is the
one in the list, and that sha256 is written in docs/decisions.md. If one is missing, it stops.

A folder with many files (the weather snapshots) has its own SHA256SUMS. Then the sha256 of that list is in
the log, and every file must be in the list. The lists have the usual format, so this works without Python:

    shasum -a 256 -c data/SHA256SUMS        # from the repository's folder; names the files you do not have
"""

import argparse
import sys
from pathlib import Path

from aqi.paths import ROOT
from weather import fingerprint

LIST = ROOT / "data" / "SHA256SUMS"
LOG = ROOT / "docs" / "decisions.md"


class NotFrozen(Exception):
    """A file is not, or is no longer, the one in the log. The work stops here."""


def name_of(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def read_list(path):
    """{name: sha256} from a list in the format of shasum."""
    if not path.exists():
        return {}
    lines = [line.split(maxsplit=1) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {name: sha for sha, name in lines}


def compare(path, wanted):
    name = name_of(path)
    if wanted is None:
        raise NotFrozen(f"{name} is not in the list of frozen files")
    if not Path(path).exists():
        raise NotFrozen(f"{name} is not there")
    if fingerprint(path) != wanted:
        raise NotFrozen(f"{name} is not the frozen file: its sha256 is {fingerprint(path)}, the list says {wanted}")


def check(path):
    """Stop unless `path` is the frozen file and its sha256 is in the decisions log. Returns the sha256."""
    wanted = read_list(LIST).get(name_of(path))
    compare(path, wanted)
    if wanted not in LOG.read_text(encoding="utf-8"):
        raise NotFrozen(f"the sha256 of {name_of(path)} is not in docs/decisions.md yet")
    return wanted


def check_folder(folder):
    """The same for a folder with its own list: the list is in the log, and the .json files are the listed ones."""
    sums = Path(folder) / "SHA256SUMS"
    sha = check(sums)
    listed = read_list(sums)
    extra = {name_of(p) for p in Path(folder).glob("*.json")} - set(listed)
    if extra:
        raise NotFrozen(f"not in the list of {name_of(folder)}: {', '.join(sorted(extra))}")
    for name, wanted in listed.items():
        compare(ROOT / name, wanted)
    return sha


def add(paths):
    """Write files into the list. A file that is already there with another sha256 is refused."""
    listed = read_list(LIST)
    new = {name_of(p): fingerprint(p) for p in paths}
    for name, sha in new.items():
        if listed.get(name, sha) != sha:
            raise NotFrozen(f"{name} is frozen already, with another sha256. A frozen file does not change")
    listed.update(new)
    LIST.write_text("".join(f"{sha}  {name}\n" for name, sha in sorted(listed.items())), encoding="utf-8")
    return new


def add_folder(folder):
    """A list for all .json files of the folder, written once, and the list itself frozen like a file."""
    files = sorted(Path(folder).glob("*.json"))
    if not files:
        raise NotFrozen(f"there are no .json files in {folder}")
    sums = Path(folder) / "SHA256SUMS"
    with sums.open("x", encoding="utf-8") as f:
        f.writelines(f"{fingerprint(p)}  {name_of(p)}\n" for p in files)
    return add([sums])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check or extend the list of frozen files.")
    step = parser.add_mutually_exclusive_group()
    step.add_argument("--add", nargs="+", metavar="FILE")
    step.add_argument("--add-folder", metavar="FOLDER")
    args = parser.parse_args(argv)
    try:
        if args.add or args.add_folder:
            for name, sha in (add(args.add) if args.add else add_folder(args.add_folder)).items():
                print(f"{sha}  {name}")
            print("Now write each full sha256 into docs/decisions.md, commit and push, before the rule runs.")
            return 0
    except NotFrozen as problem:
        print(problem)
        return 1
    bad = 0
    for name in read_list(LIST):
        try:
            path = ROOT / name
            check_folder(path.parent) if path.name == "SHA256SUMS" else check(path)
            print(f"ok   {name}")
        except NotFrozen as problem:
            bad += 1
            print(f"NOT  {problem}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
