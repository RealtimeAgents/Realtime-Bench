# Realtime-Bench

[![Project Page](https://img.shields.io/badge/Project_Page-000000?style=for-the-badge&logo=googlechrome&logoColor=white)](https://realtimeagents.org/) [![Paper](https://img.shields.io/badge/arXiv-2610.22155-b31b1b?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/abs/2610.22155)

Realtime-Bench, a benchmark for evaluating the end-to-end performance of deployed agents on
time-sensitive, interactive tasks. Each task places a user request in an evolving application
environment. To succeed, the agent must reason about the current state and act while it can still
achieve the requested outcome.

Version 1.5 is a growing benchmark. Its first release comprises [15 tasks](docs/public_tasks.md),
5 each in work, life, and play, across 13 domains such as air traffic control, IT operations, home
security, personal finance, and falling-block puzzles. Its design follows three criteria:

1. Faithful environments. Each environment reproduces real-world interfaces and interactions.
2. Real user needs. Each task reflects a goal that arises in real use of the underlying application.
3. Timing-dependent success. The same action can succeed or fail depending on when it takes effect.

### Versions

`main` is version 1.5; each release has a tag (`v1.5.0`). Version 1.0, with its own harness
(`realtime_framework/`), is on the branch [`v1.0`](https://github.com/RealtimeAgents/Realtime-Bench/tree/v1.0)
and the tag `rtbench-v1.0`. Version 1.5 was first published in a repository of its own,
RealtimeAgents/Realtime-Bench-1.5, now archived; its history is here.

## Test your agent

There are two ways, depending on what you are testing:

- **Skydive and its alternatives** (products that work a browser or a computer by themselves):
  take the tasks on our test site, [realtimeagents.org/test](https://realtimeagents.org/test/), in
  your own browser. Nothing to install and nothing to submit: the site records and grades every
  task, and we add the results to the leaderboard.
- **A model, an API or an agent of your own:** run the 15 tasks once with this repository on Tide
  (the [quickstart](#quickstart) below), then submit the run as [Submit](docs/submit.md) says.

## Quickstart

Requires Linux, [uv](https://docs.astral.sh/uv/), and Apptainer with fakeroot.

```bash
git clone https://github.com/RealtimeAgents/Realtime-Bench.git realtime-bench
cd realtime-bench
uv sync --extra agent  # Tide, and realtime-agent for the run plans in configs/
uv run tide setup      # build the sandbox, the web tasks' server image and the games' images; takes a while
cp .env.example .env   # then add your provider's API key
```

Run it from this checkout with `uv`. Installing it as a package, for example with `pip install .`,
is not supported.

Make the card of a model, run the public suite with it, then view the results:

```bash
uv run realtime-agent card --model gemini-3.8-flash --output configs/agents/gemini-3.8-flash.yaml
uv run tide run --agent-card configs/agents/gemini-3.8-flash.yaml \
  --agent-command "realtime-agent run --env {address} --token {token} --run-dir {agent_dir} --card {card}"
uv run tide view ./temp/harbor-jobs --port 18081
```

`--model` takes one of realtime-agent's presets, your own model in `configs/models/<name>.yaml`
([write a preset][agent-preset]), or a LiteLLM `provider/model-id`. The run plans in
[`configs/runs/`](configs/runs) name the suite, the run settings and the agents
(`uv run tide run -c configs/runs/default.yaml`).

To check the setup without a model, run the scripted [waiting agent](examples/waiting_agent): it
waits at every decision, so each task ends unsolved (reward 0) at no cost.

```bash
uv run tide run --agent-card examples/waiting_agent/card.yaml \
  --agent-command "python examples/waiting_agent/agent.py --env {address} --token {token}" \
  -i nibbles_level1_eat3 -i rt_campfinch_fernbar_cue_split_a
```

## Documentation

| Page | For |
| --- | --- |
| [Public tasks](docs/public_tasks.md) | The 15 public tasks |
| [Submit](docs/submit.md) | Testing on our website (Skydive and its alternatives) or submitting a run (models and your own agents) |
| [CONTRIBUTING](CONTRIBUTING.md) | Writing a task: its package, `[metadata.tide]` and tests |
| Tide: [running evaluations][tide-eval], [reference][tide-ref] | Running an agent, run options, clocks, lanes, results |
| realtime-agent: [evaluation][agent-eval], [custom drivers][agent-drivers], [command-line agents][agent-cli] | Presets and cards, model APIs, Claude Code and other command-line agents |

[tide-eval]: https://github.com/RealtimeAgents/tide/blob/c7e12cd/docs/evaluation.md
[tide-ref]: https://github.com/RealtimeAgents/tide/blob/c7e12cd/docs/reference.md
[agent-eval]: https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/evaluation.md
[agent-preset]: https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/evaluation.md#write-a-preset
[agent-drivers]: https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/custom_drivers.md
[agent-cli]: https://github.com/RealtimeAgents/realtime-agent/blob/e7e7129/docs/command_line_agents.md

## Licence

MIT (`LICENSE`), except the files listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md): the
desktop bridge's step clocks (GPL-2.0-or-later), one Pingus-derived profile file (GPL-3.0-or-later),
the fonts and the Wikimedia Commons media in some web tasks. The four games are not in this
repository: `tide setup` installs them from Debian, under their own GPL licences.

## Citation


```bibtex
@misc{tang2026realtimebenchfrontiermodelssolve,
      title={Realtime-Bench: Can Frontier Models Solve Real-time Interactive Problems?},
      author={Jingyu Tang and Xu Yang and Zhehao Zhang and Zheng Wang and Qi Cheng and Haozhe Zhao and Manling Li and Wenxuan Li and Xide Xia and Jiaxin Pei},
      year={2026},
      eprint={2610.22155},
      archivePrefix={arXiv},
      primaryClass={cs.AI},
      url={https://arxiv.org/abs/2610.22155},
}
```
