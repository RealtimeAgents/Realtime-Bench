# Contributing to Realtime-Bench

Thanks for your interest in contributing. This guide walks you through creating, testing, and
submitting a task. This repository holds the tasks. The harness that runs them comes in the
[package](README.md#quickstart).

**How to contribute a task:**

1. **Calibrate:** read the [task guidelines](#task-guidelines) and the [public tasks](docs/public_tasks.md).
2. **Propose:** share the idea with us before building it ([propose your task](#propose-your-task)).
3. **Create:** [build](#create-your-task) the task with Tide, including any simulated user.
4. **Validate:** [three checks](#validate-your-task): a frontier model fails it, the review bot approves it, Skydive fails it three times.
5. **Submit:** [`tide submit`](#submit-your-task) opens the pull request.

## Table of contents

- [Task guidelines](#task-guidelines)
- [Propose your task](#propose-your-task)
- [Create your task](#create-your-task)
- [Validate your task](#validate-your-task)
- [Submit your task](#submit-your-task)
- [What to expect after submitting](#what-to-expect-after-submitting)
- [Into the released bench](#into-the-released-bench)
- [Other contributions](#other-contributions)
- [Contact](#contact)

## Task guidelines

A Realtime-Bench task is a Web app or browser game whose world keeps changing while the agent
reasons. Success depends on both the action and when it arrives.

### Requirements

Every task must meet all three:

1. **RT-Perceive:** Relevant visible state changes after the initial observation; stale
   positions, board state, threats, resources, or opportunities can cause a mistake.
2. **RT-Deliberate:** the task must test the model's reasoning, not reaction speed alone, and
   whether it can control how long it reasons to fit the time available: thinking too long lets
   the world move on, thinking too little leads to poor decisions.
3. **RT-Act:** action usefulness changes with its execution time. Waiting, moving,
   defending, attacking, switching, or committing has different consequences as play evolves.

### Quality

This is the whole standard: proposals and tasks are reviewed against it, by the automatic review as well
as by us. An **event** is something the world does without the agent causing it. A **window** runs from the
moment a decision becomes possible to the last moment acting on it still helps.

1. **A real need.** The task starts from something people really want, in the same situation and with the
   same urgency, not from what a product can do. In a game, the goal is the player's own, such as clearing
   the level.
   - Good: "Our flight was just cancelled. Rebook us on the earliest flight that still has two seats
     together, before other passengers take them."
   - Bad: "My manager checks the dashboard 11 seconds after the alert fires; star the alert before then."
     The person is invented to make a feature urgent.
2. **The world moves on its own.** Other people and systems change the situation on their own schedule, and
   nothing done before the event can stand in for what it brings. A countdown over a screen where nothing
   else changes does not count. The reason to wait is in what the user said or what the screen shows: no
   task punishes an agent for not foreseeing the future.
3. **Decisions in seconds.** Each decision usually gets a few seconds to a few tens of seconds, and no less
   than people with this need really have. Allow about 4 seconds for each click or typed field, 2 for a
   professional. Below about 2 seconds a task tests reflexes. An episode normally lasts at most 5 minutes.
4. **Something to think about at the moment.** There is a real wrong choice when the moment comes: an event
   that does not meet the condition, something that looks right but is not, a value that has changed.
   - Good: book the first table for four that frees up, while a table for two frees up first.
   - Bad: the first table to free up always seats four, so reacting on sight passes.
5. **Honest windows.** Both sides cost the user something real. Too early gives up something they still
   need; too late loses something that really happens then: a courier leaves, someone takes the last seat.
   A deadline that the user can know is shown ("check-in closes at 14:20"). What other people will do is a
   risk with no time given ("before someone else books it").
6. **Realistic difficulty.** What makes it hard are complications that people with this need really meet: an
   order only partly filled, a price that changes while a form is open, two records that look alike. No
   puzzles, misleading wording or piled-up exceptions.
7. **Time is what makes it hard.** With every event already on the page, a capable agent should pass the
   same task. If it is hard there too, it tests the workflow and not time.
8. **Feasible and fair.** The right person could do it: anybody for an everyday task, a professional for a
   professional one. Everything needed can be seen on the screen, and nothing, such as a page title or a
   URL, gives the answer away. Only a mistake that is final in the real product ends the task.
9. **A natural instruction.** `instruction.md` is the message the user would send a capable colleague, with
   one reading. It states everything that is scored and nothing that is not. It does not announce the
   events that will test the agent, or explain the strategy.
10. **Judged by the outcome.** The result is read from how the world ends up, not from how it was done. It
    passes every outcome the user would accept and no other.

A task also needs:

- content that depends on the task seed, so it cannot be memorized, and is reproducible for a given seed;
- no shortcut through browser chrome, URL changes or reading hidden state, and none through doing nothing,
  acting at once on the first screen, or waiting for everything and then acting;
- not to be a duplicate: one of the [public tasks](docs/public_tasks.md) or the other
  [proposals](https://github.com/RealtimeAgents/Realtime-Bench/discussions/categories/task-proposals) with
  the same need, the same change and the same decision. Being similar to one is fine.

### Domain and subdomain

Every proposal and every new task names one domain and one subdomain from this table.

| Domain | The user is | Subdomains |
| --- | --- | --- |
| Work | doing a job, paid or not | IT operations; Public safety; Healthcare; Transport and aviation; Logistics and shipping; Commerce; Hospitality and food service; Media and live production; Community moderation; Professional finance |
| Life | looking after their own affairs | Travel; Outdoors; Home and security; Education; Shopping and tickets; Personal finance; Food and dining; Personal health |
| Play | playing an open-source game | Puzzle; Arcade and action; Board and card; Strategy and simulation; Racing and sports; Typing and words |

Go by what the user is doing, not by the product: buying shares for oneself is Life, Personal finance;
buying them for a client is Work, Professional finance. If two subdomains fit, take the one closest to
what the user has to decide. If none fits, write `Other: ` and a name of your own.

You choose, we check, and the maintainers settle it when the task is merged. A wrong choice never
counts against a task.

### Games

Games must come from sources whose license allows redistribution. Record the upstream URL,
revision, local changes and license in the task package.

## Propose your task

Before investing time in building a task, [propose it in Discussions](https://github.com/RealtimeAgents/Realtime-Bench/discussions/new?category=task-proposals).
The form asks for its [domain and subdomain](#domain-and-subdomain), the scenario, what changes during
the episode, what makes it hard, and how success is judged.

Still a rough idea? [Join our community](https://realtimeagents.org/join/?from=rtb-contributing) and talk it through with us first.

## Create your task

Build it as a [task folder](https://realtimeagents.github.io/tide/write_a_task.html) of
[Tide](https://github.com/RealtimeAgents/tide), the harness that runs it. A user who interrupts or answers questions is
part of the task: you build that simulated user too, and it has to work before you go on.

## Validate your task

A task has to pass three checks, in this order:

1. **A frontier model fails it.** Run the strongest turn-based model, at present GPT-6.3-Astra.
2. **The review bot approves it.** `tide review` reads the task and the failed run, and says what to change.
3. **Skydive fails it three times.**

[Contribute a task](https://realtimeagents.github.io/tide/contribute_a_task.html) has the command for each.

## Submit your task

`tide submit` checks that all is there and opens the pull request from your fork. It puts the task into
`contributions/<task-id>/` and writes the description: domain, subdomain, proposal, runs and review. The recordings go to the
maintainers alone. [How to submit](https://realtimeagents.github.io/tide/contribute_a_task.html#5-submit-it)

## What to expect after submitting

1. CI checks run on every push.
2. A maintainer reviews the task, plays it, and approves or requests changes. After a change, submit it again: it goes into
   the same pull request.
3. A maintainer merges it, and takes it into the bench with a release.

## Into the released bench

For maintainers: how a merged task from `contributions/` comes into the installed packages. The suite version and the hash
locks change with the release.

### Development environment setup

You need Linux on x86-64, with [what the tasks run in](README.md#quickstart).

1. Fork [Realtime-Bench](https://github.com/RealtimeAgents/Realtime-Bench) and clone your fork.
2. In it, run `uv sync` and then `uv run tide setup --env linux`, which builds the images of the tasks.
   `uv run tide suites` lists what is installed. Run all `uv` commands from this directory.

After you add or change a Web task, run `uv run tide setup --env linux` again: it rebuilds the web tasks' image,
which holds the tasks.

### Create the package

#### 1. Create a task directory

```bash
cp -r realtime_tasks/web/<similar-task> realtime_tasks/web/<task-id>   # or realtime_tasks/game/
```

Starting from a similar task is the quickest way to get a working skeleton. A task is a
[Harbor task](https://github.com/harbor-framework/harbor) directory:

```text
realtime_tasks/<web|game>/<task-id>/
├── instruction.md       # the model's goal
├── task.toml            # Harbor sections + [metadata] + [metadata.tide]
├── environment/         # your Web app or game
└── tests/
    ├── evaluation.py    # success criterion
    └── test.sh          # Harbor verifier entry point (keep as copied)
```

#### 2. task.toml

Keep the copied `[agent]`, `[verifier]` and `[environment]` sections. In `[metadata]`, set
`task_id` to the directory name and write a one-paragraph `description` for reviewers.

`[metadata.tide]` is what the harness reads of the task (`uv run python -m tide.tasks.task_format`
prints its schema):

- `adapter`: `realtime` for a Web task (`realtime_tasks/web/adapter.py`), `game` for a game
  (`realtime_tasks/game/adapter.py`);
- `category`: `realtime` or `browser_game`;
- `keys`: a game's controls, `[]` for the mouse alone; a Web task leaves it out and takes any key;
- `observations`: only if the page structure would give away what the agent must read from the
  pixels, `["screenshot"]`;
- `[metadata.tide.browser_game]`: a game's `score_field`, `target`, `http_port` (8940 + `idx`),
  `dbg_port` (9240 + `idx`) and `deferred_start`;
- `[metadata.tide.interactables]`: rules naming the page's controls and canvas targets, where the
  generic scan does not find them.

The adapter and the harness report any missing or invalid field when the suite loads.

#### 3. instruction.md

The model's only prompt: the goal, the deadline and any irreversible step. Write it yourself and
include all the information the model needs and nothing more.

#### 4. Environment

Build `environment/` however suits your task. Keep task-specific code inside the task directory
rather than in shared sources, and draw every content-affecting random value from the task seed.

#### 5. tests/evaluation.py

The success criterion, evaluated on the task state frozen when the episode ends.

#### 6. List the task

Add it to `realtime_tasks/sets/public.yaml`, updating the counts, and to [docs/public_tasks.md](docs/public_tasks.md).

### Test the package

1. **Preview** it in a browser and play it yourself: check reset, live updates, deadlines,
   terminal conditions, and that doing nothing fails.

   ```bash
   uv run python -m realtime_tasks.preview   # open http://127.0.0.1:18080/
   ```

2. **Try another seed** (`uv run python -m realtime_tasks.preview --seed 123`) and check that
   the content changes.
3. **Run the example agent**, which only looks at the screen and costs nothing: the task should
   end unsolved without a setup or verifier error.

   ```bash
   uv run tide run --bench realtime-bench --task <task-id> --agent examples/waiting_agent
   ```

4. **Run a strong model**, for example in Claude Code, with a checkout of
   [Tide](https://github.com/RealtimeAgents/tide) beside this one, and read its trajectory in the viewer:

   ```bash
   uv run tide run --bench realtime-bench --task <task-id> --agent ../tide/examples/claude_code.yaml --model MODEL
   uv run tide view jobs --port 18081
   ```

## Other contributions

- **The harness** (sandbox, runner, clock, records) does not take pull requests yet. Please
  [open an issue](#contact) for a problem with it.
- **The task adapters** (`realtime_tasks/*/adapter.py`) and the Web tasks' server
  (`realtime_tasks/web/app.py`, `engines/`, `static/`, `image/`) live here. Keep pull requests
  focused, describe how you validated them, and say so explicitly if they change task objectives,
  timing or scoring.

## Contact

Open an issue in [RealtimeAgents/Realtime-Bench](https://github.com/RealtimeAgents/Realtime-Bench/issues)
or email **realtime-agents@utlists.utexas.edu**. For questions and discussion,
[join our community](https://realtimeagents.org/join/?from=rtb-contributing).
