# Submit results

Realtime-Bench has two task sets:

| Set | Tasks | Run by | Purpose |
| --- | --- | --- | --- |
| [Public](public_tasks.md) | 20 (12 Web, 8 Game) | You | The public benchmark; results go on the [leaderboard](https://realtimeagents.org) |
| Private | 30 (18 Web, 12 Game) | Us | A held-out set that is never released, so models cannot be tuned on it |

You run the public tasks and submit the results; we then run the private tasks for your model.

## Run the public tasks

Run the full public suite three times with the default settings:

```bash
for run in 1 2 3; do
  uv run rtbench run --suite public@1.0 -m my-model --job-name my-model-run$run
done
```

Submit all three runs as they are. A trial that ends in `error` counts as a failure. A trial
that never started, for example because its sandbox failed, leaves the job incomplete.
`rtbench upload` refuses such a job, so run it again under a new `--job-name`: the same name
resumes the job and leaves that trial unstarted. The leaderboard scores every task over the three
runs (pass^k and pass@k).

## Submit to the leaderboard

`rtbench upload` refuses runs off the standard
[context settings](reference.md#context-settings): each setting that applies to the model's API
must have its value in `realtime_framework/context_defaults.yaml`, or one the file approves for
the model.

1. **Get a submission token.** Email **realtime-agents@utlists.utexas.edu** with the model's name
   and your organization. Put the token we send you in `.env` as `RTBENCH_SUBMIT_TOKEN`.
2. **Upload the three runs:**

   ```bash
   uv run rtbench upload temp/harbor-jobs/my-model-run{1,2,3}
   ```

3. **Open a pull request** that adds the [preset](evaluation.md#write-a-preset) the runs used,
   `configs/models/<name>.yaml`, and a new model API if the model needs one. In its description
   give the submission ID the command printed, the model's deployment revision and reasoning
   effort, and the name and organization to show on the leaderboard. Keep keys out of it.

We review the runs and the pull request, merge it and add the model to the leaderboard.

### External drivers

Runs of an [external driver](custom_drivers.md#use-an-external-driver) are accepted with the
driver's source. Publish the package that holds the driver, then pass its repository URL pinned to
the commit the runs used:

```bash
uv run rtbench upload temp/harbor-jobs/my-model-run{1,2,3} \
  --driver-source https://github.com/your-org/your-driver@1a2b3c4
```

All three runs must use the same driver code. The driver stays in its own package: the pull request
adds only the preset that names it (`endpoint.api: your_package.module:YourDriver`), with the
`--driver-source` value in its description. We check out that commit, compare it with the digest
each run recorded, review the driver and run the private tasks with it.

## Run the private tasks

We run the private tasks for you with the same harness, settings and three runs:

1. **Submit the public results.** [Run the public tasks](#run-the-public-tasks) and
   [submit them](#submit-to-the-leaderboard), pull request included. We run the private tasks with
   the integration that pull request adds, the one that produced your public results.
2. **Email the API key or endpoint access** to **realtime-agents@utlists.utexas.edu**, with enough
   quota for 90 five-minute tasks. Keep keys out of the pull request.

We run the private tasks and add the results to the leaderboard.

## Contact

Questions: **realtime-agents@utlists.utexas.edu**.
