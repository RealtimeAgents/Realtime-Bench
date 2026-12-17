# Submit results

Realtime-Bench 2.0 has [15 public tasks](public_tasks.md) (5 Work, 5 Life, 5 Play). You run them and
submit the results; they go on the [leaderboard](https://realtimeagents.org).

## Run the public tasks

Make your agent's card ([README](../README.md#quickstart)), then run the full public suite three
times with the default settings:

```bash
CARD=configs/agents/my-model.yaml
AGENT="realtime-agent run --env {address} --token {token} --run-dir {agent_dir} --card {card}"
for run in 1 2 3; do
  uv run tide run --suite public@2.0 --agent-card $CARD --agent-command "$AGENT" --job-name my-model-run$run
done
```

Submit all three runs as they are. A trial that ends in `error` counts as a failure. A trial
that never started, for example because its sandbox failed, leaves the job incomplete.
`tide upload` refuses such a job, so run it again under a new `--job-name`: the same name
resumes the job and leaves that trial unstarted. The leaderboard scores every task over the three
runs (pass^k and pass@k).

## Submit to the leaderboard

`tide upload` checks the runs against the rules of the leaderboard that takes the suite's runs,
which the benchmark registers with its task catalog. This checkout does not register the
leaderboard yet, so `tide upload` refuses the runs; until it does, email us (below) to submit.

1. **Get a submission token.** Email **realtime-agents@utlists.utexas.edu** with the model's name
   and your organization. Put the token we send you in `.env` as `TIDE_SUBMIT_TOKEN`.
2. **Upload the three runs:**

   ```bash
   uv run tide upload temp/harbor-jobs/my-model-run{1,2,3}
   ```

3. **Reply with the submission ID** the command prints, plus the model's `provider/model-id` or
   [preset](https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/evaluation.md#write-a-preset)
   YAML, its deployment revision and reasoning effort, and the name and organization to show on
   the leaderboard.

We review the runs and add the model to the leaderboard.

## Contact

Questions: **realtime-agents@utlists.utexas.edu**.
