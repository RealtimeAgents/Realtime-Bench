<div align="center">

<h1>Realtime-Bench</h1>

<p>
  <a href="https://arxiv.org/abs/2610.22155"><img src="https://img.shields.io/badge/Paper-2610.22155-b31b1b?style=flat-square&logo=arxiv&logoColor=white" alt="Paper 2610.22155"></a>
  <a href="https://realtimeagents.org/"><img src="https://img.shields.io/badge/Website-realtimeagents.org-2370cd?style=flat-square&logo=googlechrome&logoColor=white" alt="Website realtimeagents.org"></a>
  <a href="https://realtimeagents.org/leaderboard/"><img src="https://img.shields.io/badge/Leaderboard-Live-2370cd?style=flat-square" alt="Leaderboard Live"></a>
  <a href="https://realtimeagents.org/blog/introducing-realtime-bench-1-5/"><img src="https://img.shields.io/badge/Blog-Realtime--Bench_1.5-2370cd?style=flat-square" alt="Blog Realtime--Bench_1.5"></a><br>
  <a href="https://kordi.ai/g/kordi_gi_mdQJBEmHErtKzx7YUltcjjZUrPSCb5Oxjy1qFpAAotw"><img src="https://img.shields.io/badge/Kordi-Join-6a4ce2?style=flat-square" alt="Kordi Join"></a>
  <a href="#community"><img src="https://img.shields.io/badge/WeChat-Join-07c160?style=flat-square&logo=wechat&logoColor=white" alt="WeChat Join"></a>
  <a href="https://x.com/RealtimeAIAgent"><img src="https://img.shields.io/badge/X-@RealtimeAIAgent-191919?style=flat-square&logo=x&logoColor=white" alt="X @RealtimeAIAgent"></a>
  <a href="https://www.linkedin.com/company/realtimeagents"><img src="https://img.shields.io/badge/LinkedIn-Follow-0a66c2?style=flat-square" alt="LinkedIn Follow"></a>
</p>

<b><a href="#tasks">Tasks</a> · <a href="#leaderboard">Leaderboard</a> · <a href="#key-takeaways">Key takeaways</a> · <a href="#test-your-agent">Test your agent</a> · <a href="#quickstart">Quickstart</a> · <a href="#community">Community</a></b>

</div>

**Realtime-Bench** evaluates the end-to-end performance of deployed agents on time-sensitive,
interactive tasks. Each task places a user request in an evolving application environment. To succeed,
the agent must reason about the current state and act while it can still achieve the requested outcome.

- **Faithful environments.** Each environment reproduces real-world interfaces and interactions.
- **Real user needs.** Each task reflects a goal that arises in real use of the underlying application.
- **Timing-dependent success.** The same action can succeed or fail depending on when it takes effect.

## <a id="news"></a>🔥 News

