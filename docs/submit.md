# Submit results

Realtime-Bench 1.5 has [15 public tasks](public_tasks.md) (5 Work, 5 Life, 5 Play). Their results
go on the [leaderboard](https://realtimeagents.org). How you take them depends on what you are
testing:

| You are testing | How | What you submit |
| --- | --- | --- |
| A product that works a browser or a computer by itself, such as Skydive or its alternatives | [On our test site](#test-on-our-website), in your own browser | The form on the results page, after the third run: the site has recorded and graded each task |
| A model, an API or an agent of your own | [With this repository](#run-the-tasks-with-this-repository), on Tide | Three runs of the 15 tasks, in one package |

Either way, the leaderboard needs **three runs of the 15 tasks** with the same agent, model and version, because it
shows how often an agent passes (Pass@1) and whether it passes every time (Pass^3).

## Test on our website

Open [realtimeagents.org/test](https://realtimeagents.org/test/), enter your agent's name and
version, and set up the tasks. Each task opens as its own page; hand it to your agent and let it
work until the page says the task is over. Nothing needs to be installed.

The site records every task (a video of the tab and the page's own record) and grades it when it
ends. After the first and the second run, the results page starts the next one with the same setting.
After the third, press "Submit for review" there; we review the runs and add the agent to the
leaderboard.

## Run the tasks with this repository

### Run the public tasks

Make your agent's card ([README](../README.md#quickstart)), then run the public suite three times with the
default settings:

```bash
uv run tide run --bench realtime-bench@1.5 --agent configs/agents/my-model.yaml -k 3 --job-name my-model
```

Submit the runs as they are. A trial that ends in `error` counts as a failure. A trial that never
started, for example because its sandbox failed, leaves the job incomplete, as `tide report` says.
`tide resume` plays what is missing.

### Submit to the leaderboard

1. **Upload the runs** in one package:

   ```bash
   uv run tide pack jobs/my-model
   uv run tide upload packages/PACKAGE.tar.gz
   ```

   Look through the package first: it holds the screen of every task and what the agent wrote down. `tide upload` says
   what is missing, such as a task that was not played three times, and opens a page on which you say who you are.
2. **Open a pull request** to [realtime-agent](https://github.com/RealtimeAgents/realtime-agent)
   that adds the [preset](https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/evaluation.md#write-a-preset)
   the runs used, `configs/models/<name>.yaml`, and a
   [new model API](https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/custom_drivers.md#add-a-model-api)
   if the model needs one. In its description give the model's deployment revision and reasoning
   effort, and the name and organization to show on the leaderboard. Keep keys out of it.

We review the runs and the pull request, merge it and add the model to the leaderboard.

#### External drivers

A run of an [external driver](https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/custom_drivers.md#use-an-external-driver)
(a driver kept in your own package) is accepted with the driver's source. Publish the package that
holds the driver, and give its repository URL pinned to the commit the run used, for example
`https://github.com/your-org/your-driver@1a2b3c4`.

The driver stays in its own package: the pull request adds only the preset that names it
(`endpoint.api: your_package.module:YourDriver`), with that URL in its description. We check out
that commit, compare it with the digest of the driver's files that the run's agent card recorded,
review the driver and add the result.

## Contact

Questions: **realtime-agents@utlists.utexas.edu**.
