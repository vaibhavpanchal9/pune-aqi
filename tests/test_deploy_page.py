"""Tests that the page can be deployed only by CI, only from main, and only after every other job has passed.

    pytest tests/test_deploy_page.py -v

The deploy is the last job of .github/workflows/ci.yml. It cannot be tried before the switch, so these tests
read the workflow file and hold Vaibhav's two rules of 25 December 2026 (docs/decisions.md, 2026-12-25 (4)):

  1. The page is deployed only if every test of CI passed on that same commit. The Python tests too.
  2. Only GitHub's own actions, with their versions named, and no more rights than Pages needs.

And his third, of the same day ((5) there): on main a newer run never cancels a run that is going.

The file is read as text: the repository has no YAML reader, and none is added for this.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
ON_MAIN = "if: success() && github.ref == 'refs/heads/main'"     # only after what came before has passed, and on main alone


def code(name):
    """A workflow file without its comments."""
    lines = (WORKFLOWS / name).read_text(encoding="utf-8").splitlines()
    return "\n".join(re.sub(r"(^|\s)#.*$", "", line).rstrip() for line in lines if not line.lstrip().startswith("#")) + "\n"


def jobs(name="ci.yml"):
    """The jobs of a workflow in their order, each with the text of its block."""
    text = code(name)
    body = text[text.index("\njobs:\n") + len("\njobs:\n"):]
    starts = [(found.group(1), found.start()) for found in re.finditer(r"^  ([\w-]+):$", body, re.M)]
    ends = [at for _, at in starts[1:]] + [len(body)]
    return {job: body[at:end] for (job, at), end in zip(starts, ends)}


def rights(block):
    """The rights a job asks for: the lines under its `permissions:`."""
    lines = block.splitlines()
    found = []
    for line in lines[lines.index("    permissions:") + 1:]:
        if not line.startswith("      "):
            break
        found.append(tuple(line.strip().split(": ")))
    return found


# ------------------------------------------------------------------ rule 1: only after every test, on the same commit
def test_the_deploy_job_needs_every_other_job_of_ci():
    """GitHub skips a job when a job it needs has failed or was skipped. So this list is the whole guard."""
    all_jobs = jobs()
    assert list(all_jobs) == ["tests", "image", "web", "deploy"]
    needs = re.search(r"^    needs: \[([\w, -]+)\]$", all_jobs["deploy"], re.M).group(1).split(", ")
    assert sorted(needs) == sorted(job for job in all_jobs if job != "deploy")


def test_nothing_in_ci_lets_a_job_go_on_or_count_as_passed_after_a_failure():
    text = code("ci.yml")
    assert [word for word in ("always()", "failure()", "cancelled()", "continue-on-error") if word in text] == []
    # The deploy job's one condition says it in full: the jobs it needs have passed, and the branch is main.
    # No other job has a condition, so none can be left out.
    conditions = {job: re.findall(r"^    if: (.+)$", block, re.M) for job, block in jobs().items()}
    assert conditions == {"tests": [], "image": [], "web": [], "deploy": ["success() && github.ref == 'refs/heads/main'"]}


def test_the_jobs_it_needs_run_every_test_and_the_build_is_kept_only_after_its_checks():
    all_jobs = jobs()
    # the Python tests on both versions, with the database, and none of them may be skipped (tests/test_no_skips.py)
    assert 'PYTEST_NO_SKIPS: "1"' in all_jobs["tests"] and "run: python -m pytest" in all_jobs["tests"]
    assert 'python-version: ["3.12", "3.14"]' in all_jobs["tests"] and "image: postgres:16-alpine" in all_jobs["tests"]
    assert "run: docker build" in all_jobs["image"]                    # the API's tests run inside that build
    # the frontend: its five checks in order, and only then is the build kept
    web = all_jobs["web"]
    steps = ["npm run lint", "npm run typecheck", "npm test", "npm run build", "npm run size", "actions/upload-pages-artifact@"]
    assert [web.count(step) for step in steps] == [1] * 6
    assert [web.index(step) for step in steps] == sorted(web.index(step) for step in steps)


def test_the_page_is_deployed_from_main_alone_and_it_is_the_build_that_ci_checked():
    all_jobs = jobs()
    deploy, web = all_jobs["deploy"], all_jobs["web"]
    assert f"    {ON_MAIN}\n" in deploy
    keep = web[web.index("      - name: keep the checked build for the deploy"):]
    assert keep.split("\n")[1:5] == [f"        {ON_MAIN}", "        uses: actions/upload-pages-artifact@v5", "        with:",
                                    "          path: web/dist"]
    assert keep.split("\n")[5:] == ["", ""], "the step that keeps the build is the last step of the web job"
    # One run is one commit. The deploy job takes the build that its own run kept: it checks out nothing,
    # runs no command and builds nothing.
    assert deploy[deploy.index("    steps:"):].split() == ["steps:", "-", "id:", "deployment", "uses:", "actions/deploy-pages@v5"]
    assert "run:" not in deploy and "checkout" not in deploy
    assert "    environment:\n      name: github-pages\n" in deploy


def test_on_main_a_newer_run_waits_and_never_cancels_a_run_that_is_going():
    """A run that is cancelled could be in the middle of its deploy. So on main nothing is cancelled: the newer
    run waits. On a pull request, where nothing is deployed, a newer run still cancels the older one."""
    text = code("ci.yml")
    top = text[:text.index("\njobs:\n") + 1]
    assert ("\nconcurrency:\n  group: ci-${{ github.ref }}\n"
            "  cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}\n\n") in top
    # It is the only rule of this kind: no job has one of its own, and no run is cancelled by any other line.
    assert [text.count(word) for word in ("concurrency:", "cancel-in-progress", "queue:")] == [1, 1, 0]
    # The branch that is never cancelled is the branch that is deployed.
    assert "github.ref == 'refs/heads/main'" in ON_MAIN


# ------------------------------------------------------------------ rule 2: GitHub's own actions, and no more rights than Pages needs
def test_only_the_deploy_job_may_write_and_only_what_pages_needs():
    text = code("ci.yml")
    # for every job, unless it says otherwise: read the repository, and nothing else
    assert "\npermissions:\n  contents: read\n\n" in text[:text.index("\njobs:\n") + 1]
    asking = {job: rights(block) for job, block in jobs().items() if "permissions:" in block}
    assert asking == {"deploy": [("pages", "write"), ("id-token", "write")]}
    assert text.count("write") == 2


def test_every_action_is_githubs_own_and_names_its_version():
    used = {path.name: re.findall(r"uses: (\S+)", code(path.name)) for path in sorted(WORKFLOWS.glob("*.yml"))}
    assert sorted(used) == ["ci.yml", "ingest.yml"]
    for name, actions in used.items():
        assert actions and [action for action in actions if not re.fullmatch(r"actions/[a-z-]+@v\d+(\.\d+\.\d+)?", action)] == [], name
    assert sorted(set(used["ci.yml"])) == ["actions/checkout@v5", "actions/deploy-pages@v5", "actions/setup-node@v7",
                                            "actions/setup-python@v6", "actions/upload-pages-artifact@v5"]


def test_no_other_workflow_can_deploy_the_page():
    others = [path.name for path in WORKFLOWS.glob("*.yml") if path.name != "ci.yml"]
    assert others == ["ingest.yml"]
    for name in others:
        text = code(name)
        assert [word for word in ("pages", "id-token", "write") if word in text] == [], name
