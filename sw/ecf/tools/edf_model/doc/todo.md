# EDF Model TODO

## Workspace integration
- Devcontainer: install `pygdbmi`, required by the [runtime layer](../runtime/doc/runtime.md).
- Devcontainer: pin `PyYAML` explicitly in [Dockerfile](../../../../../.devcontainer/Dockerfile) (currently installed only as a transitive dependency).
- Devcontainer: remove the `mbse` pip package once EDF Model replaces it, and `graphviz`, not needed by the viewer. Update the MBSE references of [ew.md](../../../../../doc/ew.md) and [sw-detailed-design.md](../../../../../doc/development_methodology/software_domain/processes/sw-detailed-design.md) at the same time.
- Tests: run the EDF Model tests from CI and from a VS Code task.
- VS Code task: `run_edf_model_viewer`, opening the viewer with the executable of the selected build target and the active configure preset, as the `build` and `run_fuzz` tasks do, with the same task for host and target presets. The task needs the project YAML of each executable, for example recorded by the build next to it, so that it finds the model by itself and fails with a clear message when the target is not an EDF Model executable. On target presets it depends on running the runtime through a gdb server.

## Runtime stepping redesign
Agreed design to replace the gdb source-line steps of the [runtime layer](../runtime/doc/runtime.md), which are slow on host and not usable on the target. It was validated on host with a prototype, not kept in the repository.

### Goal
- Same solution for host and target, with a short wait for the user.
- Observe the execution of the real code: no instrumentation of [EDF](../../../event_driven_framework/doc/edf.md), the generated code or the user code, so that validating the model validates the code of the final product.
- Few hardware breakpoints, independent of the model size.

The time is spent stopping the execution, not running it: each stop needs about 20 messages between gdb and the debug probe. The design therefore minimizes the stops.

### Design
1. Breakpoint map: on load, the runtime maps each model point (state event, activity node and user function) to its code address, using the names of [naming.py](../codegen/naming.py). It is built on load because the addresses depend on the build. gdb reports the line where a breakpoint is really placed: if it is not the requested one, the point has no code because of optimization.
2. Waiting for an event: two fixed breakpoints, at `EDF_hsm_dispatch` and at `EDF_onIdle`. At `EDF_hsm_dispatch` the runtime reads the active object and the event received, so there is no need to cover every possible path. It is used instead of the `switch` of the state handlers because it is common to all states and active objects, and because EDF also calls the handlers only to get their parent state.
3. Next step: the model, the EDF transition order (exit, entry and initial transitions) and the event give the next model point. The runtime sets one temporary breakpoint there and continues at full speed, so EDF and any other code not related to the model is never stepped.
4. Conditions: their result is read from the C code when the function returns, and selects the next point.
5. Points without code are skipped and execution stops at the next one with code, as in a source-level debugger. They are still part of the path.
6. Verification: reaching a fixed breakpoint before the expected point means that the code does not follow the model, and is reported as an error.

### Behavior for the user
- Play chains steps and stays active until paused, also when idle: each event runs when it is sent. The active state, variables, event queue, log and highlighted path are always updated.
- Stepping stops only at model points.
- User breakpoints are unlimited and do not use hardware breakpoints, because they are checked by the runtime at each stop. If the point has no code, execution stops at the next one.

### Breakpoint usage
At most 3 at the same time: the two fixed ones and one temporary, either at the next point or at the return of a condition. Once confirmed on the target, the maximum shall be documented in [runtime.md](../runtime/doc/runtime.md), as hardware breakpoints are limited (6 on the STM32F103).

### Alternatives evaluated
Measured on host with the [elevator example](../examples/elevator/project.yaml), for one trip (`request_elevator`). The messages are the ones sent by gdb through `gdbserver`.

| Alternative | Time | Messages | Breakpoints | Decision |
|---|---|---|---|---|
| Source-line steps (current) | 2.8 s | 82,000 | 2 | Replaced. |
| Source-line steps, with gdb `skip` for asserts and critical sections | 0.95 s | 25,000 | 2 | Discarded: too slow on the target. |
| Source-line steps only in `edf_hsm.c` and model code | 0.6 s | 11,000 | 3 | Discarded: too slow on the target. |
| Single function in EDF calling every state handler | 0.3 s | 6,000 | 3 | Discarded: modifies EDF and is still slow on the target. |
| **Breakpoint at the next model point** | **0.06 s** | **1,000** | **3** | **Selected.** |

Estimated on the target, with SWD at 400 kHz and the probe on the network: 0.07 s per step and 3 s per trip. A faster SWD clock should reduce both.

Other alternatives discarded without a full comparison:
- Trace macros in EDF or in the generated code: instrument the code. In EDF they only show states and events, not activities or functions.
- Link-time interception (`--wrap`) recording the calls in RAM, with the path deduced in Python: the fastest one, but the path is not observed.
- Play without stops between events: loses the log and the highlighted path. It could be added as an option if real-time execution is needed.
- Flash breakpoints and hardware trace (SWO, ETM): depend on the probe and the microcontroller.

### Open points
- Target: measure a step, a transition and a trip, and confirm the maximum of breakpoints. It can change the design.
- Preemptive kernel: an active object can preempt another one in the middle of its steps, so the runtime shall keep the position of each one. A breakpoint at `EDF_onContextSwitch`, 4 in total, is the starting point. It can change the design.
- Several active objects: the prototype was tested with one. The active object is read at `EDF_hsm_dispatch`.
- Code addresses: a source line with several addresses, such as inlined code, needs one breakpoint for each one.
- Verification limit: an unexpected call between two expected points is not detected.

## Possible extensions
- Runtime: run on the target through a gdb server, besides host execution.
- Runtime: read the event queue through a read-only EDF function, instead of reimplementing the ring buffer traversal.
- Time events.
- Activity return types other than `bool`.
- History states and deferred events.
- Human-readable labels or descriptions, if the viewer needs them.
- Viewer: fold states and choose which row texts are shown.
