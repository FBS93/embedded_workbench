# ==============================================================================
# @brief Loader and validator of EDF Model projects.
#
# Reads the YAML documents of a project, validates them against their schemas
# and the semantic rules that a schema cannot express, and builds the
# immutable model types.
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
from collections import Counter
from functools import cache
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from referencing import Registry
from referencing import Resource

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_types import ActionNode
from sw.ecf.tools.edf_model.model.model_types import Activity
from sw.ecf.tools.edf_model.model.model_types import ActivityRef
from sw.ecf.tools.edf_model.model.model_types import Branch
from sw.ecf.tools.edf_model.model.model_types import DecisionNode
from sw.ecf.tools.edf_model.model.model_types import Event
from sw.ecf.tools.edf_model.model.model_types import EventParameter
from sw.ecf.tools.edf_model.model.model_types import FinalNode
from sw.ecf.tools.edf_model.model.model_types import Function
from sw.ecf.tools.edf_model.model.model_types import FunctionRef
from sw.ecf.tools.edf_model.model.model_types import Hsm
from sw.ecf.tools.edf_model.model.model_types import InitialTransition
from sw.ecf.tools.edf_model.model.model_types import Project
from sw.ecf.tools.edf_model.model.model_types import State
from sw.ecf.tools.edf_model.model.model_types import Transition
from sw.ecf.tools.edf_model.model.model_types import Variable

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Directory containing the model schemas.
##
SCHEMA_DIR = Path(__file__).parent / "schema"

##
# @brief Schema file names, including the shared definitions.
##
SCHEMA_FILES = (
  "common.schema.json",
  "project.schema.json",
  "hsm.schema.json",
  "activity.schema.json",
)

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Error raised when a project cannot be loaded or is invalid.
##
class ModelError(Exception):
  pass


##
# @brief YAML safe loader that rejects duplicated mapping keys.
#
# The default loader silently keeps the last value of a duplicated key.
##
class UniqueKeyLoader(yaml.SafeLoader):
  ##
  # @brief Construct a mapping, failing on duplicated keys.
  #
  # @param[in] node YAML mapping node.
  # @param[in] deep Whether to construct nested objects immediately.
  # @return Constructed mapping.
  ##
  def construct_mapping(self, node, deep=False):
    keys = set()
    for key_node, _ in node.value:
      key = self.construct_object(key_node, deep=deep)
      if key in keys:
        raise yaml.constructor.ConstructorError(
          None, None, f"duplicated key '{key}'", key_node.start_mark
        )
      keys.add(key)
    return super().construct_mapping(node, deep=deep)


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Load and validate a project.
#
# @param[in] project_path Project YAML file path.
# @return Validated project.
##
def load_project(project_path):
  project_path = Path(project_path).resolve()
  data = read_document(project_path, "project")

  events = tuple(
    Event(
      id=item["id"],
      parameters=tuple(
        EventParameter(name=parameter["name"], type=parameter["type"])
        for parameter in item.get("parameters", [])
      ),
    )
    for item in data.get("events", [])
  )
  validate_unique((event.id for event in events), "event", project_path)
  for event in events:
    validate_unique(
      (parameter.name for parameter in event.parameters),
      "parameter",
      project_path,
      f"event '{event.id}'",
    )

  event_pool_size = data.get("event_pool_size")
  if event_pool_size is None and any(event.parameters for event in events):
    raise ModelError(
      f"{project_path}: event_pool_size required because some events have "
      "parameters"
    )

  hsms = []
  for relative_path in data["hsms"]:
    hsm = load_hsm(project_path.parent / relative_path, events)
    for other in hsms:
      if other.id == hsm.id:
        raise ModelError(
          f"{hsm.path}: duplicated HSM '{hsm.id}', also defined in {other.path}"
        )
      if other.priority == hsm.priority:
        raise ModelError(
          f"{hsm.path}: duplicated priority {hsm.priority}, also used by HSM "
          f"'{other.id}'"
        )
    hsms.append(hsm)

  return Project(
    id=data["id"],
    path=project_path,
    includes=tuple(data.get("includes", [])),
    output=(project_path.parent / data["output"]).resolve(),
    event_pool_size=event_pool_size,
    events=events,
    hsms=tuple(hsms),
  )


