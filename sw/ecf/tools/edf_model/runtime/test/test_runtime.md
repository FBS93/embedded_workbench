# Runtime test overview
Verifies that the runtime drives the elevator executable at model level.

# Use case
The elevator example executable is run under the runtime. Floor requests and an emergency stop are sent both free-running and paused, stepping through guards, entry activities and nested activities, and inspecting state, variables, event queue, call stack and execution log.

# Verification scope
- The runtime starts paused at the first step and runs to idle with `play()`.
- Sent events run to completion when free-running and stop at their first step when paused.
- `step_into()`, `step_over()` and `step_out()` follow guards, user functions, activity nodes and nested activities.
- Condition results are recorded in the execution log.
- State, variables, event queue, call stack and active frame match the model.
