# EDF Model TODO

## Workspace integration
- Tests: run the EDF Model tests from CI.
- VS Code task: `run_edf_model_viewer`, opening the viewer with the executable of the selected build target on host presets, and with the target logging and GDB servers on target presets.
- Target servers: in serial mode, [run_target_logging_server.sh](../../../../../.vscode/tasks/run_target_logging_server.sh) kills the J-Link GDB server if it was started first, as J-Link opens its RTT port (19021) also when it is not used and `LOG_PORT` is the same one. Both servers shall work in any start order, keeping the TCP mode with RTT.

## Validation
- `os/posix_preemptive` core: the traces are tested without its real-time priorities, as its `SCHED_FIFO` threads need the `CAP_SYS_NICE` capability, which the dev container does not have. It can be added with `"runArgs": ["--cap-add=SYS_NICE"]` in [devcontainer.json](../../../../../.devcontainer/devcontainer.json).

## Possible extensions
- Time events.
- Big-endian targets: event parameters are decoded as little-endian. The program can send the model signature as stored in memory, so that the link detects the byte order.
- History states and deferred events.
- Human-readable labels or descriptions, if the viewer needs them.
- Viewer: fold states and choose which row texts are shown.
