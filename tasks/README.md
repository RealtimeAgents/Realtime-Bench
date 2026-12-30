# The 15 tasks as folders

The [public tasks](../docs/public_tasks.md) of Realtime-Bench 1.5 once more, each a
[task folder](https://github.com/RealtimeAgents/tide/blob/main/docs/write_a_task.md) that Tide plays with
anybody: a finished product, a model by its name, an agent of your own, or yourself.

```bash
uv run tide run --env mac:my-mac --agent freefall --task tasks/web --task tasks/game
uv run tide run --model openai/gpt-6.1-terra --task tasks/web/rt_tickmoor_offer_break_a
uv run tide human --task tasks/game/nibbles_level1_eat3
```

| Folder | Tasks |
| --- | --- |
| `web/` | The ten of work and life: a page in Chrome, whose world runs in a server on Tide's computer (`web/serve.py`) |
| `game/` | The five of play: a native Linux game in a container beside the desktop, shown and played in a page ([how](game/desktop_bridge/README.md)) |

What is asked, the time there is and what counts as done are the same as in the packages of release 1.5
(`realtime_tasks/`). What stands around the task is not: here it lies in an ordinary Chrome window on a whole
desktop, its world runs in real time alone, and a game that was not won still has the share of its goal that
was reached. So do not set a score from here beside one from there. The leaderboard's runs
(`tide run --bench realtime-bench`) are played with the packages, which stay as they are.
