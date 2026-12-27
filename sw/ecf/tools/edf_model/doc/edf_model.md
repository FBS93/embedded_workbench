# EDF Model overview

EDF Model describes [EDF](../../../event_driven_framework/doc/edf.md) active object behavior as text models (HSMs and activities in YAML) that can be executed, visualized and turned into EDF C code.

The tool is organized in layers, each one depending only on the layers below it:

| Layer | Responsibility |
|---|---|
| [Model](../model/doc/model.md) | YAML authoring format, validation and immutable model types. |
| [Codegen](../codegen/doc/codegen.md) | Generate EDF C code from a model. |
| [Runtime](../runtime/doc/runtime.md) | Execute the generated C code under gdb, exposing it through a model-level Python API used by the viewer and by automated tests of the model. |
| [Viewer](../viewer/doc/viewer.md) | Visualize and debug model execution in the browser. |

The [examples](../examples/) folder contains example projects, each one with generated code and user code:

| Example | Content |
|---|---|
| [elevator](../examples/elevator/project.yaml) | One active object with composite states, guards and nested activities. |
| [ping_pong](../examples/ping_pong/project.yaml) | Two active objects exchanging events, with every transition kind. |

Pending work and possible extensions are tracked in [todo.md](todo.md).

## Application integration

The [generated code](../codegen/doc/codegen.md#generated-files) is versioned with the model and built by the application with its own build system. Its `main.c` initializes and runs the application, so the user shall only:

- Generate the code again after each model change.
- Build the generated code following its [build dependencies](../codegen/doc/codegen.md#build-dependencies), together with the user code below.
- Link the executable that validates the model without removing unused code, such as with `-Wl,--no-gc-sections`, so that the [runtime](../runtime/doc/runtime.md) can send every event.
- Implement the user functions declared in `<hsm>_functions.h`. Functions that access the hardware are implemented in their own source files, so that each platform builds its own implementation, as [functions that access the hardware contain no logic](../model/doc/model.md#callables-and-roles).
- Provide the user headers declared in the model `includes`, such as the types of the variables.
- Optionally, implement the callbacks needed by the application, which otherwise keep their default empty implementation: EDF callbacks, such as `EDF_onStartup()` to enable the event sources following the [EDF startup contract](../../../event_driven_framework/doc/edf.md#startup-contract-for-event-sources), and the startup hook of the platform package, such as `System_Init()` in the [STM32F103C8Tx startup](../../../platform/stm32f103c8tx/startup/startup.S).

# Glossary

| Term | Definition |
|---|---|
| Model | Tree of YAML documents describing the behavior of [EDF](../../../event_driven_framework/doc/edf.md) active objects. See [model.md](../model/doc/model.md). |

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

3. Execute and debug the model in the browser:

```bash
python3 -m sw.ecf.tools.edf_model.viewer.server -i sw/ecf/tools/edf_model/examples/elevator/project.yaml -e <executable_path>
```

`<executable_path>` is the path of `edf_model_elevator_executable`. To build an application from a model, see [Application integration](#application-integration).
