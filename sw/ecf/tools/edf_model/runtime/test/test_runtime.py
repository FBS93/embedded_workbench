# ==============================================================================
# @brief Tests of the EDF Model runtime with the elevator executable.
#
# The executable path is given by the @c EDF_MODEL_EXECUTABLE environment
# variable, set by the CMake test. Without it the execution tests are skipped.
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
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.runtime.runtime import ExecutionError
from sw.ecf.tools.edf_model.runtime.runtime import Runtime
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
EXECUTABLE_PATH = os.environ.get("EDF_MODEL_EXECUTABLE")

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
  if EXECUTABLE_PATH is None:
    pytest.skip("EDF_MODEL_EXECUTABLE not set")
  instance = Runtime()
  instance.init(load_project(ELEVATOR_PROJECT_PATH), EXECUTABLE_PATH)
  yield instance
  instance.close()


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