##
# @brief Load and validate an HSM and its activities.
#
# @param[in] path HSM file path.
# @param[in] events Project event catalog.
# @return Validated HSM.
##
def load_hsm(path, events):
  data = read_document(path, "hsm")
  hsm = Hsm(
    id=data["id"],
    path=path,
    includes=tuple(data.get("includes", [])),
    priority=data["priority"],
    queue_length=data["queue_length"],
    variables=tuple(
      Variable(
        name=item["name"],
        type=item["type"],
        default_value=build_default_value(item.get("default_value")),
      )
      for item in data.get("variables", [])
    ),
    functions=tuple(
      Function(id=item["id"], is_condition=item["role"] == "condition")
      for item in data.get("functions", [])
    ),
    activities=tuple(
      load_activity(path.parent / relative_path)
      for relative_path in data.get("activities", [])
    ),
    initial=build_initial(data["initial"]),
    states=tuple(build_state(item) for item in data["states"]),
  )

  validate_unique(
    (variable.name for variable in hsm.variables), "variable", path
  )
  validate_unique((function.id for function in hsm.functions), "function", path)
  validate_unique(
    (activity.id for activity in hsm.activities), "activity", path
  )
  validate_states(hsm, {event.id for event in events})
  validate_calls(hsm)
  validate_activity_calls(hsm)
  return hsm


##
# @brief Load and validate an activity.
#
# @param[in] path Activity file path.
# @return Validated activity.
##
def load_activity(path):
  data = read_document(path, "activity")
  activity = Activity(
    id=data["id"],
    path=path,
    is_condition=data["role"] == "condition",
    initial=data["initial"]["target"],
    action_nodes=tuple(
      ActionNode(
        id=item["id"],
        action=build_call(item["action"]),
        next=item["next"],
      )
      for item in data.get("action_nodes", [])
    ),
    decision_nodes=tuple(
      DecisionNode(
        id=item["id"],
        condition=build_call(item["condition"]),
        if_true=item["if_true"],
        if_false=item["if_false"],
      )
      for item in data.get("decision_nodes", [])
    ),
    final_nodes=tuple(
      FinalNode(id=item["id"], returns=item.get("returns"))
      for item in data["final_nodes"]
    ),
  )
  validate_activity(activity)
  return activity


##
# @brief Read a YAML document and validate it against its schema.
#
# @param[in] path Document file path.
# @param[in] kind Expected document kind.
# @return Document data.
##
def read_document(path, kind):
  if not path.is_file():
    raise ModelError(f"{path}: file not found")

  try:
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
  except yaml.YAMLError as error:
    raise ModelError(f"{path}: invalid YAML: {error}") from error

  if not isinstance(data, dict) or data.get("kind") != kind:
    raise ModelError(f"{path}: expected a document of kind '{kind}'")

  # Report the most relevant error among all the schema violations.
  error = best_match(get_validator(kind).iter_errors(data))
  if error is not None:
    location = "/".join(str(item) for item in error.absolute_path)
    raise ModelError(f"{path}: {location or '<root>'}: {error.message}")

  return data


##
# @brief Build the schema validator of one document kind.
#
# @param[in] kind Document kind.
# @return JSON Schema validator.
##
@cache
def get_validator(kind):
  schemas = {
    file_name: json.loads((SCHEMA_DIR / file_name).read_text(encoding="utf-8"))
    for file_name in SCHEMA_FILES
  }
  # Resolve the references between schemas by their file name.
  registry = Registry().with_resources(
    (file_name, Resource.from_contents(schema))
    for file_name, schema in schemas.items()
  )
  return Draft202012Validator(schemas[f"{kind}.schema.json"], registry=registry)


##
# @brief Build the reference of a called function or activity.
#
# @param[in] data Call data.
# @return Function or activity reference.
##
def build_call(data):
  if "function" in data:
    return FunctionRef(id=data["function"])
  return ActivityRef(id=data["activity"])


##
# @brief Build a sequence of call references.
#
# @param[in] data Call data list, or @c None.
# @return Tuple of function or activity references.
##
def build_calls(data):
  return tuple(build_call(item) for item in data or [])


##
# @brief Convert a default value to target language text.
#
# @param[in] value YAML scalar value, or @c None.
# @return Value text, or @c None.
##
def build_default_value(value):
  if value is None:
    return None
  # Python writes booleans capitalized, which is not valid C.
  if isinstance(value, bool):
    return "true" if value else "false"
  return str(value)


