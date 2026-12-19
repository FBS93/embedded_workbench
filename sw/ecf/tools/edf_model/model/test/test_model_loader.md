# Model loader test overview
Verifies that the model loader accepts valid projects and rejects each invalid one with a clear error.

# Use case
The elevator example and a minimal project with two HSMs covering composite states, guards, condition activities and action activities are loaded. The minimal project is then mutated, one rule at a time, to produce invalid projects.

# Verification scope
- The elevator example loads with its guards, branches, calls, variables and roles mapped to the model types.
- Several HSMs share the event catalog and keep their own function and activity scopes.
- Each schema rule (document kind, unknown properties, identifier format, `else` requiring `guard`) is enforced.
- Each semantic rule (unique identifiers and priorities, event pool size required by events with parameters, existing references, initial transition into a substate, one transition per event and state, reachable activity nodes, activity nodes reaching a final node, final node returns, calls matching the declared callables and roles, every declared function and activity called, no recursive activity calls) is enforced.
- Missing files and duplicated YAML keys are rejected.
