# ==============================================================================
# @brief Tests of the link of EDF Model with the example executables.
#
# @copyright
# Copyright (c) 2026 FBS93.
# See the LICENSE file of this project for license details.
# This notice shall be retained in all copies or substantial portions
# of the software.
#
# @warning
# This software is provided "as is", without any express or implied warranty.
# The user assumes all responsibility for its use and any consequences.
# ==============================================================================

# ==============================================================================
# IMPORTS
# ==============================================================================

# ------------------------------------------------------------------------------
# Standard library imports
# ------------------------------------------------------------------------------
import os
import signal
import socket
import struct
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import pytest

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.link import channel
from sw.ecf.tools.edf_model.link import protocol
from sw.ecf.tools.edf_model.link.channel import ProcessChannel
from sw.ecf.tools.edf_model.link.channel import TargetChannel
from sw.ecf.tools.edf_model.link.link import STATUS_RUNNING
from sw.ecf.tools.edf_model.link.link import STATUS_STOPPED
from sw.ecf.tools.edf_model.link.link import STATUS_WAITING
from sw.ecf.tools.edf_model.link.link import Link
from sw.ecf.tools.edf_model.link.link import LinkError
from sw.ecf.tools.edf_model.model.model_loader import load_project

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Directory of the example projects.
##
EXAMPLES_DIR = Path(__file__).parents[3] / "examples"

##
# @brief Parameters of the swap event of the ping pong example.
##
SWAP_PARAMETERS = {"points": 2, "offset": -300, "factors": [0.5, -2.0]}

##
# @brief Events injected into the ping pong example, with the resulting log.
#
# Each log entry holds the HSM, the event, whether it is injected and the
# active states before and after it.
##
PING_PONG_STEPS = (
  # Self transition.
  ("retry", None, [("player", "retry", True, "serving", "serving")]),
  # Guarded transition with a true guard.
  ("pause", None, [("player", "pause", True, "serving", "rallying")]),
  # Transition to an ancestor, followed by its initial transition.
  ("reset", None, [("player", "reset", True, "rallying", "serving")]),
  # Guarded transition with a false guard, handled by the parent state.
  ("pause", None, [("player", "pause", True, "serving", "stretching")]),
  # Transition of the parent state to one of its substates.
  ("reset", None, [("player", "reset", True, "stretching", "stretching")]),
  # Event not handled in the active state.
  ("hit", None, [("player", "hit", True, "stretching", "stretching")]),
  # Transition to another branch, exchanging events between active objects.
  (
    "swap",
    SWAP_PARAMETERS,
    [
      ("player", "swap", True, "stretching", "rallying"),
      ("partner", "ping", False, "waiting", "waiting"),
      ("player", "pong", False, "rallying", "rallying"),
    ],
  ),
  # Same event, now injected: internal transition.
  ("pong", None, [("player", "pong", True, "rallying", "rallying")]),
)

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Open a link with an example running on host.
#
# @param[in] example Example directory name.
# @return Link with the program started.
##
def open_example(example):
  project = load_project(EXAMPLES_DIR / example / "project.yaml")
  executable = os.environ[f"EDF_MODEL_{example.upper()}_EXECUTABLE"]
  link = Link(project, partial(ProcessChannel, executable))
  assert link.wait(lambda: link.status == STATUS_RUNNING)
  return link


##
# @brief Provide a link with an example, closed at the end of the test.
#
# @param[in] request Test request, whose parameter is the example name.
# @return Generator of the link.
##
@pytest.fixture
def link(request):
  link = open_example(request.param)
  yield link
  link.close()


##
# @brief Get the log without parameters.
#
# @param[in] link Link.
# @return HSM, event, whether it is injected, source and target of each entry.
##
def get_log(link):
  return [
    (
      entry.hsm_id,
      entry.event_id,
      entry.is_injected,
      entry.source,
      entry.target,
    )
    for entry in link.get_log()
  ]


##
# @brief Verify an injected event and the internal events that follow it.
#
# @param[in] link Link with the elevator example.
##
@pytest.mark.parametrize("link", ["elevator"], indirect=True)
def test_elevator(link):
  assert get_log(link) == [("elevator", None, False, None, "idle")]

  link.send_event("request_elevator", {"floor": 3})
  assert link.wait(lambda: link.get_state("elevator") == "awaiting_destination")
  assert get_log(link)[1:] == [
    ("elevator", "request_elevator", True, "idle", "planning"),
    ("elevator", "trip_ready", False, "planning", "travelling"),
    ("elevator", "arrived", False, "travelling", "doors"),
    ("elevator", "doors_ready", False, "doors", "awaiting_destination"),
  ]
  assert link.get_log()[1].parameters == {"floor": 3}

  # An internal transition keeps the state and its effect is seen later.
  link.send_event("doorway_changed", {"clear": False})
  link.send_event("select_destination", {"floor": "1"})
  assert link.wait(lambda: link.get_state("elevator") == "blocked")


##
# @brief Verify every kind of transition with several active objects.
#
# @param[in] link Link with the ping pong example.
##
@pytest.mark.parametrize("link", ["ping_pong"], indirect=True)
def test_ping_pong(link):
  expected = [
    ("player", None, False, None, "serving"),
    ("partner", None, False, None, "waiting"),
  ]
  assert get_log(link) == expected

  for event_id, parameters, entries in PING_PONG_STEPS:
    link.send_event(event_id, parameters)
    expected.extend(entries)
    assert link.wait(lambda: get_log(link) == expected), get_log(link)

  swap = next(item for item in link.get_log() if item.event_id == "swap")
  assert swap.parameters == SWAP_PARAMETERS