##
# @brief Build an initial transition.
#
# @param[in] data Initial transition data.
# @return Initial transition.
##
def build_initial(data):
  return InitialTransition(
    target=data["target"],
    actions=build_calls(data.get("actions")),
  )


##
# @brief Build a transition branch.
#
# @param[in] data Branch data.
# @return Branch.
##
def build_branch(data):
  return Branch(
    target=data.get("target"),
    actions=build_calls(data.get("actions")),
  )


##
# @brief Build a state and its children.
#
# @param[in] data State data.
# @return State.
##
def build_state(data):
  return State(
    id=data["id"],
    on_entry=build_calls(data.get("on_entry")),
    on_exit=build_calls(data.get("on_exit")),
    initial=build_initial(data["initial"]) if "initial" in data else None,
    transitions=tuple(
      Transition(
        event=item["event"],
        guard=build_call(item["guard"]) if "guard" in item else None,
        then_branch=build_branch(item),
        else_branch=build_branch(item["else"]) if "else" in item else None,
      )
      for item in data.get("transitions", [])
    ),
    states=tuple(build_state(item) for item in data.get("states", [])),
  )


##
# @brief Fail if a sequence of identifiers contains duplicates.
#
# @param[in] identifiers Identifiers to check.
# @param[in] description Identifier description used in the error message.
# @param[in] path Document file path.
# @param[in] scope Owner of the identifiers used in the error message, or
# @c None for the document.
##
def validate_unique(identifiers, description, path, scope=None):
  suffix = f" in {scope}" if scope is not None else ""
  for identifier, count in Counter(identifiers).items():
    if count > 1:
      raise ModelError(
        f"{path}: duplicated {description} '{identifier}'{suffix}"
      )


##
# @brief Fail if a transition target is not a state of the HSM.
#
# @param[in] target Target state identifier, or None for no target.
# @param[in] parents Parent of each state identifier of the HSM.
# @param[in] path Document file path.
# @param[in] location Location of the transition used in the error message.
##
def validate_target(target, parents, path, location):
  if target is not None and target not in parents:
    raise ModelError(f"{path}: {location}: unknown state '{target}'")


##
# @brief Validate the state hierarchy and transitions of an HSM.
#
# @param[in] hsm HSM.
# @param[in] event_ids Identifiers of the project event catalog.
##
def validate_states(hsm, event_ids):
  path = hsm.path
  validate_unique((state.id for state, _ in hsm.iter_states()), "state", path)
  parents = hsm.get_state_parents()

  validate_target(hsm.initial.target, parents, path, "initial")

  for state, _ in hsm.iter_states():
    if state.initial is not None:
      location = f"state '{state.id}' initial"
      validate_target(state.initial.target, parents, path, location)
      # The target is a substate if the state is one of its ancestors.
      ancestor = parents[state.initial.target]
      while ancestor is not None and ancestor != state.id:
        ancestor = parents[ancestor]
      if ancestor is None:
        raise ModelError(
          f"{path}: {location}: target '{state.initial.target}' is not a "
          f"substate of '{state.id}'"
        )

    validate_unique(
      (transition.event for transition in state.transitions),
      "transition event",
      path,
      f"state '{state.id}'",
    )
    for transition in state.transitions:
      location = f"state '{state.id}' transition '{transition.event}'"
      if transition.event not in event_ids:
        raise ModelError(
          f"{path}: {location}: unknown event '{transition.event}'"
        )
      validate_target(transition.then_branch.target, parents, path, location)
      if transition.else_branch is not None:
        validate_target(
          transition.else_branch.target, parents, path, f"{location} else"
        )


