# Model overview

The model layer defines the YAML authoring format of an [EDF Model](../../doc/edf_model.md) project, validates it and exposes it as immutable data types ([model_types.py](../model_types.py)) to the upper layers.

[model_loader.py](../model_loader.py) parses each YAML document (rejecting duplicated keys), validates it against its schema and then validates the rules below that a schema cannot express. Any failure raises `ModelError` with the file path and the location of the problem.

## Documents

A project is a tree of YAML documents rooted at the project document. Each document is identified by its `kind`, and its schema defines its fields:

| Kind | Content | Schema |
|---|---|---|
| `project` | Event catalog shared by all HSMs, generated code settings and its HSMs. | [project.schema.json](../schema/project.schema.json) |
| `hsm` | One active object HSM: execution settings, variables, activities and state hierarchy. | [hsm.schema.json](../schema/hsm.schema.json) |
| `activity` | Role and flow of action, decision and final nodes. | [activity.schema.json](../schema/activity.schema.json) |

Shared definitions live in [common.schema.json](../schema/common.schema.json). Paths are relative to the referencing document. Adding `# yaml-language-server: $schema=<schema path>` as the first line of a document enables editor validation and completion.

Types and default values are not interpreted: they are written as is in the [generated C code](../../codegen/doc/codegen.md), so any C type can be used, including the user types declared in the `includes` headers. Variables without default value start at zero.

## Naming rules

- Every identifier uses lower_snake_case (`^[a-z][a-z0-9]*(_[a-z0-9]+)*$`).
- Identifiers are not C names: the generated C names are derived from them following the [embedded C coding guidelines](../../../../../../doc/development_methodology/software_domain/resources/embedded_c_coding_guidelines.md).
- Identifiers shall be unique within their scope, separately for each kind of identifier:

| Identifier | Scope |
|---|---|
| Event, HSM | Project |
| Event parameter | Event |
| State, variable, function, activity | HSM |
| Activity node | Activity |

## Callables and roles

HSMs and activities call two kinds of callables:
- Another activity: modeled in its own document, called with `activity: <id>`.
- Function: written by hand in C, called with `function: <id>`.

Every callable has one of two roles:
- Condition: returns a boolean value. Called by a transition `guard` and by an activity decision node `condition`.
- Action: returns nothing. Called by every other element: `on_entry`, `on_exit`, `initial` and transition `actions`, and activity action nodes (`action`).

Every callable declares its role and every call shall match it:
- An activity declares its `role` in its document.
- A function is declared with its `role` in the `functions` of its HSM.

Every declared function and activity shall be called.

The logic shall be modeled with HSMs and activities. Functions that access the hardware (drivers, peripherals) shall contain no logic, so that they can be replaced on host by implementations that do not use the hardware.

## Project rules

- A project is one application: its HSMs share one event catalog, so an executable contains one project.
- Active object priorities (`priority` in each HSM document) are unique within the project.
- `event_pool_size` is required when any event has parameters, because those events are allocated from the event pool.

## HSM rules

- A state may define `on_entry` and `on_exit` actions, child `states`, an `initial` transition into one of its substates and event `transitions`.
- Transitions reference events of the project event catalog.
- A state defines at most one transition per event.
- A transition without `target` is internal: it consumes the event without changing the active state.
- A transition with `guard` takes its `target` and `actions` when the guard is true and its `else` branch when it is false. Without `else`, a false guard leaves the event unhandled, so it propagates to the parent state.

## Activity rules

- Every node shall be reachable from `initial` and shall reach a final node, so an activity cannot loop forever.
- Every final node of a condition activity defines what the activity `returns` (true or false) when it ends there. Final nodes of an action activity return nothing.
- Activities shall not call each other recursively.

# Glossary

| Term | Definition |
|---|---|
| Project | Tree of documents describing the event catalog and the HSMs of a model. |
| Event catalog | Events shared by all HSMs of a project. |
| HSM | Hierarchical state machine of one active object, with its variables and activities. |
| Activity | Callable modeled as a flow of nodes, from `initial` to a final node, run to completion when called. |
| Callable | Activity or function called by an HSM or activity element. |
| Function | User function written in C, declared by its HSM. |
| Condition | Callable role that returns a boolean value. |
| Action | Callable role that returns nothing. |

# Usage example

The examples run from the repository root, with the [elevator example](../../examples/elevator/project.yaml).

Load and validate a project:

```python
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project

try:
  # The elevator example covers all document kinds.
  project = load_project("sw/ecf/tools/edf_model/examples/elevator/project.yaml")
except ModelError as error:
  print(error)  # First schema or semantic rule violated.
else:
  print([hsm.id for hsm in project.hsms])
```

See the [model loader test](../test/test_model_loader.py) for invalid projects.