##
# @brief Verify many events are all traced.
#
# @param[in] link Link with the ping pong example.
##
@pytest.mark.parametrize("link", ["ping_pong"], indirect=True)
def test_burst(link):
  count = 1000
  for index in range(count):
    link.send_event("retry")
    # Let the event queue drain.
    assert link.wait(lambda: len(link.log) == index + 3)

  assert all(entry.is_injected for entry in link.get_log()[2:])


##
# @brief Verify the events that cannot be injected are rejected.
#
# @param[in] link Link with the elevator example.
##
@pytest.mark.parametrize("link", ["elevator"], indirect=True)
def test_invalid_event(link):
  with pytest.raises(LinkError, match="unknown event 'missing'"):
    link.send_event("missing")
  with pytest.raises(LinkError, match="expected parameters: floor"):
    link.send_event("request_elevator")
  with pytest.raises(LinkError, match="invalid value of floor"):
    link.send_event("request_elevator", {"floor": 256})


##
# @brief Verify the program end is reported and the link can be restarted.
#
# @param[in] link Link with the elevator example.
##
@pytest.mark.parametrize("link", ["elevator"], indirect=True)
def test_restart(link):
  link.channel.process.kill()
  assert link.wait(lambda: link.status == STATUS_STOPPED)
  with pytest.raises(LinkError, match="not running"):
    link.send_event("reset")

  link.restart()
  assert link.wait(lambda: link.status == STATUS_RUNNING)
  assert get_log(link) == [("elevator", None, False, None, "idle")]


##
# @brief Verify the link can be restarted while a program that does not read its
# input blocks a send.
#
# @param[in] link Link with the elevator example.
##
@pytest.mark.parametrize("link", ["elevator"], indirect=True)
def test_restart_blocked_program(link):
  link.channel.process.send_signal(signal.SIGSTOP)

  def send_events():
    with pytest.raises(LinkError):
      while True:
        link.send_event("reset")

  with ThreadPoolExecutor() as executor:
    sender = executor.submit(send_events)
    with pytest.raises(TimeoutError):
      sender.result(timeout=1)
    link.restart()
    sender.result(timeout=10)
  assert link.wait(lambda: link.status == STATUS_RUNNING)


##
# @brief Verify a program that cannot be reached is reported.
##
def test_unreachable_program():
  project = load_project(EXAMPLES_DIR / "elevator" / "project.yaml")
  with pytest.raises(LinkError, match="cannot reach the program"):
    Link(project, partial(ProcessChannel, "missing"))


##
# @brief Verify the start, reset and text of a program behind a TCP server.
#
# The test plays the program, as the logging server of a target does. The GDB
# executable is replaced, as there is no target to reset.
#
# @param[in] monkeypatch Fixture replacing the GDB executable.
##
def test_target(monkeypatch):
  project = load_project(EXAMPLES_DIR / "elevator" / "project.yaml")
  signature = project.get_signature()

  # The three event parameters are a byte.
  layout = (protocol.KIND_UNSIGNED, 1, 0, 1)
  parameters = 3 * protocol.encode_frame(
    struct.pack("<BBHHH", protocol.FRAME_PARAMETER, *layout)
  )

  def build_start(value):
    start = struct.pack("<BI", protocol.FRAME_START, value)
    return protocol.encode_frame(start) + parameters

  ready = protocol.encode_frame(bytes([protocol.FRAME_READY]))
  idle = protocol.encode_frame(bytes([protocol.FRAME_STATE, 0, 1]))
  event = protocol.encode_frame(struct.pack("<BBBH", 4, 0, 1, 8))

  with socket.create_server(("127.0.0.1", 0)) as server:
    address = server.getsockname()
    open_channel = partial(TargetChannel, address, address)

    monkeypatch.setattr(channel, "GDB", "false")
    with pytest.raises(LinkError, match="cannot reset the target"):
      Link(project, open_channel)
    server.accept()[0].close()

    monkeypatch.setattr(channel, "GDB", "true")
    link = Link(project, open_channel)
    program, _ = server.accept()
    with program:
      # Traces of a program that was already running are discarded.
      program.sendall(event + b"boot\n" + build_start(signature) + idle)
      assert link.wait(lambda: link.get_state("elevator") == "idle")
      assert link.get_status() == (STATUS_WAITING, "")
      with pytest.raises(LinkError, match="not running"):
        link.send_event("reset")

      # Text not followed by a frame is also shown.
      program.sendall(ready + event + b"assert")
      assert link.wait(lambda: link.get_output() == "boot\nassert")
      assert link.get_status() == (STATUS_RUNNING, "")

      link.send_event("reset")
      injected = protocol.encode_frame(struct.pack("<H", 8))
      assert program.recv(len(injected), socket.MSG_WAITALL) == injected

      # A reset keeps the log of the previous execution.
      program.sendall(build_start(signature) + idle + ready + event)
      assert link.wait(lambda: len(link.log) == 4)
      assert get_log(link)[2:] == [
        ("elevator", None, False, None, "idle"),
        ("elevator", "reset", False, "idle", "idle"),
      ]

      # The start of a reset is lost, and the next reset is followed again.
      program.sendall(parameters + ready)
      assert link.wait(lambda: link.status == STATUS_STOPPED)
      assert "traces were lost" in link.get_status()[1]
      program.sendall(build_start(signature) + idle + ready)
      assert link.wait(lambda: link.status == STATUS_RUNNING)

      # The program is replaced by one of another model.
      program.sendall(build_start(signature ^ 1) + idle + ready)
      assert link.wait(lambda: link.status == STATUS_STOPPED)
      assert "not generated from the current model" in link.get_status()[1]
    link.close()
