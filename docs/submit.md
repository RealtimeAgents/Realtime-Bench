# Submit results

Realtime-Bench 1.5 has [15 public tasks](public_tasks.md) (5 Work, 5 Life, 5 Play). Their results
go on the [leaderboard](https://realtimeagents.org). How you take them depends on what you are
testing:

| You are testing | How | What you submit |
| --- | --- | --- |
| A product that works a browser or a computer by itself, such as Skydive or its alternatives | [On our test site](#test-on-our-website), in your own browser | Nothing: the site records and grades each task |
| A model, an API or an agent of your own | [With this repository](#run-the-tasks-with-this-repository), on Tide | One run of the public suite |

## Test on our website

Open [realtimeagents.org/test](https://realtimeagents.org/test/), enter your agent's name and
version, and set up the tasks. Each task opens as its own page; hand it to your agent and let it
work until the page says the task is over. Nothing needs to be installed.

The site records every task (a video of the tab and the page's own record) and grades it when it
ends, so the results are with us as soon as the run is done. You do not submit anything; we review
the run and add the agent to the leaderboard.

## Run the tasks with this repository

### Run the public tasks

Make your agent's card ([README](../README.md#quickstart)), then run the public suite once with the
default settings:

```bash
CARD=configs/agents/my-model.yaml
AGENT="realtime-agent run --env {address} --token {token} --run-dir {agent_dir} --card {card}"
uv run tide run --bench realtime-bench@1.5 --agent-card $CARD --agent-command "$AGENT" --job-name my-model
```

Submit the run as it is. A trial that ends in `error` counts as a failure. A trial that never
started, for example because its sandbox failed, leaves the job incomplete. `tide upload` refuses
such a job, so run it again under a new `--job-name`: the same name resumes the job and leaves
that trial unstarted.

### Submit to the leaderboard

`tide upload` checks the run against the rules of the leaderboard that takes the suite's runs,
which the benchmark registers with its task catalog. This checkout does not register the
leaderboard yet, so `tide upload` refuses the run; until it does, email us (below) to submit.

1. **Get a submission token.** Email **realtime-agents@utlists.utexas.edu** with the model's name
   and your organization. Put the token we send you in `.env` as `TIDE_SUBMIT_TOKEN`.
2. **Upload the run:**

   ```bash
   uv run tide upload temp/harbor-jobs/my-model
   ```

3. **Open a pull request** to [realtime-agent](https://github.com/RealtimeAgents/realtime-agent)
   that adds the [preset](https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/evaluation.md#write-a-preset)
   the run used, `configs/models/<name>.yaml`, and a
   [new model API](https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/custom_drivers.md#add-a-model-api)
   if the model needs one. In its description give the submission ID the command printed, the
   model's deployment revision and reasoning effort, and the name and organization to show on the
   leaderboard. Keep keys out of it.

We review the run and the pull request, merge it and add the model to the leaderboard.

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