##
# @brief Validate the flow of an activity.
#
# @param[in] activity Activity.
##
def validate_activity(activity):
  path = activity.path
  validate_unique((node.id for node in activity.get_nodes()), "node", path)

  # Next nodes of each node. Final nodes have none.
  edges = {node.id: (node.next,) for node in activity.action_nodes}
  edges.update(
    (node.id, (node.if_true, node.if_false)) for node in activity.decision_nodes
  )
  edges.update((node.id, ()) for node in activity.final_nodes)

  # Every flow, including the initial one, goes to an existing node.
  for node_id, targets in [("initial", (activity.initial,)), *edges.items()]:
    for target in targets:
      if target not in edges:
        raise ModelError(f"{path}: node '{node_id}': unknown node '{target}'")

  # Every node is reached from the initial node.
  reached = get_reached_nodes(edges, [activity.initial])
  for node_id in edges:
    if node_id not in reached:
      raise ModelError(f"{path}: node '{node_id}' is unreachable")

  # Every node reaches a final node, so the activity cannot loop forever.
  previous = {node_id: [] for node_id in edges}
  for node_id, targets in edges.items():
    for target in targets:
      previous[target].append(node_id)
  ending = get_reached_nodes(
    previous, [node.id for node in activity.final_nodes]
  )
  for node_id in edges:
    if node_id not in ending:
      raise ModelError(f"{path}: node '{node_id}' cannot reach a final node")

  # Only condition activities return a value.
  for final in activity.final_nodes:
    if activity.is_condition and final.returns is None:
      raise ModelError(
        f"{path}: final '{final.id}': returns required because the activity is "
        "a condition"
      )
    if not activity.is_condition and final.returns is not None:
      raise ModelError(
        f"{path}: final '{final.id}': returns not allowed because the activity "
        "is an action"
      )


##
# @brief Get the nodes reached from some start nodes.
#
# @param[in] edges Nodes linked from each node identifier.
# @param[in] start Start node identifiers.
# @return Identifiers of the reached nodes, including the start nodes.
##
def get_reached_nodes(edges, start):
  reached = set()
  pending = list(start)
  while pending:
    node_id = pending.pop()
    if node_id not in reached:
      reached.add(node_id)
      pending.extend(edges[node_id])
  return reached


##
# @brief Return the role name of a callable.
#
# @param[in] is_condition Whether the callable is a condition.
# @return Role name.
##
def get_role_name(is_condition):
  return "condition" if is_condition else "action"


##
# @brief Validate the calls of an HSM against the declared functions and
# activities.
#
# Every call references a declared function or activity whose role matches
# the calling element: guards and decisions call conditions, the remaining
# elements call actions. Every declared function and activity is called.
#
# @param[in] hsm HSM.
##
def validate_calls(hsm):
  called_functions = set()
  called_activities = set()
  for path, call, is_condition, location in hsm.iter_callables():
    if isinstance(call, FunctionRef):
      kind = "function"
      declared = hsm.get_function(call.id)
      called_functions.add(call.id)
    else:
      kind = "activity"
      declared = hsm.get_activity(call.id)
      called_activities.add(call.id)

    if declared is None:
      raise ModelError(f"{path}: {location}: unknown {kind} '{call.id}'")
    if declared.is_condition != is_condition:
      raise ModelError(
        f"{path}: {location}: {kind} '{call.id}' is "
        f"{get_role_name(declared.is_condition)} and cannot be used as "
        f"{get_role_name(is_condition)}"
      )

  for function in hsm.functions:
    if function.id not in called_functions:
      raise ModelError(f"{hsm.path}: function '{function.id}' is never called")
  for activity in hsm.activities:
    if activity.id not in called_activities:
      raise ModelError(
        f"{activity.path}: activity '{activity.id}' is never called"
      )


##
# @brief Validate that the activities of an HSM do not call each other
# recursively.
#
# @param[in] hsm HSM.
##
def validate_activity_calls(hsm):
  calls = {
    activity.id: [
      call.id
      for call, _, _ in activity.iter_callables()
      if isinstance(call, ActivityRef)
    ]
    for activity in hsm.activities
  }
  finished = set()
  for activity_id in calls:
    validate_activity_call_path(hsm, calls, finished, activity_id, [])


##
# @brief Fail if an activity, or any activity it calls, closes a call cycle.
#
# @param[in] hsm HSM.
# @param[in] calls Activities called by each activity identifier.
# @param[in,out] finished Activities already validated, updated with the
# validated ones.
# @param[in] activity_id Activity to validate.
# @param[in] call_path Activities calling it, outermost first.
##
def validate_activity_call_path(hsm, calls, finished, activity_id, call_path):
  if activity_id in call_path:
    cycle = " -> ".join([*call_path, activity_id])
    raise ModelError(
      f"{hsm.get_activity(activity_id).path}: recursive activity calls: {cycle}"
    )
  # Finished activities are already known not to close a cycle.
  if activity_id not in finished:
    for called_id in calls[activity_id]:
      validate_activity_call_path(
        hsm, calls, finished, called_id, [*call_path, activity_id]
      )
    finished.add(activity_id)
