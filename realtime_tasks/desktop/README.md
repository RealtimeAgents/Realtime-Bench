# Desktop tasks

A desktop task is a task server scenario (the same world, clock and evaluation as a web task)
whose interface is a desktop program instead of a page. Tide runs it with the `desktop` adapter
(`adapter.py`): the task container (`image/desktop.def`: the task server and Qt) starts the
task's Qt client on the sandbox's XFCE desktop, and no Chrome is opened. The model sees the
desktop screenshot alone, as for a web task.

## Layout

A desktop task is a package of the web family, `realtime_tasks/web/<task id>/`:

```toml
[metadata]
backend = "product"
engine = "environment/task_engine.py"
client = "environment/desktop/main.py"   # instead of entry = "environment/index.html"

[metadata.tide]
adapter = "desktop"
category = "realtime"
```

`main.py` defines `create(runtime) -> QWidget` (the main window, which sets `runtime.on_state`)
and may define `STALE_MESSAGE` (the engine's stale refusal). It may import sibling modules.

## The client's runtime (`rtdesk/`)

`rtdesk` is to a client what `static/realtime-runtime.js` is to a page: it polls the state every
500 ms, sends commands with the version of the last poll, and keeps the harness contract on a
control server on the lane's control port (base 9236):

| Request | Web adapter equivalent (CDP) |
| --- | --- |
| `POST /sync {"frame"}`: poll, require the frame, paint, advance the render fence | `cdp_sync_realtime_frame` |
| `GET /barrier`, `POST /barrier/wait` | `actionBarrierSnapshot`, `waitForActionBarrier` |
| `POST /poll` | the page's next poll after a restart |
| `GET /widgets` | none: the toolchain's checks read it |

The render fence is the web adapter's: an 8 by 8 square, magenta and cyan in turn, which Tide
finds in the desktop screenshot (`captured_frame_has_render_fence`), here in a window above every
other. So the wall clock, the token clock and the paused clock all work as for a web task.

The client must keep a frame a function of the server's frame and the user's input: every
time-dependent value from the polled state, no local clock, no timer but the runtime's poll, no
animations; the runtime turns Qt's effects and the caret's blinking off.

## How the client reaches the screen

The task container and the sandbox are separate Apptainer instances on the host's network
namespace. `apptainer.exec_command` gives the client the lane's `DISPLAY`, and the X server's
abstract socket is reachable across the two instances. They have separate IPC namespaces, so Qt
runs without MIT-SHM (`QT_X11_NO_MITSHM=1`).
