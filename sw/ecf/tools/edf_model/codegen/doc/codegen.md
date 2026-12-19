# Codegen overview

The codegen layer generates [EDF](../../../../event_driven_framework/doc/edf.md) C code from a validated project. The generated code contains no instrumentation, so the same sources are used both to validate the model and in the final product.

[codegen.py](../codegen.py) renders the [templates](../templates/) and formats the result with the workspace [clang-format configuration](../../../../../../.clang-format). [naming.py](../naming.py) is the single source of the generated names, also used by the [runtime layer](../../runtime/doc/runtime.md) to locate generated symbols.

## Generated files

The files are written to the project `output` directory, with the headers of each module in `inc` and its sources in `src`:

```text
<output>/
├── main.c                Entry point of the executable.
├── events/               Events of the project, shared by all active objects.
│   ├── inc/
│   └── src/
└── <hsm>/                One directory per HSM with its modules.
    ├── inc/
    └── src/
```

Generation writes the files generated from the model, overwriting the existing ones, and keeps any other file of the `output` directory, also the ones of a removed or renamed HSM. Generated files shall not be edited: the model is changed and the code generated again. The generated code is meant to be versioned with the model.

## Generated modules

| Module | Content | Visibility |
|---|---|---|
| `events` | Signal enumeration from `EDF_HSM_USER_SIGNAL` to `EVENTS_LAST_SIG`, parameter structs of the events with parameters and immutable instances of the events without parameters. | Public, shared by all active objects. |
| `<hsm>` | Active object struct (base active object and variables) and its init function, which initializes and starts the active object. The HSM handlers are module-scope. | Public: the only interface of the active object. |
| `<hsm>_activities` | One function per activity. Generated only if the HSM has activities. | Internal, exposed for validation. |
| `<hsm>_functions` | Prototypes of the user functions. Generated only if the HSM declares functions. | Internal, implemented by the user. |
| `main` | Entry point of the executable: initializes EDF and every active object from the model sizes and priorities and runs EDF. | Executable only, the same to validate the model and in the final product. |

## Build dependencies

The generated files include each other by file name. Each part of the generated code is built from these files:

| Part | Sources | Include directories | Depends on |
|---|---|---|---|
| Events | `events/src/events.c` | `events/inc` | [EDF](../../../../event_driven_framework/doc/edf.md) and the user headers of the project `includes`. |
| Each HSM | `<hsm>/src/<hsm>.c`, and `<hsm>/src/<hsm>_activities.c` if the HSM has activities. | `<hsm>/inc` | Events, EDF, [EAF](../../../../embedded_assert_framework/doc/eaf.md), [EMF](../../../../embedded_middleware_framework/doc/emf.md), the user headers of the HSM `includes` and the user functions. |
| Main | `main.c` | | Events, every HSM, EDF and EMF. |

## Naming

Names follow the [embedded C coding guidelines](../../../../../../doc/development_methodology/software_domain/resources/embedded_c_coding_guidelines.md), with the module name as prefix. For the [elevator example](../../examples/elevator/project.yaml) HSM `elevator`, with its variable `current_floor`, state `operational`, activity `plan_trip`, function `open_doors`, event `request_elevator` with parameter `floor` and event `reset` without parameters:

| Element | Name |
|---|---|
| Signal | `EVENTS_REQUEST_ELEVATOR_SIG` |
| Event parameters struct | `events_requestElevatorEvent_t` |
| Immutable event | `events_resetEvent` |
| Active object type | `elevator_t` |
| Init function | `elevator_init()` |
| State handler | `operationalState()` |
| Activity function | `elevatorActivities_planTrip()` |
| User function | `elevatorFunctions_openDoors()` |
| Variable | `current_floor` member of `elevator_t` |
| Event parameter | `floor` member of `events_requestElevatorEvent_t` |

## Generated behavior

- `<hsm>_init()` sets the variables to their default values, initializes and starts the active object with the given priority, queue and stack. Starting it runs the top-level initial transition, which subscribes the active object to every event used by its transitions before entering the initial state.
- User functions and activities receive the active object (`me`) and the event being handled (`e`). In entry, exit and initial transitions `e` is an EDF reserved event without parameters, and in the top-level initial transition it is `NULL`. Only transitions and guards can read event parameters.
- Conditions return `bool` and actions return nothing.
- A guard without `else` that evaluates to false returns the event to the parent state.
- An activity runs its nodes in a loop from the initial node until a final node, which sets its return value for condition activities.

# Glossary

| Term | Definition |
|---|---|
| Model code | Code generated from the model, the same to validate the model and in the final product. |
| Module | Set of `.c` and `.h` files sharing the same base name. |
| User function | [Function](../../model/doc/model.md#callables-and-roles) declared by an HSM and implemented by the user. |

# Usage example

The examples run from the repository root, with the [elevator example](../../examples/elevator/project.yaml).

Generate the code (`-o <output_dir>` overrides the project output directory):

```bash
python3 -m sw.ecf.tools.edf_model.codegen.codegen -i sw/ecf/tools/edf_model/examples/elevator/project.yaml
```

Check that the generated code is up to date, without writing it. It lists the missing or outdated files and fails if there is any:

```bash
python3 -m sw.ecf.tools.edf_model.codegen.codegen -i sw/ecf/tools/edf_model/examples/elevator/project.yaml -c
```

See the elevator [generated code](../../examples/elevator/generated/), the [codegen test](../test/codegen/src/test_codegen.c) and the [application integration](../../doc/edf_model.md#application-integration).
