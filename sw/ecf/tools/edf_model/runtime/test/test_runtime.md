# Runtime test overview
Verifies that the runtime drives the example executables at model level.

# Use case
The elevator example executable is run under the runtime. Floor requests and an emergency stop are sent both free-running and paused, stepping through guards, entry activities and nested activities, and inspecting state, variables, event queue, call stack and execution log.

The ping pong example executable is run under the runtime. Its events take every transition kind of the player active object, and its player and partner active objects exchange events, free-running and paused.

# Verification scope
- The runtime starts paused at the first step and runs to idle with `play()`.
- Sent events run to completion when free-running, pause at the steps given as breakpoints, and stop at their first step when paused.
- The steps passed without stopping are logged as when stepping.
- `step_into()`, `step_over()` and `step_out()` follow guards, user functions, activity nodes and nested activities.
- Condition results are recorded in the execution log.
- State, variables, event queue, call stack and active frame match the model.
- The start, self transitions, transitions to an ancestor, a descendant or another branch, internal transitions, false guards with and without else, and initial transitions execute their steps in the EDF order.
- Each active object dispatch is followed, including events published by one active object to another.
- A dispatch in another state than the one where the model left the HSM raises an error.
