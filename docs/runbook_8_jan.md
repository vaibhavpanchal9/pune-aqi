# The report of 8 January 2027: what to type, step by step

This is for a day without any AI. You type every command yourself. Take about 30 minutes, and do not hurry.

The report compares Nigdi's live forecasts of 24 December to 6 January with OpenAQ's final values. It runs
**once**. What it is and why: `docs/decisions.md`, 2027-01-01. The script is `aqi/rule_l/rule_l.py`.

**Before you start**

- It is 8 January 2027 or a later day. Before that the script refuses.
- The Mac is online. Docker is not needed.
- Three things you never do: delete or change anything in `data/rule_l/`; type `git push --force`; type
  `git tag -f`.

A command stands in a grey box. Type it exactly, then press Enter. Under it stands what you should see.

## 1. Open the project

Open **Terminal** (press Cmd and Space, type `Terminal`, press Enter). Then:

```bash
cd "/Users/vaibhav/Desktop/Projects/ME/1.Pune air-quality forecasting service/pune-aqi"
source .venv/bin/activate
```

You should see: no message. The line you type on now starts with `(.venv)`.

```bash
git switch main
git pull
git status
```

You should see: `Already on 'main'` or `Switched to branch 'main'`; then `Already up to date.`; then
`nothing to commit, working tree clean`. If `git status` lists files, stop and read part 8 first.

## 2. The dry run

It changes nothing and works out no miss. You may start it as often as you like, on any day.

```bash
python -m aqi.rule_l.rule_l --dry-run
```

You should see: 20 lines that each start with `ok`, none that starts with `NO`, and as the last line:

```
EVERYTHING IS READY for the real run.
```

On a day before 8 January that line ends with `, apart from the day.` instead. That is right too.

One line says how many forecasts Nigdi's model has in the window, for example
`ok  Nigdi's model (v3) has 40 forecasts in the window, …`. **Write that number down.** You need it in
part 4. The dry run reads these forecasts exactly as the real run will, so it has tried that step already.

If a line starts with `NO`, the line under it says what to do. Part 8 says more. Do not go on before the
dry run ends with `EVERYTHING IS READY`.

## 3. The real run, once

```bash
python -m aqi.rule_l.rule_l --run
```

It should take less than a minute. Nobody has timed it: the real run runs once. You should see five steps,
`1 of 5` to `5 of 5`, then:

```
DONE. The report is written: results/rule_l.txt
   hours in the window:         336
   hours with a forecast:       (a number)
   counted hours:               (a number)
   the report gives:            averages        (or: counts and no average …)
   files that changed:          (the seven files of part 4)
Now go on in docs/runbook_8_jan.md, at the step after the run: check the result, then commit and push.
```

It prints no reading. If it says `STOPPED`, nothing in the repository was changed: go to part 8. If nothing
happens for five minutes, press Ctrl and C. It then says `STOPPED by Ctrl-C`, and nothing was changed.

## 4. Check the result yourself, before any commit

**a. Which files changed.**

```bash
git status --short
```

You should see exactly these seven lines, in any order, and nothing else:

```
 M CLAUDE.md
 M README.md
 M data/README.md
 M data/SHA256SUMS
 M docs/decisions.md
?? data/rule_l_forecasts_12236457.csv
?? results/rule_l.txt
```

No line may name `data/rule_l/`. That folder holds OpenAQ's values, and git must not see it.

**b. The counts must fit together.**

```bash
cat results/rule_l.txt
```

Read it, and check with a pencil:

- `hours in the window` is 336.
- `hours with a forecast of the model` is the number you wrote down in part 2.
- `counted hours` plus `hours with a forecast that do not count` gives `hours with a forecast`.
- In that same line, the three numbers in brackets add up to `hours with a forecast that do not count`.
- Under `by day`, the line `in all` shows `hours with a forecast` and then `counted hours`.
- Under the last table, the line `in all` shows 336 and then `hours with a forecast`.
- If `counted hours` is 24 or more, the file has a part `the averages` with an MAE. If it is fewer than
  24, the file says `no average` and holds no average at all. Both are right: the rule was fixed before.
- The file holds no single reading. It holds counts and averages only.

**c. The file of our forecasts has one line for each forecast, and a first line of names.**

```bash
wc -l data/rule_l_forecasts_12236457.csv
```

You should see: `hours with a forecast` plus 1.

**d. The frozen files.**

```bash
python -m aqi.frozen | grep -c "^ok"
python -m aqi.frozen | grep "^NOT"
```

