# Codegen test overview
Verifies that the code generated from the elevator example compiles with EDF and behaves as modeled.

# Use case
The versioned code of the elevator example is built without traces, as in the product, and linked with its activities. EDF Test drives a sequence of floor requests, an emergency stop with a request received during the emergency, a reset and a doorway that gets blocked, publishing each triggering event and verifying the active object variables once the resulting event chain has been processed.

# Verification scope
- Generated events, active object, activity prototypes and trace module compile with the workspace warning flags.
- Active object start and event subscription, nested initial transitions, entry activities, guards with both branches, transitions inherited from a parent state and internal transitions behave as modeled.
- Events not handled by the active state are ignored.
