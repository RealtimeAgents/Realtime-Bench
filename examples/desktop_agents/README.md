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

The command has to act without asking, work in the browser in front, and end when it is interrupted
(Ctrl-C). An agent that reads its task from a file of its own needs a small script around it. Raise its
own limits on time and turns: a task takes up to 5 minutes.

## What it does not do

- It never presses anything: your agent presses "Start task", so its start costs no task time.
- An agent that ends early is not started again in the same task.
- The words around the instruction are the same for every agent. The run keeps the launcher's version
  and a hash of those words. Do not change them.
- Without the launcher an agent reads the instruction on the page and has to remember it. That is a
  different test, and the results say which one it was.

Tried on macOS. Linux should work the same way; Windows is untested.
