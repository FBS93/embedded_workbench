# EDF Model overview

EDF Model describes the behavior of [EDF](../../../event_driven_framework/doc/edf.md) active objects as HSMs written in YAML. It generates their C code and shows the generated program running, on host or on target, while events are injected into it.

The tool is organized in layers:

| Layer | Responsibility |
|---|---|
| [Model](../model/doc/model.md) | YAML authoring format, validation and immutable model types. |
| [Codegen](../codegen/doc/codegen.md) | Generate EDF C code from a model. |
| [Link](../link/doc/link.md) | Follow a running program and inject events into it from Python, used by the viewer and by automated tests of the model. |
| [Viewer](../viewer/doc/viewer.md) | Show the running program and inject events into it from the browser. |

The [examples](../examples/) folder contains example projects, each one with generated code and user code:

| Example | Content |
|---|---|
| [elevator](../examples/elevator/project.yaml) | One active object with composite states and guards. |
| [ping_pong](../examples/ping_pong/project.yaml) | Two active objects exchanging events, with every transition kind. |

Pending work and possible extensions are tracked in [todo.md](todo.md).

## Application integration

The [generated code](../codegen/doc/codegen.md#generated-files) is versioned with the model and built by the application with its own build system. Its `main.c` initializes and runs the application, so the user shall only:

- Generate the code again after each model change.
- Build the generated code following its [build dependencies](../codegen/doc/codegen.md#build-dependencies), together with the user code below.
- Implement the activities declared in `<hsm>_activities.h`.
- Provide the user headers declared in the model `includes`, such as the types of the variables.
- Optionally, implement the callbacks needed by the application, which otherwise keep their default empty implementation: EDF callbacks, such as `EDF_onStartup()` to enable the event sources following the [EDF startup contract](../../../event_driven_framework/doc/edf.md#startup-contract-for-event-sources), and the startup hook of the platform package, such as `System_Init()` in the [STM32F103C8Tx startup](../../../platform/stm32f103c8tx/startup/startup.S).

## Traces

The generated code can send traces of the events received by each HSM and receive injected events. To follow a program with the [link](../link/doc/link.md) or the [viewer](../viewer/doc/viewer.md), the user shall:

- Build all the generated code with `EDF_MODEL_TRACE` defined. Without it, the traces generate no code.
- On target, link an implementation of the [EBF](../../../embedded_base_framework/doc/ebf.md) standard input and output, such as the [STM32F103C8Tx stdio](../../../platform/stm32f103c8tx/stdio/).
- Not register another standard input listener with `EBF_setStdinListener()`, as EBF supports only one.
- Size the event queues and the event pool for the injected events, as EDF asserts when they are full.

Application logs written to the standard output can stay enabled: they are separated from the traces and shown as program output.

Each trace waits until the standard output accepts it, which adds time to every event handled. A program without a standard output implementation asserts at its start.

# Glossary

| Term | Definition |
|---|---|
| Model | YAML documents describing the HSMs of [EDF](../../../event_driven_framework/doc/edf.md) active objects. See [model.md](../model/doc/model.md). |
| Program | Executable built from the generated code and the user code, running on host or on target. |
| Trace | Data sent by the program when an HSM receives an event or enters a state. |

# Usage example

The examples run from the repository root, with the [elevator example](../examples/elevator/project.yaml).

1. Generate the code into the project `output` directory:

```bash
python3 -m sw.ecf.tools.edf_model.codegen.codegen -i sw/ecf/tools/edf_model/examples/elevator/project.yaml
```

2. Build the executable of the [elevator example](../examples/elevator/generated/CMakeLists.txt):

```bash
cmake --build <build> --target edf_model_elevator_executable
```

3. Run it on host and open the printed URL in the browser:

```bash
python3 -m sw.ecf.tools.edf_model.viewer.server -i sw/ecf/tools/edf_model/examples/elevator/project.yaml -e <executable_path>
```

`<executable_path>` is the path of `edf_model_elevator_executable`. To follow a program on target, see the [viewer usage example](../viewer/doc/viewer.md#usage-example).
