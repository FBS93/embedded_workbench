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
from sw.ecf.tools.edf_model.model.model_types import Activity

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
    lambda d: d["project.yaml"].update(hsms=["project.yaml"]),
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
  "ambiguous_identifier": (
    lambda d: d["main.yaml"]["states"][0].update(id="parent_1"),
    "does not match",
  ),
  "missing_events": (
    lambda d: d["project.yaml"].pop("events"),
    "'events' is a required property",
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
  "reserved_variable": (
    lambda d: d["main.yaml"]["variables"][0].update(name="register"),
    "variable 'register' is a reserved C name",
  ),
  "reserved_event_parameter": (
    lambda d: d["project.yaml"]["events"][0]["parameters"][0].update(
      name="super"
    ),
    "parameter 'super' is a reserved C name",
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
  "unused_state": (
    lambda d: d["main.yaml"]["states"].append(
      {"id": "unused", "transitions": [{"event": "go", "target": "unused"}]}
    ),
    "state 'unused' is never entered",
  ),
  "guard_called_as_activity": (
    lambda d: d["main.yaml"]["states"][0]["states"][0].update(
      on_exit=["is_ready"]
    ),
    "'is_ready' cannot be called both as a guard and as another activity",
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
# The second HSM calls @c is_ready on a transition, while the first HSM calls it
# as a guard, because activities are scoped per HSM.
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
      "initial": {"target": "parent"},
      "states": [
        {
          "id": "parent",
          "initial": {"target": "first"},
          "states": [
            {
              "id": "first",
              "on_entry": ["do_work"],
              "transitions": [
                {"event": "go", "guard": "is_ready", "target": "second"}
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
      "initial": {"target": "only"},
      "states": [
        {
          "id": "only",
          "transitions": [{"event": "go", "activities": ["is_ready"]}],
        }
      ],
    },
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
  assert transition.guard == "requested_floor_is_current"
  assert transition.then_branch.target == "doors"
  assert transition.else_branch.target == "servicing"

  planning = hsm.states[0].states[1].states[0]
  assert planning.on_entry == ("plan_trip", "publish_trip_ready")

  variables = {variable.name: variable for variable in hsm.variables}
  assert variables["doorway_clear"].default_value == "true"
  assert variables["current_floor"].default_value is None


##
# @brief Verify a project with several HSMs loads with per-HSM scopes.
#
# @param[in] tmp_path Temporary directory.
##
def test_several_hsms(tmp_path):
  project = write_and_load(tmp_path, build_documents())

  main, other = project.hsms
  assert (main.id, other.id) == ("main", "other")
  assert main.get_activities() == (
    Activity("do_work", False),
    Activity("is_ready", True),
  )
  assert other.get_activities() == (Activity("is_ready", False),)


##
# @brief Verify the signature changes with the elements identified by position.
#
# @param[in] tmp_path Temporary directory.
##
def test_signature(tmp_path):
  documents = build_documents()
  signature = write_and_load(tmp_path, documents).get_signature()

  documents["main.yaml"]["states"][0]["states"][0]["on_entry"] = ["do_other"]
  assert write_and_load(tmp_path, documents).get_signature() == signature

  documents["main.yaml"]["states"][0]["states"].reverse()
  assert write_and_load(tmp_path, documents).get_signature() != signature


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
# @brief Verify documents that are not valid YAML are rejected.
#
# @param[in] tmp_path Temporary directory.
# @param[in] content Document content.
# @param[in] message Expected error.
##
@pytest.mark.parametrize(
  ("content", "message"),
  [
    (b"kind: hsm\nid: main\nid: other\n", "duplicated key 'id'"),
    (b"kind: hsm\n? [a, b]\n: c\n", "invalid YAML"),
    (b"kind: hsm # \xff\n", "invalid YAML"),
  ],
)
def test_invalid_yaml(tmp_path, content, message):
  write_documents(tmp_path, build_documents())
  (tmp_path / "main.yaml").write_bytes(content)

  with pytest.raises(ModelError, match=message):
    load_project(tmp_path / "project.yaml")
