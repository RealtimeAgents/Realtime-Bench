# Submit results

Realtime-Bench 1.5 has [15 public tasks](public_tasks.md) (5 Work, 5 Life, 5 Play). Their results
go on the [leaderboard](https://realtimeagents.org). How you take them depends on what you are
testing. Either way, the leaderboard needs **three runs of the 15 tasks** with the same agent, model
and version, because it shows how often an agent passes (Pass@1) and whether it passes every time
(Pass^3).

| You are testing | How | What you submit |
| --- | --- | --- |
| A product that works a browser or a computer by itself, such as Skydive or its alternatives | [On our test site](#test-on-our-website), in your own browser | The form on the results page, after the third run: the site has recorded and graded each task |
| An agent of your own, or a model in Claude Code or Codex | [On your own machine](#run-the-tasks-on-your-own-machine), with our package | Three runs of the 15 tasks |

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

1. **Install the package** and connect your agent ([README](../README.md#quickstart)).
2. **Run all 15 tasks three times**, with the default settings and the same agent, model and version:

   ```bash
   for run in 1 2 3; do
     uv run tide run -n 1 --job-name my-agent-$run --agent-card examples/my_agent.yaml \
       --agent-command "sh $PWD/my_agent.sh {address} {token}"
   done
   ```

   `my_agent.sh` stands for the command that starts your agent, and `my_agent.yaml` for its card: its
   name, version and models. For Claude Code and Codex, use their scripts and cards in `examples/`.
   Each run takes about an hour and a half.
3. **Pack the three runs:**

   ```bash
   tar czf my-agent.tar.gz --exclude=temp/apptainer --exclude=temp/harbor-suites --exclude=frames temp
   ```

   It holds each task's score and recording, what your agent sent and what it printed. Check that no
   key of yours is in it, also not in the command you gave to `--agent-command`.
4. **Email us** (below) your agent's name and version, the model it uses, and the name and
   organization to show on the leaderboard. We reply with where to send the file, review the runs and
   add the result.

Two rules:

- **Your agent may use only the tools the episode gives it.** The package contains the tasks' pages
  and what counts as success, so an agent with a shell or file access could read them. The scripts
  for Claude Code and Codex take those tools away.
- **Send all three runs as they are**, with every episode. Do not replace a weak run with a
  new one. An episode marked invalid does not count as a failure: something on the way broke. Tell us
  which one, and we look into it.

## Contact

Questions: **realtime-agents@utlists.utexas.edu**.
