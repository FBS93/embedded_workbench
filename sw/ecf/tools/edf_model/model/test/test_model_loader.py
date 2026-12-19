# ==============================================================================
# @brief Tests of the model loader of EDF Model.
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
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import pytest
import yaml

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.model.model_types import ActivityRef
from sw.ecf.tools.edf_model.model.model_types import FunctionRef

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
# @brief Mutations of the minimal project and their expected error.
##
INVALID_CASES = {
  "missing_file": (
    lambda d: d["project.yaml"].update(hsms=["missing.yaml"]),
    "file not found",
  ),
  "wrong_kind": (
    lambda d: d["project.yaml"].update(hsms=["check.yaml"]),
    "expected a document of kind 'hsm'",
  ),
  "unknown_property": (
    lambda d: d["main.yaml"]["states"][0].update(label="Parent"),
    "Additional properties are not allowed",
  ),
  "invalid_identifier": (
    lambda d: d["main.yaml"]["states"][0].update(id="Parent"),
    "does not match",
  ),
  "else_without_guard": (
    lambda d: d["main.yaml"]["states"][0]["states"][0].update(
      transitions=[{"event": "go", "else": {"target": "first"}}]
    ),
    "'guard' is a dependency of 'else'",
  ),
  "duplicated_event": (
    lambda d: d["project.yaml"]["events"].append({"id": "go"}),
    "duplicated event 'go'",
  ),
  "duplicated_event_parameter": (
    lambda d: d["project.yaml"]["events"][0]["parameters"].append(
      {"name": "n", "type": "int"}
    ),
    "duplicated parameter 'n' in event 'go'",
  ),
  "duplicated_hsm": (
    lambda d: d["project.yaml"]["hsms"].append("main.yaml"),
    "duplicated HSM 'main'",
  ),
  "missing_event_pool_size": (
    lambda d: d["project.yaml"].pop("event_pool_size"),
    "event_pool_size required",
  ),
  "duplicated_priority": (
    lambda d: d["other.yaml"].update(priority=1),
    "duplicated priority 1, also used by HSM 'main'",
  ),
  "duplicated_variable": (
    lambda d: d["main.yaml"]["variables"].append(
      {"name": "count", "type": "int"}
    ),
    "duplicated variable 'count'",
  ),
  "duplicated_activity": (
    lambda d: d["main.yaml"]["activities"].append("work.yaml"),
    "duplicated activity 'work'",
  ),
  "duplicated_state": (
    lambda d: d["main.yaml"]["states"][0]["states"].append({"id": "first"}),
    "duplicated state 'first'",
  ),
  "unknown_initial_target": (
    lambda d: d["main.yaml"]["initial"].update(target="missing"),
    "unknown state 'missing'",
  ),
  "initial_target_not_substate": (
    lambda d: d["main.yaml"]["states"][0]["states"][0].update(
      initial={"target": "second"}
    ),
    "target 'second' is not a substate of 'first'",
  ),
  "unknown_event": (
    lambda d: d["main.yaml"]["states"][0].update(
      transitions=[{"event": "stop"}]
    ),
    "unknown event 'stop'",
  ),
  "unknown_transition_target": (
    lambda d: d["main.yaml"]["states"][0]["states"][0]["transitions"][0].update(
      target="missing"
    ),
    "unknown state 'missing'",
  ),
  "duplicated_transition_event": (
    lambda d: d["main.yaml"]["states"][0]["states"][0]["transitions"].append(
      {"event": "go"}
    ),
    "duplicated transition event 'go' in state 'first'",
  ),
  "duplicated_activity_node": (
    lambda d: d["work.yaml"]["final_nodes"].append({"id": "do_work"}),
    "duplicated node 'do_work'",
  ),
  "unknown_activity_node": (
    lambda d: d["work.yaml"]["action_nodes"][0].update(next="missing"),
    "unknown node 'missing'",
  ),
  "unreachable_activity_node": (
    lambda d: d["work.yaml"]["final_nodes"].append({"id": "unused"}),
    "node 'unused' is unreachable",
  ),
  "endless_activity_loop": (
    lambda d: add_endless_loop(d),
    "node 'spin' cannot reach a final node",
  ),
  "missing_final_returns": (
    lambda d: d["check.yaml"]["final_nodes"][0].pop("returns"),
    "returns required",
  ),
  "unexpected_final_returns": (
    lambda d: d["work.yaml"]["final_nodes"][0].update(returns=True),
    "returns not allowed",
  ),
  "unknown_activity_reference": (
    lambda d: d["other.yaml"]["states"][0].update(
      on_entry=[{"activity": "work"}]
    ),
    "unknown activity 'work'",
  ),
  "action_activity_as_condition": (
    lambda d: d["main.yaml"]["states"][0]["states"][0]["transitions"][0].update(
      guard={"activity": "work"}
    ),
    "activity 'work' is action and cannot be used as condition",
  ),
  "condition_activity_as_action": (
    lambda d: d["main.yaml"]["states"][0]["states"][0].update(
      on_entry=[{"activity": "check"}]
    ),
    "activity 'check' is condition and cannot be used as action",
  ),
  "function_as_other_role": (
    lambda d: d["main.yaml"]["states"][0]["states"][0].update(
      on_exit=[{"function": "is_ready"}]
    ),
    "function 'is_ready' is condition and cannot be used as action",
  ),
  "unknown_function": (
    lambda d: d["other.yaml"]["states"][0]["transitions"][0].update(
      actions=[{"function": "missing"}]
    ),
    "unknown function 'missing'",
  ),
  "duplicated_function": (
    lambda d: d["main.yaml"]["functions"].append(
      {"id": "do_work", "role": "action"}
    ),
    "duplicated function 'do_work'",
  ),
  "uncalled_function": (
    lambda d: d["main.yaml"]["functions"].append(
      {"id": "unused", "role": "action"}
    ),
    "function 'unused' is never called",
  ),
  "uncalled_activity": (
    lambda d: add_uncalled_activity(d),
    "activity 'idle' is never called",
  ),
  "recursive_activity_calls": (
    lambda d: make_work_recursive(d),
    "recursive activity calls: work -> work",
  ),
}

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Build the documents of a minimal valid project with two HSMs.
#
# The second HSM declares @c is_ready as an action, while the first HSM
# declares it as a condition, because functions are scoped per HSM.
#
# @return Document data by file name.
##
def build_documents():
  return {
    "project.yaml": {
      "kind": "project",
      "id": "sample",
      "output": "generated",
      "event_pool_size": 1,
      "events": [{"id": "go", "parameters": [{"name": "n", "type": "int"}]}],
      "hsms": ["main.yaml", "other.yaml"],
    },
    "main.yaml": {
      "kind": "hsm",
      "id": "main",
      "priority": 1,
      "queue_length": 2,
      "variables": [{"name": "count", "type": "uint8_t"}],
      "functions": [
        {"id": "is_ready", "role": "condition"},
        {"id": "do_work", "role": "action"},
      ],
      "activities": ["check.yaml", "work.yaml"],
      "initial": {"target": "parent"},
      "states": [
        {
          "id": "parent",
          "initial": {"target": "first"},
          "states": [
            {
              "id": "first",
              "on_entry": [{"activity": "work"}],
              "transitions": [
                {
                  "event": "go",
                  "guard": {"activity": "check"},
                  "target": "second",
                }
              ],
            },
            {"id": "second"},
          ],
        }
      ],
    },
    "other.yaml": {
      "kind": "hsm",
      "id": "other",
      "priority": 2,
      "queue_length": 2,
      "functions": [{"id": "is_ready", "role": "action"}],
      "initial": {"target": "only"},
      "states": [
        {
          "id": "only",
          "transitions": [
            {"event": "go", "actions": [{"function": "is_ready"}]}
          ],
        }
      ],
    },
    "check.yaml": {
      "kind": "activity",
      "id": "check",
      "role": "condition",
      "initial": {"target": "is_ready"},
      "decision_nodes": [
        {
          "id": "is_ready",
          "condition": {"function": "is_ready"},
          "if_true": "ready",
          "if_false": "not_ready",
        }
      ],
      "final_nodes": [
        {"id": "ready", "returns": True},
        {"id": "not_ready", "returns": False},
      ],
    },
    "work.yaml": {
      "kind": "activity",
      "id": "work",
      "role": "action",
      "initial": {"target": "do_work"},
      "action_nodes": [
        {
          "id": "do_work",
          "action": {"function": "do_work"},
          "next": "done",
        }
      ],
      "final_nodes": [{"id": "done"}],
    },
  }


