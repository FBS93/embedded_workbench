# EDF Model TODO

## Workspace integration
- Tests: run the EDF Model tests from CI and from a VS Code task.
- VS Code task: `run_edf_model_viewer`, opening the viewer with the executable of the selected build target and the active configure preset, as the `build` and `run_fuzz` tasks do, with the same task for host and target presets. The task needs the project YAML of each executable, for example recorded by the build next to it, so that it finds the model by itself and fails with a clear message when the target is not an EDF Model executable. On target presets it depends on running the runtime through a gdb server.

## Runtime
- Target trip time: measured with the [elevator example](../examples/elevator/project.yaml) on the STM32F103 with SWD at 400 kHz, one trip of 30 steps takes about 1.5 s while playing, with 15 stops of about 75 ms: the dispatches, idle and the condition functions, which stop at their call and at their return. Each stop takes about 10 gdb remote packets through the network to the gdb server. Stopping only at the return of the condition functions, and fewer packets at each stop, such as the thread list that gdb reads, may reduce it.

### `os/posix_preemptive` core
Not supported by the runtime yet, which reports it as an unsupported EDF core. Findings to decide whether it is possible:
- Execution: each active object runs in its own `SCHED_FIFO` thread, which waits for events in `EDF_activeObject_get()` and dispatches them with `EDF_hsm_dispatch()`. `EDF_hsm_start()` runs in the main thread before the threads start, as in the other cores.
- Idle: there is no `EDF_onIdle()` or `EDF_onContextSwitch()`, and the main thread loops without calls in `EDF_run()`, so there is no point where the runtime stops when there is nothing to dispatch. A candidate is the wait of the active object threads in `EDF_activeObject_get()`: idle when every thread waits and no dispatch is being followed.
- Concurrency: dispatches of different active objects run in parallel threads and preempt each other by priority. The runtime keeps one followed dispatch for each one, as in the ARM preemptive core, but the temporary breakpoints shall be thread-specific and gdb stops every thread at each stop.
- Events sent from gdb: the publish call runs in the stopped thread and wakes the receiving thread, which runs while the call executes unless gdb locks the scheduler.
- Permissions: `SCHED_FIFO` needs the `CAP_SYS_NICE` capability, which the dev container does not have, so thread creation fails and EDF asserts. It can be added with `"runArgs": ["--cap-add=SYS_NICE"]` in [devcontainer.json](../../../../../.devcontainer/devcontainer.json), rebuilding the container.

## Possible extensions
- Runtime: read the event queue through a read-only EDF function, instead of reimplementing the ring buffer traversal.
- Time events.
- Activity return types other than `bool`.
- History states and deferred events.
- Human-readable labels or descriptions, if the viewer needs them.
- Viewer: fold states and choose which row texts are shown.
