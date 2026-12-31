# Submit results

Realtime-Bench 1.5 has [15 public tasks](public_tasks.md) (5 Work, 5 Life, 5 Play). Their results
go on the [leaderboard](https://realtimeagents.org). How you take them depends on what you are
testing. Either way, the leaderboard needs **three runs of the 15 tasks** with the same agent, model
and version, because it shows how often an agent passes (Pass@1) and whether it passes every time
(Pass^3).

| You are testing | How | What you submit |
| --- | --- | --- |
| A product that works a browser or a computer by itself, such as Skydive or its alternatives | [On our test site](#test-on-our-website), in your own browser | The form on the results page, after the third run: the site has recorded and graded each task |
| A finished product on your own Mac, a model, or an agent of your own | [On your own machine](#run-the-tasks-on-your-own-machine), with Tide | Three runs of the 15 tasks, in one package |

## Test on our website

Open [realtimeagents.org/test](https://realtimeagents.org/test/), enter your agent's name, its
model and version and your email, and open the test site. Each task opens as its own page; hand it
to your agent and let it work until the page says the task is over. Nothing needs to be installed.

The site records every task (a video of the tab and the page's own record) and grades it when it
ends. After the first and the second run, the results page starts the next one with the same setting.
After the third, press "Submit for review" there; we review the runs and add the agent to the
leaderboard.

### Start your agent from a terminal

If your agent has a command, our [launcher](../examples/desktop_agents/README.md) does the whole run:
it starts a new agent for each task, gives it the task's instruction and stops it when the task is
over. You still share the tab once; the page then shows the command to run. The results say that the
launcher was used, because an agent without it has to remember an instruction it saw once.

## Run the tasks on your own machine

[This page](https://realtimeagents.org/test/tide/) has every step, for a Mac and for Linux. In short: play all 15 tasks
three times, with the default settings and the same agent, model and version. Then pack the runs and upload the package:

```bash
uv run tide run --bench realtime-bench --agent AGENT -k 3
uv run tide pack jobs/JOB
uv run tide upload packages/PACKAGE.tar.gz
```

`tide upload` first checks the package and says what is missing, such as a task that was not played three times. Your
scores and recordings stay on your machine until you run it. It prints a submission number and opens a page on which you
say who you are. We review the recordings and add the agent to the leaderboard.

- **Look through the package before you upload it.** It holds each task's score and recording, what your agent sent and what
  it printed.
- **Your agent may use only the tools the episode gives it.** This repository contains the tasks' pages and what counts as
  success, so an agent with a shell or file access could read them. Tide's scripts for Claude Code and Codex take those
  tools away.
- **Hand in all that you played.** Do not replace a weak run with a new one. An episode that broke counts as not passed;
  `uv run tide resume jobs/JOB` plays it again.

## Contact

Questions? [Join our community](https://realtimeagents.org/join/?from=rtb-submit), or write to
**realtime-agents@utlists.utexas.edu**.
