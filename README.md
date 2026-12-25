# Realtime-Bench

[![Project Page](https://img.shields.io/badge/Project_Page-000000?style=for-the-badge&logo=googlechrome&logoColor=white)](https://realtimeagents.org/) [![Paper](https://img.shields.io/badge/arXiv-2610.22155-b31b1b?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/abs/2610.22155)

Realtime-Bench, a benchmark for evaluating the end-to-end performance of deployed agents on
time-sensitive, interactive tasks. Each task places a user request in an evolving application
environment. To succeed, the agent must reason about the current state and act while it can still
achieve the requested outcome.

Realtime-Bench is a growing benchmark. Realtime-Bench 1.5 comprises [15 tasks](https://github.com/RealtimeAgents/Realtime-Bench/blob/main/docs/public_tasks.md),
5 each in work, life, and play, across 13 domains such as air traffic control, IT operations, home
security, personal finance, and falling-block puzzles. Its design follows three criteria:

1. Faithful environments. Each environment reproduces real-world interfaces and interactions.
2. Real user needs. Each task reflects a goal that arises in real use of the underlying application.
3. Timing-dependent success. The same action can succeed or fail depending on when it takes effect.

## Leaderboard

Realtime-Bench 1.5, three runs of each of the 15 tasks per agent, updated 2026-12-19. The
[live leaderboard](https://realtimeagents.org/leaderboard/) has the Pareto plot and the per-task results.

| # | Agent | Pass@1 | Pass^3 | E2E latency |
| ---: | --- | ---: | ---: | ---: |
| 1 | Skydive | 46.7% | 33.3% | 2.16 s |
| 2 | GPT-6.3-Astra | 42.2% | 13.3% | 4.10 s |
| 3 | Claude Opus 5.5 | 24.4% | 13.3% | 4.71 s |
| 4 | Claude Fable 5.2 | 22.2% | 0.0% | 5.26 s |
| 5 | Gemini 4 Hydrogen | 4.4% | 0.0% | 5.17 s |
| 6 | Gemini 4 Carbon | 4.4% | 0.0% | 6.41 s |
| 7 | Gemini 4 Neon | 4.4% | 0.0% | 6.45 s |

## Test your agent

There are two ways, depending on what you are testing:

- **Skydive and its alternatives** (products that work a browser or a computer by themselves):
  take the tasks on our test site, [realtimeagents.org/test](https://realtimeagents.org/test/), in
  your own browser. Nothing to install and nothing to submit: the site records and grades every
  task, and we add the results to the leaderboard.
- **An agent of your own, or a model in Claude Code or Codex:** run the 15 tasks on your own machine
  with the package below, then send us the run as [Submit](docs/submit.md) says. Any agent that can
  use an MCP server can connect.

## Quickstart

Requires Linux on x86-64, [uv](https://docs.astral.sh/uv/getting-started/installation/),
[Apptainer](https://apptainer.org/docs/admin/main/installation.html) 1.4 and 5 GB of free disk space.
No GPU. The package holds everything the tasks need, so you do not have to clone this repository.

```bash
curl -LO https://github.com/RealtimeAgents/Realtime-Bench/releases/latest/download/env.zip  # 1.7 GB
unzip env.zip
cd env
./setup.sh             # installs it into this folder and lists the 15 tasks
```

Check the setup without a model. This agent only looks at the screen, so its score is 0:

```bash
uv run tide run -i rt_cuewright_street_wash_at_the_door_a --agent-card examples/streaming_agent.yaml \
  --agent-command "python $PWD/examples/streaming_agent.py --env {address} --token {token}" \
  --ak interaction_mode=streaming --ak duration_minutes=0.5
```

### Connect your agent

Each task runs in a sandboxed Linux desktop, and your agent plays it through an MCP server with these
tools. The world moves on while your agent thinks.

| Tool | What it does |
| --- | --- |
| `task` | The goal and the rules. Reading it starts nothing |
| `look` | The current screenshot and the time left. The first look starts the clock |
| `gui_action` | One mouse or keyboard action |
| `cancel` | In streaming mode only: takes back actions that have not started |

For Claude Code and Codex the package has a script each. They use your own account. Write your version
and model in the card (`examples/claude_code.yaml` or `codex.yaml`), then play one task:

```bash
uv run tide run -i rt_cuewright_street_wash_at_the_door_a -n 1 --job-name try \
  --agent-card examples/claude_code.yaml \
  --agent-command "sh $PWD/examples/claude_code.sh {address} {token} MODEL"
uv run tide view temp/harbor-jobs --port 18081     # the results, at http://localhost:18081
```

For any other agent, see "Connect your agent through MCP" in the package's `README.md`. It also covers
agents without MCP, streaming, and what to do when something goes wrong.

## Documentation

| Page | For |
| --- | --- |
| [Public tasks](docs/public_tasks.md) | The 15 public tasks |
| [Submit](docs/submit.md) | Testing on our website (Skydive and its alternatives) or sending us a run (your own agents, Claude Code, Codex) |
| [CONTRIBUTING](CONTRIBUTING.md) | Writing a task: its folder, settings and tests |

## Licence

MIT (`LICENSE`), except the files listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md): the
desktop bridge's step clocks (GPL-2.0-or-later), one Pingus-derived profile file (GPL-3.0-or-later),
the fonts and the Wikimedia Commons media in some web tasks. The four games are not in this
repository: the package above has them, installed from Debian, under their own GPL licences.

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
