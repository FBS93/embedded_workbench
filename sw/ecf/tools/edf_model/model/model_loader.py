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
from sw.ecf.tools.edf_model.model.model_types import Branch
from sw.ecf.tools.edf_model.model.model_types import Event
from sw.ecf.tools.edf_model.model.model_types import EventParameter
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
)

##
# @brief Names that cannot be used as members of the generated C structs: the C
# keywords, the boolean macros and the base member.
##
RESERVED_MEMBER_NAMES = frozenset(
  """
  asm auto bool break case char const continue default do double else enum
  extern false float for goto if inline int long register restrict return short
  signed sizeof static struct super switch true typedef typeof union unsigned
  void volatile while
  """.split()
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
    keys = []
    for key_node, _ in node.value:
      key = self.construct_object(key_node, deep=deep)
      if key in keys:
        raise yaml.constructor.ConstructorError(
          None, None, f"duplicated key '{key}'", key_node.start_mark
        )
      keys.append(key)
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
    for item in data["events"]
  )
  validate_unique((event.id for event in events), "event", project_path)
  for event in events:
    validate_members(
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
# @brief Load and validate an HSM.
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
    initial=build_initial(data["initial"]),
    states=tuple(build_state(item) for item in data["states"]),
  )

  validate_members(
    (variable.name for variable in hsm.variables), "variable", path
  )
  validate_states(hsm, {event.id for event in events})
  validate_calls(hsm)
  return hsm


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
  except (yaml.YAMLError, UnicodeDecodeError) as error:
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
    activities=tuple(data.get("activities", [])),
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
    activities=tuple(data.get("activities", [])),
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
    on_entry=tuple(data.get("on_entry", [])),
    on_exit=tuple(data.get("on_exit", [])),
    initial=build_initial(data["initial"]) if "initial" in data else None,
    transitions=tuple(
      Transition(
        event=item["event"],
        guard=item.get("guard"),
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
# @brief Fail if the names of the members of a generated C struct are not valid.
#
# @param[in] names Member names.
# @param[in] description Member description used in the error message.
# @param[in] path Document file path.
# @param[in] scope Owner of the members used in the error message, or @c None
# for the document.
##
def validate_members(names, description, path, scope=None):
  names = list(names)
  validate_unique(names, description, path, scope)
  for name in names:
    if name in RESERVED_MEMBER_NAMES:
      raise ModelError(f"{path}: {description} '{name}' is a reserved C name")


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

  entered = get_entered_states(hsm)
  for state, _ in hsm.iter_states():
    if state.id not in entered:
      raise ModelError(f"{path}: state '{state.id}' is never entered")


##
# @brief Get the states entered from the initial state of an HSM.
#
# @param[in] hsm HSM whose transitions have valid targets.
# @return Identifiers of the states that can be active.
##
def get_entered_states(hsm):
  states = {state.id: state for state, _ in hsm.iter_states()}
  parents = hsm.get_state_parents()
  entered = set()
  pending = [hsm.initial.target]
  while pending:
    state_id = pending.pop()
    if state_id is None or state_id in entered:
      continue
    entered.add(state_id)
    # Entering a state enters its ancestors, whose transitions are also taken.
    pending.append(parents[state_id])
    state = states[state_id]
    if state.initial is not None:
      pending.append(state.initial.target)
    for transition in state.transitions:
      pending.append(transition.then_branch.target)
      if transition.else_branch is not None:
        pending.append(transition.else_branch.target)
  return entered


##
# @brief Validate the calls of an HSM to its activities.
#
# A guard returns a value, so it cannot also be called as another activity.
#
# @param[in] hsm HSM.
##
def validate_calls(hsm):
  activities = {}
  for activity, location in hsm.iter_calls():
    if activities.setdefault(activity.id, activity) != activity:
      raise ModelError(
        f"{hsm.path}: {location}: activity '{activity.id}' cannot be called "
        "both as a guard and as another activity"
      )