##
# @brief Make the work activity call itself after its function call.
#
# @param[in,out] documents Document data by file name.
##
def make_work_recursive(documents):
  work = documents["work.yaml"]
  work["action_nodes"][0]["next"] = "again"
  work["action_nodes"].append(
    {"id": "again", "action": {"activity": "work"}, "next": "done"}
  )


##
# @brief Make the work activity start with a decision whose false branch loops
# forever without reaching a final node.
#
# @param[in,out] documents Document data by file name.
##
def add_endless_loop(documents):
  work = documents["work.yaml"]
  work["initial"]["target"] = "decide"
  work["decision_nodes"] = [
    {
      "id": "decide",
      "condition": {"function": "is_ready"},
      "if_true": "do_work",
      "if_false": "spin",
    }
  ]
  work["action_nodes"].append(
    {"id": "spin", "action": {"function": "do_work"}, "next": "spin"}
  )


##
# @brief Add an activity to the main HSM that nothing calls.
#
# @param[in,out] documents Document data by file name.
##
def add_uncalled_activity(documents):
  documents["main.yaml"]["activities"].append("idle.yaml")
  documents["idle.yaml"] = {
    "kind": "activity",
    "id": "idle",
    "role": "action",
    "initial": {"target": "done"},
    "final_nodes": [{"id": "done"}],
  }


