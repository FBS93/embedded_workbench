# Viewer overview

The viewer layer shows a running program in the browser: the diagram of each HSM with its active states highlighted, the log of the events received and the text written by the program. Events are injected from the page with their parameters. It uses the [link layer](../../link/doc/link.md), so the program shall be built with [traces](../../doc/edf_model.md#traces).

| Module | Responsibility |
|---|---|
| [diagram.py](../diagram.py) | Build the diagram of an HSM from the model: rows with stable ids, no geometry. |
| [svg.py](../svg.py) | Render a diagram as SVG deterministically. |
| [server.py](../server.py) | Serve the page and expose the link as a local JSON API. |
| [static/](../static/index.html) | Browser page, plain HTML, CSS and JavaScript without dependencies. |

In the log, injected events are highlighted, and a click on an event shows the state active after it.

## Notation

Diagrams follow a [linear statechart notation](https://www.state-machine.com/linear-statechart-notation): one row per model element, read top-down like the [model YAML](../../model/doc/model.md).

| Row | Element |
|---|---|
| Initial (`●`) | Initial transition and its activities. |
| Rail | State, nested by indentation, with its `entry`, `exit`, `initial` and transition rows. |
| Choice (`◆`) | Guarded transition with its `[guard]` and `[else]` branch rows. |

A transition is drawn as a link from its row to a vertical lane, ending with an arrow at the target row. Links with the same target share a lane. Internal transitions end in a square.

## API

| Request | Description |
|---|---|
| `GET /api/project` | Diagrams and event catalog. |
| `GET /api/state?version=<version>` | Program state. Waits for a change if `version` is the current one. |
| `POST /api/send_event` | Inject the event `event_id` with its `parameters`. |
| `POST /api/restart` | Restart the program. |

Invalid commands return `400` with an `error` message.

# Glossary

| Term | Definition |
|---|---|
| Row | Line of a diagram showing one model element. |
| Lane | Vertical line of a diagram where the links to a target row are drawn. |

# Usage example

The examples run from the repository root, with the [elevator example](../../examples/elevator/project.yaml). The server prints the URL of the page.

Run the program on host:

```bash
python3 -m sw.ecf.tools.edf_model.viewer.server -i sw/ecf/tools/edf_model/examples/elevator/project.yaml -e <executable_path>
```

Follow the program already flashed on target, through its [target serial logging server](../../../../../../tools/run_target_serial_logging_server/run_target_serial_logging_server.md) and its GDB server. The viewer resets the target:

```bash
python3 -m sw.ecf.tools.edf_model.viewer.server -i sw/ecf/tools/edf_model/examples/elevator/project.yaml -t <log_host>:<log_port> <gdb_host>:<gdb_port>
```

Write the SVG diagrams only, without a program:

```bash
python3 -m sw.ecf.tools.edf_model.viewer.svg -i sw/ecf/tools/edf_model/examples/elevator/project.yaml -o diagrams
```

`<executable_path>` is the path of `edf_model_elevator_executable`, built by the [elevator example](../../examples/elevator/generated/CMakeLists.txt).
