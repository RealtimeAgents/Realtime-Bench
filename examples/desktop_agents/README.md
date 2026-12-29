# Desktop agents on the test site

`launch.py` takes the tasks of [realtimeagents.org/test](https://realtimeagents.org/test/) with an
agent that works your computer and has a command, such as Freefall or Open Skydive. For each task it
starts a new agent, gives it the task's instruction and stops it when the task is over. It needs
[uv](https://docs.astral.sh/uv/) or Python 3.11 and nothing else.

## Take the tasks

1. **Install your agent** and give it what it needs: its model's key, and on macOS Screen Recording,
   Accessibility and Input Monitoring for your terminal.
2. **Write its file**, `my_agent.toml`. Start from [`freefall.toml`](freefall.toml) or
   [`open-skydive.toml`](open-skydive.toml).
3. **Set up a run** on the test site: name the agent, go on in a Chrome guest window and share the
   tab once.
4. **Copy the command** the page shows, press "Go to the first task" and run the command in your
   terminal. Put the test page in front and take your hands off the mouse and keyboard. The 15 tasks
   take up to an hour and a half; the page then shows the results.

Your agent works the real mouse and keyboard with nobody watching and nothing to confirm. Use a
computer or a user account with nothing private on it. Ctrl-C in the terminal stops everything.

## The agent's file

| Key | What it is |
| --- | --- |
| `command` | The agent's command, as a list. `{prompt}` becomes the task, `{prompt_file}` a file that holds it, `{run_dir}` a new folder for this task |
| `env` | Environment variables, with the same words filled in. Do not write keys here: the agent has your terminal's environment |
| `focus` | A command that puts the browser in front, run once at the start |
| `stopped_by_user` | Words in the agent's output that mean you stopped it with its own stop key: the launcher then stops too |
| `usage_proxy` | Counts tokens: the environment variable your agent takes its model's address from, and the real address. See below |
| `usage_file` | Counts tokens: a file your agent writes its own usage to |
| `trajectory` | `"local"`: do not send the trajectory to the test site; `false`: do not keep it at all. See "The trajectory" |

The command has to act without asking, work in the browser in front, and end when it is interrupted
(Ctrl-C). An agent that reads its task from a file of its own needs a small script around it. Raise its
own limits on time and turns: a task takes up to 5 minutes.

## Tokens and cost

The launcher can count the tokens of each task. The results page then shows them, with the cost when the
provider tells it (OpenRouter does). Choose the way that fits your agent; without either, nothing is counted.

**Through the launcher.** If your agent takes its model's address from an environment variable:

```toml
[usage_proxy]
OPENAI_BASE_URL = "https://api.openai.com/v1"
```

The launcher sets that variable to an address on your own computer, passes each call on to the real one
and reads the token count in the answer. `{OPENAI_BASE_URL}` in `command` becomes the same address, for an
agent that takes it as an option. It understands the APIs of OpenAI, Anthropic, Gemini and OpenRouter,
streamed or not. A streamed answer of OpenAI's Chat Completions has a count only if your agent asks for it
(`"stream_options": {"include_usage": true}`). A WebSocket (OpenAI Realtime, Gemini Live) cannot be counted
this way.

**From a file.** `usage_file = "{run_dir}/usage.jsonl"`, where your agent writes a line for each model call
with the usage object the provider gave it, such as `{"model": "...", "usage": {"input_tokens": 900,
"output_tokens": 40}}`. Write each call once. Lines that are something else are passed over, so
`{run_dir}/output.log`, the agent's own output, works too. Do not use both ways for the same calls.

Only the counts, the cost and the models' names go to the test site. The prompts
and the answers are part of the trajectory, see below. Your key goes nowhere but to the provider. Calls that gave no count are shown as such.

## The trajectory

With `usage_proxy` set, the launcher also keeps what your agent saw and what its model answered, in each
task's folder under `desktop-agent-runs`, and sends it to the test site after the task, also when you never
submit the run. Only the Realtime-Bench team sees it, for the review; it is not on the results page.

**The screenshots show whatever was on your screen.** Two settings, above `[env]` in your agent's file:

- `trajectory = "local"` keeps the trajectory on your computer and sends nothing of it.
- `trajectory = false` does not keep it at all.

It is sent only between tasks, for up to a minute each time, so that it does not slow a task down. What is left
goes after the last task: leave the terminal open until it says that all tasks are done. Keys sent with the
calls are taken out wherever they appear, and your agent's own output (`output.log`) is not sent.

In the folder:

- `trajectory.jsonl` has a line for each model call: when it was sent, when the answer began and ended (Unix
  seconds of your computer), the HTTP status, the request and the answer. A streamed answer is put together
  into one. Failed calls are there too, and the launcher names them when the task is over.
- `files/` has the screenshots. Each is written once, and its name stands in its place.
- `timeline.jsonl` puts the model's calls and the clicks and keys the task's page saw in one order. `t` is in
  seconds from "Start task". The first line says how exactly that moment is known, and how far the test site's
  clock is ahead of yours. It is written after the task.

An agent sends its whole conversation with every call, so each message is written once, in `new_parts` of the
call that first had it, under a number. `"messages": {"parts": [[1, 41], [43, 43]]}` means parts 1 to 41, then 43.

What the launcher cannot see is not there: calls over a WebSocket, calls to an address that is not in
`usage_proxy`, and reasoning the provider does not return. A task taken again after a bad connection has clicks
only for its last attempt.

## What it does not do

- It never presses anything: your agent presses "Start task", so its start costs no task time.
- An agent that ends early is not started again in the same task.
- The words around the instruction are the same for every agent. The run keeps the launcher's version
  and a hash of those words. Do not change them.
- Without the launcher an agent reads the instruction on the page and has to remember it. That is a
  different test, and the results say which one it was.

Tried on macOS. Linux should work the same way; Windows is untested.
