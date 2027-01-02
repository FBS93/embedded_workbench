# Link overview

The link layer follows a program built with [traces](../../doc/edf_model.md#traces) and injects events into it. It works in the same way on host and on target.

| Module | Responsibility |
|---|---|
| [link.py](../link.py) | Active states, event log, program text and event injection. |
| [protocol.py](../protocol.py) | Frames and conversion of the event parameters. |
| [channel.py](../channel.py) | Transport: `ProcessChannel` runs an executable on host and `TargetChannel` connects to the [target serial logging server](../../../../../../tools/run_target_serial_logging_server/run_target_serial_logging_server.md) and resets the target through its GDB server. |

## API

| `Link` method | Description |
|---|---|
| `Link(project, open_channel)` | Start the program and follow it. |
| `send_event(event_id, parameters)` | Inject an event with its parameters by name. |
| `get_state(hsm_id)` | Active state of an HSM. |
| `get_log()` | Events received by the HSMs, each one with its parameters, its origin (injected or internal) and the active state before and after it. |
| `get_output()` | Text written by the program. |
| `get_status()` | Status and error text. |
| `wait(condition, timeout)` | Wait until a condition is met. |
| `restart()` | Restart the program and discard the log. |
| `close()` | End the program on host, or the connection to the target. |

Errors raise `LinkError`.

## Program status

| Status | Meaning |
|---|---|
| `waiting` | The program has not started yet, or it has no traces. |
| `running` | The program accepts events. |
| `stopped` | The program ended, the connection was lost, some traces were lost or the program was not generated from the current model. A target that is reset is followed again. |

An assert is only visible if the user `EAF_onError()` writes it to the standard output. Otherwise, the program just stops replying.

## Protocol

Each message is sent as `0x00 COBS(message + CRC-16) 0x00`, so it can be separated from the program text. Values are little-endian, and events, HSMs and states are identified by their position in the model.

| Program message | Fields |
|---|---|
| 1: start | Model signature (`u32`) |
| 2: parameter, in model order | Kind (`u8`), element size (`u16`), offset (`u16`), size (`u16`) |
| 3: ready | |
| 4: event received | HSM (`u8`), active state (`u8`), event (`u16`), parameters |
| 5: state entered | HSM (`u8`), state (`u8`) |

The only message sent to the program is an injected event: event (`u16`) and parameters. The parameters are the bytes of the C struct, whose layout is described by the program at its start. Parameters that are not booleans, numbers or arrays of them, such as structs, are given as hexadecimal bytes.

# Glossary

| Term | Definition |
|---|---|
| Injected event | Event sent to the program through the link. |
| Internal event | Event published by the program itself. |
| Model signature | Checksum of the events, HSMs and states of the model. |

# Usage example

The examples run from the repository root, with the [elevator example](../../examples/elevator/project.yaml).

Run a program on host and send it an event:

```python
from functools import partial

from sw.ecf.tools.edf_model.link.channel import ProcessChannel
from sw.ecf.tools.edf_model.link.link import STATUS_RUNNING
from sw.ecf.tools.edf_model.link.link import Link
from sw.ecf.tools.edf_model.model.model_loader import load_project

project = load_project("sw/ecf/tools/edf_model/examples/elevator/project.yaml")
link = Link(project, partial(ProcessChannel, "<executable_path>"))
link.wait(lambda: link.get_status()[0] == STATUS_RUNNING)
link.send_event("request_elevator", {"floor": 3})
link.wait(lambda: link.get_state("elevator") == "awaiting_destination")
print(link.get_log())
link.close()
```

`<executable_path>` is the path of `edf_model_elevator_executable`, built by the [elevator example](../../examples/elevator/generated/CMakeLists.txt). See the [link test](../test/link/test_link.py).
