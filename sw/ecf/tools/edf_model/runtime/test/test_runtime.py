# ==============================================================================
# @brief Tests of the EDF Model runtime with the example executables.
#
# The executable paths are given by the @c EDF_MODEL_ELEVATOR_EXECUTABLE and
# @c EDF_MODEL_PING_PONG_EXECUTABLE environment variables, set by the CMake
# test. Without them the execution tests are skipped.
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
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import pytest

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.codegen import naming
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.runtime.runtime import ExecutionError
from sw.ecf.tools.edf_model.runtime.runtime import Runtime
from sw.ecf.tools.edf_model.runtime.runtime import get_instance
from sw.ecf.tools.edf_model.runtime.runtime import iter_assignments

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Elevator example project file path.
##
ELEVATOR_PROJECT_PATH = (
  Path(__file__).parents[2] / "examples" / "elevator" / "project.yaml"
)

##
# @brief Elevator executable path, or @c None.
##
ELEVATOR_EXECUTABLE_PATH = os.environ.get("EDF_MODEL_ELEVATOR_EXECUTABLE")

##
# @brief Ping pong example project file path.
##
PING_PONG_PROJECT_PATH = (
  Path(__file__).parents[2] / "examples" / "ping_pong" / "project.yaml"
)

##
# @brief Ping pong executable path, or @c None.
##
PING_PONG_EXECUTABLE_PATH = os.environ.get("EDF_MODEL_PING_PONG_EXECUTABLE")

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Provide a runtime stopped at the first step of the elevator.
#
# @return Runtime generator.
##
@pytest.fixture
def runtime():
  if ELEVATOR_EXECUTABLE_PATH is None:
    pytest.skip("EDF_MODEL_ELEVATOR_EXECUTABLE not set")
  instance = Runtime()
  instance.init(load_project(ELEVATOR_PROJECT_PATH), ELEVATOR_EXECUTABLE_PATH)
  yield instance
  instance.close()


##
# @brief Provide a ping pong runtime run to idle after its start.
#
# @return Runtime generator.
##
@pytest.fixture
def ping_pong_runtime():
  if PING_PONG_EXECUTABLE_PATH is None:
    pytest.skip("EDF_MODEL_PING_PONG_EXECUTABLE not set")
  instance = Runtime()
  instance.init(load_project(PING_PONG_PROJECT_PATH), PING_PONG_EXECUTABLE_PATH)
  instance.play()
  yield instance
  instance.close()


##
# @brief Get the executed steps from a position of the execution log.
#
# @param[in] runtime Runtime.
# @param[in] start Position in the execution log.
# @return Executed steps as text: the HSM, state and event of state steps,
# the node of activity node steps and the function of function steps, with
# the result of conditions.
##
def get_steps(runtime, start=0):
  steps = []
  for entry in runtime.get_execution_log()[start:]:
    step = entry["trace"]
    if step["kind"] == "dispatch":
      steps.append(f"{step['hsm_id']} {step['state_id']} {step['event_id']}")
    elif step["kind"] == "node":
      steps.append(f"node {step['node_id']}")
    elif "result" in step:
      steps.append(f"{step['function_id']} = {step['result']}")
    else:
      steps.append(step["function_id"])
  return steps


##
# @brief Send an event and get the steps it executed.
#
# @param[in] runtime Runtime.
# @param[in] event_id Event identifier.
# @param[in] parameters Parameter values by name, or @c None.
# @return Executed steps as text, as returned by get_steps().
##
def send_and_trace(runtime, event_id, parameters=None):
  start = len(runtime.get_execution_log())
  runtime.send_event(event_id, parameters)
  return get_steps(runtime, start)


##
# @brief Step into until the next step matches the given fields.
#
# @param[in] runtime Runtime.
# @param[in] fields Expected step fields.
# @return Next step.
##
def step_until(runtime, **fields):
  while True:
    step = runtime.get_next_step()
    if step is not None and fields.items() <= step["step"].items():
      return step
    if not runtime.step_into():
      raise AssertionError(f"step not reached: {fields}")