You should see: `39` after the first command, and nothing after the second.

**e. The README and the log.**

```bash
git diff README.md
git diff CLAUDE.md
git diff docs/decisions.md
```

In the README you should see three changes and no more. Red lines with `The report has not been run yet`
and green lines with `The report was run on …` in their place. Red lines with `The order of what is left`
and green lines with `The report of 8 January 2027 is run` in their place. And `checks all 37.` became
`checks all 39.`. In `CLAUDE.md` you should see one change: the red lines of point 1, and green lines that
start with `1. The report of rule L is run`. In the log you should see green lines only, at the end: the new
entry, with today's date. Press `q` to leave a long diff.

These changes are there so that no sentence says any more that the report waits. About the tag they say
when it is set and where to see it. That is true before you set the tag and after it.

**f. The tests and the lint.**

```bash
python -m pytest -q tests/test_rule_l.py tests/test_readme.py tests/test_readme_tables.py tests/test_readme_figures.py tests/test_frozen.py tests/test_web.py tests/test_web_text.py
python -m pyflakes *.py aqi tests/*.py
```

The tests take about half a minute. The last line must say `92 passed`, and no `failed`. The second command
must print nothing. These are the tests that read the files the run changed. GitHub runs all tests after
the push. If you want all of them here too: `python -m pytest -q` takes one minute, or up to ten when
the Mac is busy, and must end with `548 passed, 49 skipped`.

If any of a to f does not fit: **do not commit.** Go to part 8, "A check in part 4 does not fit".

## 5. Commit and push

```bash
git add CLAUDE.md README.md data/README.md data/SHA256SUMS docs/decisions.md results/rule_l.txt data/rule_l_forecasts_12236457.csv
git status --short
```

You should see the same seven files, now with `M` or `A` in the first column, and no `??`.

```bash
git commit -m "the report of rule L is run: Nigdi's live forecasts of 24 December 2026 to 6 January 2027 against OpenAQ's final values. Run once, by hand. The result is in results/rule_l.txt and in the README, whatever the numbers say"
```

You should see: a line that starts with `[main` and ends with the message, then `7 files changed`.

**Look at the clock before you push.** The push starts the tests on GitHub, and they run for about three
minutes. They must not run across a full hour or a half hour. So do not push between minute 24 and 31,
or between minute 54 and 01. Wait, then:

```bash
git push origin main
```

You should see a line that ends with `main -> main`.

## 6. See that all is well

Open https://github.com/vaibhavpanchal9/pune-aqi/actions in the browser.

- The newest run of **ci** is for your commit. It is yellow for about three minutes, then green, with five
  green jobs. The last one, `deploy the page`, puts the same page up again: nothing on the page changes.
- If it is red, read part 8, "The run on GitHub is red". Do not set the tag.

Then look at:

- https://github.com/vaibhavpanchal9/pune-aqi : in the README, the part "Transport Nagar-Nigdi, since
  23 December 2026" now says `The report was run on …`.
- https://vaibhavpanchal9.github.io/pune-aqi/ : the page opens and shows both stations, as before.
- https://pune-aqi-api.onrender.com/status : it answers (the first time it can take a minute), and its
  `commit` starts with `2f5f93f`. So the API was not built again.
- At minute 31 the hourly job **ingest** runs. On the Actions page it must be green.

## 7. The tag v2.0

Only when the run of part 6 is green.

```bash
git tag -a v2.0 -m "v2.0: two stations live, the page as a React project, and the report of rule L after 14 live days"
git tag
```

You should see two lines: `v1.0` and `v2.0`.

```bash
git push origin v2.0
```

You should see a line that ends with `v2.0 -> v2.0`. Then https://github.com/vaibhavpanchal9/pune-aqi/tags
shows v2.0. A tag is set once. If git says that the tag already exists, stop: never use `-f`.

You are done. Not part of v2.0, and still to do on a later day: the repair of the early-saved hours and
the move of the 13 live files. Bring your resume and your study notes up to date. They are not in this
repository.

## 8. If a step fails

**What is always safe.** The dry run, as often as you like. The real run after a `STOPPED`: it refuses by
itself when it must not run. `git status`, `git diff`, `cat`. A second `git push` after a push that failed.

**What OpenAQ's answer is.** Once OpenAQ has answered, its values are saved in `data/rule_l/`, outside git.
A new try reads that file and does not ask OpenAQ again. So never delete or change that folder. If you
did, stop and keep everything as it is: the report then waits for a day with help.

