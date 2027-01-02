# Model overview

The model layer defines the YAML authoring format of an [EDF Model](../../doc/edf_model.md) project, validates it and exposes it as immutable data types ([model_types.py](../model_types.py)) to the upper layers.

[model_loader.py](../model_loader.py) parses each YAML document (rejecting duplicated keys), validates it against its schema and then validates the rules below that a schema cannot express. Any failure raises `ModelError` with the file path and the location of the problem.

## Documents

A project is a project document and the HSM documents it references. Each document is identified by its `kind`, and its schema defines its fields:

| Kind | Content | Schema |
|---|---|---|
| `project` | Event catalog shared by all HSMs, generated code settings and its HSMs. | [project.schema.json](../schema/project.schema.json) |
| `hsm` | One active object HSM: execution settings, variables and state hierarchy. | [hsm.schema.json](../schema/hsm.schema.json) |

Shared definitions live in [common.schema.json](../schema/common.schema.json). Paths are relative to the referencing document. Adding `# yaml-language-server: $schema=<schema path>` as the first line of a document enables editor validation and completion.

Types and default values are not interpreted: they are written as is in the [generated C code](../../codegen/doc/codegen.md), so any C type can be used, including the user types declared in the `includes` headers. Variables without default value start at zero.

## Naming rules

- Every identifier uses lower_snake_case, with each word starting with a letter (`^[a-z][a-z0-9]*(_[a-z][a-z0-9]*)*$`), so that different identifiers have different C names.
- Identifiers are not C names: the generated C names are derived from them following the [embedded C coding guidelines](../../../../../../doc/development_methodology/software_domain/resources/embedded_c_coding_guidelines.md). Only variables and event parameters keep their name, so they cannot be C keywords, `bool`, `true`, `false` or `super`.
- Identifiers shall be unique within their scope, separately for each kind of identifier:

| Identifier | Scope |
|---|---|
| Event, HSM | Project |
| Event parameter | Event |
| State, variable | HSM |

- An HSM gives its name to a header, so it shall not match the name of any other header of the application, such as the generated `events` and `trace`.

## Project rules

- A project is one application: its HSMs share one event catalog, so an executable contains one project.
- Active object priorities (`priority` in each HSM document) are unique within the project.
- `event_pool_size` is required when any event has parameters, because those events are allocated from the event pool.

## HSM rules

- A state may define `on_entry` and `on_exit` activities, child `states`, an `initial` transition into one of its substates and event `transitions`.
- Every state shall be entered by some path of transitions from the initial state.
- Transitions reference events of the project event catalog.
- A state defines at most one transition per event.
- A transition without `target` is internal: it consumes the event without changing the active state.
- A transition with `guard` takes its `target` and `activities` when the guard is true and its `else` branch when it is false. Without `else`, a false guard leaves the event unhandled, so it propagates to the parent state.

## Activities

`on_entry`, `on_exit`, `activities` and `guard` are the names of [activities](../../codegen/doc/codegen.md#generated-behavior), functions written in C by the user. A guard returns a boolean value and any other activity returns nothing, so an activity cannot be used as both.

Activities that access the hardware should be implemented in their own source files, without logic, so that they can be replaced on host.

# Glossary

| Term | Definition |
|---|---|
| Project | Documents describing the event catalog and the HSMs of an application. |
| Event catalog | Events shared by all HSMs of a project. |
| HSM | Hierarchical state machine of one active object, with its variables. |
| Activity | User function called by an HSM when a state is entered or left, or when a transition is evaluated or taken. |
| Guard | Activity selecting the branch of a transition. |

# Usage example

The examples run from the repository root, with the [elevator example](../../examples/elevator/project.yaml).

Load and validate a project:

```python
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project

try:
  project = load_project("sw/ecf/tools/edf_model/examples/elevator/project.yaml")
except ModelError as error:
  print(error)  # First schema or semantic rule violated.
else:
  print([hsm.id for hsm in project.hsms])
```

See the [model loader test](../test/test_model_loader.py) for invalid projects.