##
# @brief Verify free-running execution of events to completion.
#
# @param[in] runtime Runtime.
##
def test_play(runtime):
  assert runtime.is_paused()
  assert runtime.get_next_step()["step"] == {
    "kind": "dispatch",
    "hsm_id": "elevator",
    "state_id": "operational",
    "event_id": "init",
    "parameters": {},
  }

  assert runtime.play()
  assert not runtime.has_pending_execution()
  assert runtime.get_state("elevator") == {"id": "idle"}
  assert runtime.get_variable("elevator", "doorway_clear") is True
  assert (
    runtime.get_variable("elevator", "direction")
    == "ELEVATOR_TYPES_DIRECTION_UP"
  )

  with pytest.raises(ExecutionError, match=r"expects parameters \['floor'\]"):
    runtime.send_event("request_elevator")

  runtime.send_event("request_elevator", {"floor": 3})
  assert runtime.get_state("elevator") == {"id": "awaiting_destination"}
  assert runtime.get_variable("elevator", "current_floor") == 3

  # A breakpoint pauses the event at its step, until play resumes it.
  runtime.play(lambda step: step.get("function_id") == "move_to_target_floor")
  runtime.send_event("select_destination", {"floor": 1})
  assert runtime.is_paused()
  assert (
    runtime.get_next_step()["step"]["function_id"] == "move_to_target_floor"
  )
  assert runtime.get_variable("elevator", "current_floor") == 3

  runtime.play()
  assert not runtime.has_pending_execution()
  assert runtime.get_variable("elevator", "current_floor") == 1


##
# @brief Verify step debugging through guards, activities and nested calls.
#
# @param[in] runtime Runtime.
##
def test_step_debugging(runtime):
  runtime.play()
  runtime.pause()
  runtime.send_event("request_elevator", {"floor": 2})
  assert runtime.get_next_step()["step"]["parameters"] == {"floor": 2}

  runtime.step_into()
  step = runtime.get_next_step()["step"]
  assert step["function_id"] == "requested_floor_is_current"
  assert step["caller"]["state_id"] == "idle"
  assert step["caller"]["event_id"] == "request_elevator"

  # The elevator is not at floor 2, so the guard function returns false.
  runtime.step_into()
  assert runtime.get_execution_log()[-1]["trace"]["result"] is False

  step_until(runtime, activity_id="choose_direction")
  call_stack = runtime.get_call_stack()
  assert call_stack["step"]["state_id"] == "planning"
  assert call_stack["nested"]["model_id"] == "plan_trip"
  assert call_stack["nested"]["nested"]["model_id"] == "choose_direction"
  assert runtime.get_active_frame() == {
    "runtime": "activity",
    "model_id": "choose_direction",
  }

  runtime.step_out()
  assert runtime.get_active_frame()["model_id"] != "choose_direction"

  # Stepping over the decision runs its condition activity to completion.
  step_until(runtime, node_id="car_is_clear")
  runtime.step_over()
  assert runtime.get_next_step()["step"]["node_id"] == "move_to_target_floor"

  runtime.play()
  assert runtime.get_state("elevator") == {"id": "awaiting_destination"}
  assert runtime.get_variable("elevator", "current_floor") == 2


##
# @brief Verify the event queue and variable writes while paused.
#
# @param[in] runtime Runtime.
##
def test_queue_and_variables(runtime):
  runtime.play()
  runtime.pause()

  # emergency_stop stops at its first step, so request_elevator waits queued.
  runtime.send_event("emergency_stop")
  runtime.send_event("request_elevator", {"floor": 4})
  assert runtime.get_event_queue("elevator") == [
    {"event_id": "request_elevator", "parameters": {"floor": 4}}
  ]

  runtime.play()
  assert runtime.get_state("elevator") == {"id": "emergency"}
  assert runtime.get_variable("elevator", "emergency_active") is True

  runtime.set_variable("elevator", "current_floor", 5)
  assert runtime.get_variable("elevator", "current_floor") == 5


##
# @brief Verify array parameters expand into one assignment per element.
##
def test_array_assignments():
  assert list(iter_assignments("e->n", 3)) == [("e->n", 3)]
  assert list(iter_assignments("e->m", [[1, 2], [3, 4]])) == [
    ("e->m[0][0]", 1),
    ("e->m[0][1]", 2),
    ("e->m[1][0]", 3),
    ("e->m[1][1]", 4),
  ]