**The dry run says `NO`.**

| The line says | Do this |
|---|---|
| the branch is main: NO | `git switch main`, then the dry run again |
| the files … have no change that is not committed: NO | `git status`. If you did not mean the change: `git restore` and the file's name |
| results/rule_l.txt is not there yet: NO | The report has been run already. Go to part 4 |
| the file .env has OPENAQ_KEY: NO | The key is missing in the file `.env`. Copy it from your OpenAQ account (explore.openaq.org) into `.env`, as the line `OPENAQ_KEY=` and the key. Do not make a new key |
| the database answers: NO | Is the Mac online? Wait two minutes and try again: the database sleeps when nobody asks |
| OpenAQ answers with this key: NO, with `401` | The key in `.env` is not the one of your OpenAQ account. Copy the key from your OpenAQ account (explore.openaq.org) into `.env`. Do not make a new key: the hourly job on GitHub uses the same one. If a new key is ever made, the secret `OPENAQ_KEY` in GitHub must be changed too, or the hourly job stops collecting. That is your own click in GitHub's settings (Settings, then Secrets and variables, then Actions) |
| OpenAQ answers with this key: NO, with `429` or `500` | OpenAQ is busy. Try again in an hour |
| Nigdi's forecasts in the window are as the run needs them: NO | Do not start the run. The table holds something the run was not built for: the report waits for a day with help |
| any other line: NO | The repository is not as the run needs it. Did `git pull` say `Already up to date.`? If it did, do not start the run: the report waits for a day with help |

**The real run says `STOPPED`.** Read the sentence after it. Nothing in the repository was changed: check
with `git status --short`, which shows nothing.

| It says | Do this |
|---|---|
| The report may run from 8 January 2027 | It is too early. Wait for the day |
| the report has been run already | It has. Go to part 4 |
| OpenAQ did not answer … Nothing was saved | Try again in ten minutes, as often as needed |
| the database did not answer | Is the Mac online? Wait two minutes, try again |
| a line of the dry run, and then `: NO.` | The same as in the table above |
| by Ctrl-C | You stopped it yourself. You may start it again |
| `data/rule_l/openaq_12236457.csv` is there without its note, or is not the file that was saved | Delete nothing. Leave everything as it is: the report waits for a day with help |
| an error nobody planned for | Type the command again with ` --details` at its end, and keep what it prints. You may try once more. If it stops the same way, leave everything as it is: the report waits for a day with help. Nothing is lost, and OpenAQ keeps its final values |

**`git status` lists files before you start, in part 1.** The run writes seven files: the seven of part 4 a. If
`CLAUDE.md`, `README.md`, `data/README.md`, `data/SHA256SUMS` or `docs/decisions.md` is listed and you did not mean the
change: `git restore` and the file's name. If `results/rule_l.txt` is listed, the report has been run
already: go to part 4. Any other file does not stop the run, but part 4 a will show it too: know what it is
before you go on.

**A check in part 4 does not fit.** Do not commit. Write down what does not fit. You can take the run back
in the repository, and only there:

```bash
git restore CLAUDE.md README.md data/README.md data/SHA256SUMS docs/decisions.md
rm results/rule_l.txt data/rule_l_forecasts_12236457.csv
git status --short
```

You should see nothing after the last command. Do not touch `data/rule_l/`. Then you may start the run
again: it reads OpenAQ's saved answer and gives the same numbers. If the same check fails twice, stop.

**A file whose name ends in `.unfinished`.** If `git status --short` shows one, the run was cut off while it
wrote, for example by a closed window. It is a half-written copy, and the real file beside it is as it was.
Delete it with `rm` and its name, then go on with "A check in part 4 does not fit".

**The push is refused.** If git says `fetch first` or `rejected`: type `git pull`, then `git push origin main`
again. If it asks for a name or a password, or does nothing for a minute: press Ctrl and C, and try again.

**The run on GitHub is red.** The live page and the API go on as before: a red run puts nothing live. Click
the run, then the red job, and read its last lines. If the red job is `tests (Python …)` and your push was
close to a full or half hour, click **Re-run failed jobs**, once. If it is red again, write down the name of
the test that failed, and do not set the tag. The report itself is pushed and stays.

**You typed the tag wrong and have not pushed it.** `git tag -d v2.0` takes it away on the Mac. Then type
the tag command again. After `git push origin v2.0` the tag stays where it is.
