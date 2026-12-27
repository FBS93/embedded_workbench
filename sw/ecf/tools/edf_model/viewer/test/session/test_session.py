# ==============================================================================
# @brief Tests of the EDF Model viewer session and server with the elevator
# executable.
#
# The executable path is given by the @c EDF_MODEL_ELEVATOR_EXECUTABLE
# environment variable, set by the CMake test. Without it the tests are
# skipped.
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
import json
import os
import socket
import threading
import urllib.request
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import pytest

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.viewer.server import ViewerServer
from sw.ecf.tools.edf_model.viewer.session import Session

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Elevator example project file path.
##
ELEVATOR_PROJECT_PATH = (
  Path(__file__).parents[3] / "examples" / "elevator" / "project.yaml"
)

##
# @brief Elevator executable path, or @c None.
##
EXECUTABLE_PATH = os.environ.get("EDF_MODEL_ELEVATOR_EXECUTABLE")

##
# @brief Call of the plan_trip activity from the planning entry.
##
PLAN_TRIP_CALL = "elevator/state/planning/entry/call/0"

##
# @brief Breakpoint on the target_is_above_current call of the choose_direction
# activity, called by plan_trip. A user function has code in every build.
##
TARGET_IS_ABOVE_CALL = (
  "elevator/choose_direction/node/target_is_above/then/call/0"
)

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Provide a session stopped at the first step of the elevator.
#
# @return Session generator.
##
@pytest.fixture
def session():
  if EXECUTABLE_PATH is None:
    pytest.skip("EDF_MODEL_ELEVATOR_EXECUTABLE not set")
  instance = Session(load_project(ELEVATOR_PROJECT_PATH), EXECUTABLE_PATH)
  yield instance
  instance.close()


##
# @brief Verify breakpoints stop a played event and highlights follow it.
#
# @param[in] session Session.
##
def test_breakpoints_and_highlights(session):
  session.play()
  highlights = session.get_state()["highlights"]
  assert highlights["active"] == [
    "elevator/state/idle",
    "elevator/state/operational",
  ]
  assert highlights["current"] == []
  # The state focus adds the targets of the transitions of the active states.
  assert "elevator/state/servicing" in highlights["state_focus"]

  session.toggle_breakpoint(TARGET_IS_ABOVE_CALL)
  session.send_event("request_elevator", {"floor": 2})
  state = session.get_state()
  assert not state["playing"]
  assert state["traces"][-1]["events"][0]["text"] == "request_elevator(floor=2)"
  assert state["log"][state["traces"][-1]["start"]]["ids"] == [
    "elevator/state/idle/on/request_elevator"
  ]
  assert state["call_stack"][-1]["text"] == (
    "elevator: target_is_above_current()"
  )
  assert TARGET_IS_ABOVE_CALL in state["highlights"]["current"]
  assert PLAN_TRIP_CALL in state["highlights"]["frames"]
  # The elevator is not at floor 2, so only the else branch is in the trace.
  assert (
    "elevator/state/idle/on/request_elevator/else"
    in (state["highlights"]["trace"])
  )

  session.enable_breakpoint(TARGET_IS_ABOVE_CALL, False)
  session.play()
  state = session.get_state()
  assert state["hsms"][0]["state"] == "awaiting_destination"
  trace = state["highlights"]["trace"]
  assert TARGET_IS_ABOVE_CALL in trace
  assert "elevator/state/idle/on/request_elevator/then" not in trace
  assert (
    "elevator/state/awaiting_destination"
    in (state["highlights"]["trace_focus"])
  )

  session.remove_breakpoint(TARGET_IS_ABOVE_CALL)
  assert session.get_state()["breakpoints"] == []


##
# @brief Verify the breakpoint list order and the session reset.
#
# @param[in] session Session.
##
def test_breakpoint_order_and_reset(session):
  session.toggle_breakpoint(PLAN_TRIP_CALL)
  session.toggle_breakpoint("elevator/state/idle/on/request_elevator")
  session.move_breakpoint("elevator/state/idle/on/request_elevator", 0)
  assert [item["id"] for item in session.get_state()["breakpoints"]] == [
    "elevator/state/idle/on/request_elevator",
    PLAN_TRIP_CALL,
  ]

  session.play()
  session.reset()
  state = session.get_state()
  assert state["pending"] and state["log"] == []
  assert state["traces"] == [{"start": 0, "events": []}]
  assert len(state["breakpoints"]) == 2


##
# @brief Verify the server serves the page and runs session commands.
#
# @param[in] session Session.
##
def test_server(session):
  server = ViewerServer(session)
  thread = threading.Thread(target=server.serve_forever)
  thread.start()
  try:
    url = server.get_url()
    # Browsers keep idle connections open, which shall not block the page.
    with (
      socket.create_connection(server.server_address),
      urllib.request.urlopen(url, timeout=10) as response,
    ):
      assert b"EDF Model" in response.read()

    request = urllib.request.Request(
      f"{url}api/play", data=b"{}", headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request) as response:
      assert json.load(response)["hsms"][0]["state"] == "idle"
  finally:
    server.shutdown()
    server.server_close()
    thread.join()