##
# @brief Write project documents.
#
# @param[in] directory Destination directory.
# @param[in] documents Document data by file name.
##
def write_documents(directory, documents):
  for file_name, data in documents.items():
    (directory / file_name).write_text(yaml.safe_dump(data), encoding="utf-8")


##
# @brief Write project documents and load the project.
#
# @param[in] directory Destination directory.
# @param[in] documents Document data by file name.
# @return Loaded project.
##
def write_and_load(directory, documents):
  write_documents(directory, documents)
  return load_project(directory / "project.yaml")


##
# @brief Verify the elevator example loads and maps its YAML fields.
##
def test_elevator_example():
  project = load_project(ELEVATOR_PROJECT_PATH)

  assert project.output == ELEVATOR_PROJECT_PATH.parent / "generated"

  hsm = project.hsms[0]
  transition = hsm.states[0].states[0].transitions[0]
  assert transition.guard == FunctionRef("requested_floor_is_current")
  assert transition.then_branch.target == "doors"
  assert transition.else_branch.target == "servicing"

  planning = hsm.states[0].states[1].states[0]
  assert planning.on_entry[0] == ActivityRef("plan_trip")

  variables = {variable.name: variable for variable in hsm.variables}
  assert variables["doorway_clear"].default_value == "true"
  assert variables["current_floor"].default_value is None
  assert hsm.get_activity("check_car_clearance").is_condition
  assert hsm.get_function("is_pickup_phase").is_condition


##
# @brief Verify a project with several HSMs loads with per-HSM scopes.
#
# @param[in] tmp_path Temporary directory.
##
def test_several_hsms(tmp_path):
  project = write_and_load(tmp_path, build_documents())

  main, other = project.hsms
  assert (main.id, other.id) == ("main", "other")
  assert main.get_function("is_ready").is_condition
  assert not other.get_function("is_ready").is_condition
  assert other.activities == ()


##
# @brief Verify each invalid project is rejected with a clear error.
#
# @param[in] tmp_path Temporary directory.
# @param[in] case_name Invalid case name.
##
@pytest.mark.parametrize("case_name", INVALID_CASES)
def test_invalid_project(tmp_path, case_name):
  mutate, message = INVALID_CASES[case_name]
  documents = build_documents()
  mutate(documents)

  with pytest.raises(ModelError, match=message):
    write_and_load(tmp_path, documents)


##
# @brief Verify duplicated YAML keys are rejected.
#
# @param[in] tmp_path Temporary directory.
##
def test_duplicated_yaml_key(tmp_path):
  write_documents(tmp_path, build_documents())
  (tmp_path / "work.yaml").write_text(
    "kind: activity\nid: work\nid: other\n", encoding="utf-8"
  )

  with pytest.raises(ModelError, match="duplicated key 'id'"):
    load_project(tmp_path / "project.yaml")
