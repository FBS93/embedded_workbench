# Model loader test overview
Verifies that the model loader accepts valid projects and rejects each invalid one with a clear error.

# Use case
The elevator example and a minimal project with two HSMs are loaded. The minimal project is then mutated, one rule at a time, to produce invalid projects.

# Verification scope
- The elevator example loads with its guards, branches, activities and variables mapped to the model types.
- Several HSMs share the event catalog and keep their own activities.
- The signature changes with the events, HSMs and states, and not with the rest of the model.
- Each schema rule (document kind, unknown and required properties, identifier format, `else` requiring `guard`) is enforced.
- Each semantic rule (unique identifiers and priorities, reserved C names, event pool size required by events with parameters, existing references, initial transition into a substate, one transition per event and state, states entered by a transition, activities not used both as a guard and as another activity) is enforced.
- Missing files and invalid YAML, including duplicated keys, are rejected.