##
# @brief Verify the start and the transition kinds follow the EDF order.
#
# @param[in] ping_pong_runtime Runtime.
##
def test_transitions(ping_pong_runtime):
  runtime = ping_pong_runtime
  # Initial actions, then entry and initial transition from the top level.
  assert get_steps(runtime) == [
    "prepare",
    "player playing entry",
    "start_playing",
    "player playing init",
    "toggle_ready",
    "player serving entry",
    "start_serving",
  ]
  assert runtime.get_state("player") == {"id": "serving"}

  # Self transition: exit and entry of the same state.
  assert send_and_trace(runtime, "retry") == [
    "player serving retry",
    "player serving exit",
    "stop_serving",
    "player serving entry",
    "start_serving",
  ]

  # Guard taken between sibling states.
  assert send_and_trace(runtime, "pause") == [
    "player serving pause",
    "is_ready = True",
    "player serving exit",
    "stop_serving",
    "player rallying entry",
    "start_rallying",
  ]

  # Condition activity guard, then a false guard taking its else branch.
  assert send_and_trace(runtime, "hit") == [
    "player rallying hit",
    "node score_is_even",
    "is_score_even = True",
    "player rallying exit",
    "stop_rallying",
    "player serving entry",
    "start_serving",
  ]
  send_and_trace(runtime, "hit")
  runtime.set_variable("player", "score", 1)
  assert send_and_trace(runtime, "hit") == [
    "player rallying hit",
    "node score_is_even",
    "is_score_even = False",
    "node add_bonus",
    "add_point",
    "toggle_ready",
    "player rallying exit",
    "stop_rallying",
    "player rallying entry",
    "start_rallying",
  ]

  # Transition to an ancestor, which takes its initial transition again.
  assert send_and_trace(runtime, "reset") == [
    "player rallying reset",
    "player rallying exit",
    "stop_rallying",
    "player playing init",
    "toggle_ready",
    "player serving entry",
    "start_serving",
  ]

  # A false guard without else returns the event to the parent state, whose
  # transition exits the active state up to the top-level state.
  runtime.set_variable("player", "ready", False)
  assert send_and_trace(runtime, "pause") == [
    "player serving pause",
    "is_ready = False",
    "player playing pause",
    "player serving exit",
    "stop_serving",
    "player playing exit",
    "stop_playing",
    "player resting entry",
    "start_resting",
    "player resting init",
    "player stretching entry",
    "start_stretching",
  ]

  # Transition to a descendant of the source.
  assert send_and_trace(runtime, "reset") == [
    "player resting reset",
    "player stretching entry",
    "start_stretching",
  ]


##
# @brief Verify events between active objects, free-running and stepping.
#
# @param[in] ping_pong_runtime Runtime.
##
def test_active_objects(ping_pong_runtime):
  runtime = ping_pong_runtime
  runtime.send_event("pause")
  runtime.send_event("pause")
  assert runtime.get_state("player") == {"id": "stretching"}

  # send_ping publishes ping to the partner, which replies with pong.
  assert send_and_trace(runtime, "swap", {"points": 2}) == [
    "player resting swap",
    "send_ping",
    "player resting exit",
    "stop_resting",
    "player playing entry",
    "start_playing",
    "player rallying entry",
    "start_rallying",
    "partner waiting ping",
    "send_pong",
    "player rallying pong",
    "add_point",
  ]
  assert runtime.get_state("player") == {"id": "rallying"}
  assert runtime.get_variable("player", "score") == 1
  assert runtime.get_variable("partner", "pings") == 1

  # Stepping follows the dispatch of each active object.
  runtime.send_event("reset")
  runtime.send_event("pause")
  runtime.pause()
  runtime.send_event("swap", {"points": 3})
  hsm_ids = []
  while runtime.has_pending_execution():
    hsm_ids.append(runtime.get_next_step()["step"]["hsm_id"])
    runtime.step_into()
  # A preemptive core steps the partner inside the publish of send_ping.
  assert hsm_ids.count("partner") == 2
  assert hsm_ids[-2:] == ["player", "player"]
  assert runtime.get_variable("player", "score") == 2
  assert runtime.get_variable("partner", "pings") == 2


##
# @brief Verify that a dispatch in another state than the one where the model
# left the HSM is detected.
#
# @param[in] ping_pong_runtime Runtime.
##
def test_model_alignment(ping_pong_runtime):
  runtime = ping_pong_runtime
  hsm = f"{get_instance('player')}.super.super"
  source = naming.get_active_object_source("player")
  handler = naming.get_state_handler("resting")
  runtime.evaluate(f"{hsm}.current_state = '{source}'::{handler}")
  with pytest.raises(ExecutionError, match="the model left it in 'serving'"):
    runtime.send_event("pause")