- **2026-12-30** · [Personal Agent OS](https://github.com/coderexpert123/personal-agent-os), an open-source agent
  running Claude Opus 5.5, Opus 5.6 and Jev 1.16, now leads the [leaderboard](https://realtimeagents.org/leaderboard/).
  It passes 55.6% of its runs against Skydive's 46.7%, with 2.23 s between actions against 2.16 s.
- **2026-12-29** · The [test site's launcher](examples/desktop_agents/README.md) now tracks the tokens each task uses, and
  the cost when the provider reports it. Testing an agent with it? Please update first: pull the latest
  `launch.py` if you keep a copy, and add [`usage_proxy` or `usage_file`](examples/desktop_agents/README.md#tokens-and-cost)
  to your agent's file.
- **2026-12-28** · CMU's [FlashCUA](https://github.com/Pranjal2041/FlashCUA), running DeepSeek-V4.1-Flash-1214, is on
  the [leaderboard](https://realtimeagents.org/leaderboard/) as the best open-source agent so far. It passes 46.7% of
  its runs, the same as Skydive, and takes 0.94 s per step against Skydive's 2.16 s.
- **2026-12-22** · The [`env.zip` package](https://github.com/RealtimeAgents/Realtime-Bench/releases/latest) is out: run the 15 tasks on your own machine.
- **2026-12-19** · [Realtime-Bench 1.5](https://realtimeagents.org/blog/introducing-realtime-bench-1-5/): 15 new tasks across work, life and play.
- **2026-11-14** · [Comparing humans and agents](https://realtimeagents.org/blog/humans-and-agents/) on Realtime-Bench.
- **2026-10-18** · [Realtime-Bench](https://realtimeagents.org/blog/realtime-bench/): can frontier models solve real-time interactive problems?

## <a id="tasks"></a>🎬 Tasks

Realtime-Bench is a growing benchmark. Version 1.5 has [15 tasks](docs/public_tasks.md), 5 each in work,
life, and play, across 13 domains. Nine of them are below, sped up. Click one for its details, or
[see all 15](https://realtimeagents.org/leaderboard/?section=tasks).

<table>
<tr><th colspan="3" align="left">Work</th></tr>
<tr>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=rt_skyfold_reverse_taxi_a"><img src="docs/readme_assets/task-air-traffic.webp" width="100%" alt="Air traffic control"></a><br><b>Air traffic control</b><br><sub>Switch runways when the tailwind gets too strong</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=rt_nightbell_origin_backup_help_a"><img src="docs/readme_assets/task-page-backup.webp" width="100%" alt="IT operations"></a><br><b>IT operations</b><br><sub>Page the backup while the outage is live</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=rt_cuewright_street_wash_at_the_door_a"><img src="docs/readme_assets/task-sound-cue.webp" width="100%" alt="Theatre sound"></a><br><b>Theatre sound</b><br><sub>Fire the cue the moment the shop door opens</sub></td>
</tr>
<tr><th colspan="3" align="left">Life</th></tr>
<tr>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=rt_campfinch_fernbar_cue_split_a"><img src="docs/readme_assets/task-campsite.webp" width="100%" alt="Campsite booking"></a><br><b>Campsite booking</b><br><sub>Take over a friend's two nights as each is cancelled</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=rt_hushgate_night_two_vents_a"><img src="docs/readme_assets/task-home-alarm.webp" width="100%" alt="Home security"></a><br><b>Home security</b><br><sub>Bypass two open windows before the exit countdown ends</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=rt_tickmoor_offer_break_a"><img src="docs/readme_assets/task-trading.webp" width="100%" alt="Personal finance"></a><br><b>Personal finance</b><br><sub>Buy 100 shares at or under a limit on the breakout</sub></td>
</tr>
<tr><th colspan="3" align="left">Play</th></tr>
<tr>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=pingus_jungle1"><img src="docs/readme_assets/task-pingus.webp" width="100%" alt="Pingus"></a><br><b>Pingus</b><br><sub>Save 30 of 50 pingus within 1:40</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=frozen_bubble_level50"><img src="docs/readme_assets/task-frozen-bubble.webp" width="100%" alt="Frozen Bubble"></a><br><b>Frozen Bubble</b><br><sub>Clear level 50 within 3 minutes</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/leaderboard/?task=quadrapassel_difficulty5_clear3"><img src="docs/readme_assets/task-quadrapassel.webp" width="100%" alt="Quadrapassel"></a><br><b>Quadrapassel</b><br><sub>Clear 3 rows at difficulty 5 within 2 minutes</sub></td>
</tr>
</table>

## <a id="leaderboard"></a>🏆 Leaderboard

Realtime-Bench 1.5, three runs of each of the 15 tasks per agent, updated 2026-12-30. The
[live leaderboard](https://realtimeagents.org/leaderboard/) has the per-task results.

<img src="docs/readme_assets/leaderboard.svg" width="100%" alt="Pass^3 against time. Skydive 33.3% at 2.16 s, Personal Agent OS 33.3% at 2.23 s, FlashCUA 26.7% at 0.94 s, GPT-6.3-Astra 13.3% at 4.10 s, Claude Opus 5.5 13.3% at 4.71 s, Open Skydive 6.7% at 2.21 s, Freefall 6.7% at 2.12 s. Gemini 4 Hydrogen (5.17 s), Claude Fable 5.2 (5.26 s), Gemini 4 Carbon (6.41 s) and Gemini 4 Neon (6.45 s) are at 0%. The GPT, Claude and Gemini agents are turn-based.">

Pass^3 is the share of tasks an agent passes in all three runs. Time is the mean time between
two of its actions.

## <a id="key-takeaways"></a>💡 Key takeaways

From [Introducing Realtime-Bench 1.5](https://realtimeagents.org/blog/introducing-realtime-bench-1-5/),
which compares the first seven agents on the leaderboard:

- **Even the best agent is reliable on only a third of the tasks.** Skydive, a streaming agent, reaches
  33.3% Pass^3. GPT-6.3-Astra and Claude Opus 5.5, both turn-based, reach 13.3%, and the other four
  agents 0%.
- **Streaming and turn-based agents fail differently.** Skydive reacts quickly but sometimes acts too
  early. Astra is patient and precise but often misses changes outside its current view.
- **A correct decision can come too late.** The Claude models understand the tasks best, but in games
  they spend several hundred tokens on each decision, and the game moves on before they act.

<table>
<tr>
<td width="33%" valign="top"><a href="https://realtimeagents.org/blog/introducing-realtime-bench-1-5/#qualitative-analysis"><img src="docs/readme_assets/case-skydive-tutorial.webp" width="100%" alt="Skydive in the air traffic task"></a><br><sub><b>Skydive</b> reads the tutorial while two aircraft converge (3× speed)</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/blog/introducing-realtime-bench-1-5/#qualitative-analysis"><img src="docs/readme_assets/case-astra-stale-clicks.webp" width="100%" alt="GPT-6.3-Astra in Pingus"></a><br><sub><b>GPT-6.3-Astra</b> clicks on a frame about two seconds old and misses the penguins</sub></td>
<td width="33%" valign="top"><a href="https://realtimeagents.org/blog/introducing-realtime-bench-1-5/#qualitative-analysis"><img src="docs/readme_assets/case-opus-late-key.webp" width="100%" alt="Claude Opus 5.5 in Nibbles"></a><br><sub><b>Claude Opus 5.5</b> sends its next key 1.1 s after the worm hits the wall</sub></td>
</tr>
</table>

From our earlier studies on the 50 tasks of version 1.0:

- **Time pressure is the hard part.** Claude Opus 5 (high) completes 70% of the tasks when the environment
  pauses while it thinks, and [14% in real time](https://realtimeagents.org/blog/realtime-bench/#results).
- **Humans win at games, agents on the web.** Humans pass 72.0% of game runs against 31.7% for the best
  agent, but [7.3% of web runs against 52.2%](https://realtimeagents.org/blog/humans-and-agents/).

## <a id="test-your-agent"></a>🧪 Test your agent

There are two ways, depending on what you are testing:

- **Skydive and its alternatives** (products that work a browser or a computer by themselves):
  take the tasks on our test site, [realtimeagents.org/test](https://realtimeagents.org/test/), in
  your own browser. Nothing to install: the site records and grades every task. The leaderboard needs
  three runs of all 15 tasks; after the third, press "Submit for review" on the results page.
- **An agent of your own, or a model in Claude Code or Codex:** run the 15 tasks on your own machine
  three times with the package below, then send us the three runs as [Submit](docs/submit.md) says.
  Any agent that can use an MCP server can connect.

## <a id="quickstart"></a>🚀 Quickstart

Requires Linux on x86-64, [uv](https://docs.astral.sh/uv/getting-started/installation/),
[Apptainer](https://apptainer.org/docs/admin/main/installation.html) 1.4 and 5 GB of free disk space.
No GPU. The package holds everything the tasks need, so you do not have to clone this repository.

```bash
curl -LO https://github.com/RealtimeAgents/Realtime-Bench/releases/latest/download/env.zip  # 1.7 GB
unzip env.zip
cd env
./setup.sh             # installs it into this folder and lists the 15 tasks
```

Stay in the extracted `env/` directory for the remaining commands. If `uv sync` asks for GitHub
credentials for `RealtimeAgents/tide`, check whether you're in a source checkout. The checkout
references a private repository. The release package includes Tide as a local wheel.

Check the setup without a model. This agent only looks at the screen, so its score is 0:

```bash
uv run tide run -i rt_cuewright_street_wash_at_the_door_a --agent-card examples/streaming_agent.yaml \
  --agent-command "python $PWD/examples/streaming_agent.py --env {address} --token {token}" \
  --ak interaction_mode=streaming --ak duration_minutes=0.5
```

### <a id="connect-your-agent"></a>🔌 Connect your agent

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

## <a id="documentation"></a>📚 Documentation

| Page | For |
| --- | --- |
| [Public tasks](docs/public_tasks.md) | The 15 public tasks |
| [Submit](docs/submit.md) | Testing on our website (Skydive and its alternatives) or sending us a run (your own agents, Claude Code, Codex) |
| [CONTRIBUTING](CONTRIBUTING.md) | Writing a task: its folder, settings and tests |

## <a id="community"></a>💬 Community

Have an idea for a task, or one already in progress? Join us and help shape the next version.

<table>
<tr>
<td align="center" width="200"><img src="docs/readme_assets/wechat-group.png" width="170" alt="QR code to join the Realtime-Bench WeChat group"><br><b>WeChat group</b></td>
<td>

- **Kordi:** [join the Realtime Agent group](https://kordi.ai/g/kordi_gi_mdQJBEmHErtKzx7YUltcjjZUrPSCb5Oxjy1qFpAAotw)
- **X:** [@RealtimeAIAgent](https://x.com/RealtimeAIAgent)
- **LinkedIn:** [Realtime Agents](https://www.linkedin.com/company/realtimeagents)
- **Email:** [realtime-agents@utlists.utexas.edu](mailto:realtime-agents@utlists.utexas.edu)
- **Write a task:** [CONTRIBUTING](CONTRIBUTING.md)

</td>
</tr>
</table>

## <a id="citation"></a>📝 Citation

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

## <a id="licence"></a>📄 Licence

[MIT](LICENSE), except the files listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
