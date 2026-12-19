# ==============================================================================
# @brief Immutable data types of a validated EDF Model project.
#
# Instances are built by the model loader after schema and semantic validation
# and are consumed read-only by the upper layers.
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
from dataclasses import dataclass
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------

# ==============================================================================
# CONSTANTS
# ==============================================================================

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Reference to a user-implemented function.
##
@dataclass(frozen=True)
class FunctionRef:
  ##
  # @brief Function identifier.
  ##
  id: str


##
# @brief Reference to an activity of the same project.
##
@dataclass(frozen=True)
class ActivityRef:
  ##
  # @brief Activity identifier.
  ##
  id: str


##
# @brief User function implemented in C, declared by its HSM with its role.
##
@dataclass(frozen=True)
class Function:
  ##
  # @brief Function identifier, unique within the HSM.
  ##
  id: str
  ##
  # @brief Whether the function is a condition, otherwise an action.
  ##
  is_condition: bool


##
# @brief Variable of an HSM active object.
##
@dataclass(frozen=True)
class Variable:
  ##
  # @brief Variable name.
  ##
  name: str
  ##
  # @brief Target language type, kept verbatim.
  ##
  type: str
  ##
  # @brief Initial value as target language text, or @c None for zero.
  ##
  default_value: str | None


##
# @brief Typed parameter carried by an event.
##
@dataclass(frozen=True)
class EventParameter:
  ##
  # @brief Parameter name.
  ##
  name: str
  ##
  # @brief Target language type, kept verbatim.
  ##
  type: str


##
# @brief Event of the project event catalog.
##
@dataclass(frozen=True)
class Event:
  ##
  # @brief Event identifier.
  ##
  id: str
  ##
  # @brief Event parameters.
  ##
  parameters: tuple[EventParameter, ...]


##
# @brief Initial transition of the HSM or of a composite state.
##
@dataclass(frozen=True)
class InitialTransition:
  ##
  # @brief Target state identifier.
  ##
  target: str
  ##
  # @brief Callables run before entering the target.
  ##
  actions: tuple[FunctionRef | ActivityRef, ...]


##
# @brief Outcome of a transition.
#
# @note A branch without target is an internal transition: the event is
# consumed without changing the active state.
##
@dataclass(frozen=True)
class Branch:
  ##
  # @brief Target state identifier, or @c None for an internal transition.
  ##
  target: str | None
  ##
  # @brief Callables run when the branch is taken.
  ##
  actions: tuple[FunctionRef | ActivityRef, ...]


##
# @brief Event handler of a state.
#
# @note Without guard, @c then_branch is always taken. With guard,
# @c then_branch is taken when the guard is true and @c else_branch when it is
# false. A false guard without @c else_branch leaves the event unhandled, so it
# propagates to the parent state.
##
@dataclass(frozen=True)
class Transition:
  ##
  # @brief Triggering event identifier.
  ##
  event: str
  ##
  # @brief Condition selecting the branch, or @c None.
  ##
  guard: FunctionRef | ActivityRef | None
  ##
  # @brief Branch taken without guard or when the guard is true.
  ##
  then_branch: Branch
  ##
  # @brief Branch taken when the guard is false, or @c None.
  ##
  else_branch: Branch | None


##
# @brief HSM state, possibly composite.
##
@dataclass(frozen=True)
class State:
  ##
  # @brief State identifier, unique within the HSM.
  ##
  id: str
  ##
  # @brief Callables run when the state is entered.
  ##
  on_entry: tuple[FunctionRef | ActivityRef, ...]
  ##
  # @brief Callables run when the state is exited.
  ##
  on_exit: tuple[FunctionRef | ActivityRef, ...]
  ##
  # @brief Initial transition into a child state, or @c None.
  ##
  initial: InitialTransition | None
  ##
  # @brief Event handlers, at most one per event.
  ##
  transitions: tuple[Transition, ...]
  ##
  # @brief Child states.
  ##
  states: tuple["State", ...]


##
# @brief Activity action node.
##
@dataclass(frozen=True)
class ActionNode:
  ##
  # @brief Node identifier, unique within the activity.
  ##
  id: str
  ##
  # @brief Action called by the node.
  ##
  action: FunctionRef | ActivityRef
  ##
  # @brief Next node identifier.
  ##
  next: str


##
# @brief Activity decision node.
##
@dataclass(frozen=True)
class DecisionNode:
  ##
  # @brief Node identifier, unique within the activity.
  ##
  id: str
  ##
  # @brief Condition selecting the next node.
  ##
  condition: FunctionRef | ActivityRef
  ##
  # @brief Next node identifier when the condition is true.
  ##
  if_true: str
  ##
  # @brief Next node identifier when the condition is false.
  ##
  if_false: str


##
# @brief Activity final node.
##
@dataclass(frozen=True)
class FinalNode:
  ##
  # @brief Node identifier, unique within the activity.
  ##
  id: str
  ##
  # @brief Returned value of a condition activity, otherwise @c None.
  ##
  returns: bool | None


##
# @brief Activity flow run to completion when called.
##
@dataclass(frozen=True)
class Activity:
  ##
  # @brief Activity identifier, unique within its HSM.
  ##
  id: str
  ##
  # @brief Activity file path.
  ##
  path: Path
  ##
  # @brief Whether the activity is a condition, otherwise an action.
  ##
  is_condition: bool
  ##
  # @brief First node identifier.
  ##
  initial: str
  ##
  # @brief Action nodes.
  ##
  action_nodes: tuple[ActionNode, ...]
  ##
  # @brief Decision nodes.
  ##
  decision_nodes: tuple[DecisionNode, ...]
  ##
  # @brief Final nodes.
  ##
  final_nodes: tuple[FinalNode, ...]

  ##
  # @brief Get all the nodes.
  #
  # @return Action, decision and final nodes.
  ##
  def get_nodes(self):
    return (*self.action_nodes, *self.decision_nodes, *self.final_nodes)

  ##
  # @brief Get the nodes in flow order from the initial node.
  #
  # @return Nodes ordered by first reach in a breadth-first traversal.
  ##
  def get_flow_ordered_nodes(self):
    nodes = {node.id: node for node in self.get_nodes()}
    ordered = []
    pending = [self.initial]
    while pending:
      node = nodes[pending.pop(0)]
      if node in ordered:
        continue
      ordered.append(node)
      if isinstance(node, ActionNode):
        pending.append(node.next)
      elif isinstance(node, DecisionNode):
        pending.extend((node.if_true, node.if_false))
    return ordered

  ##
  # @brief Iterate the callables called by the activity nodes.
  #
  # @return Generator of (call, is condition, location) tuples.
  ##
  def iter_callables(self):
    for node in self.action_nodes:
      yield node.action, False, f"node '{node.id}'"
    for decision in self.decision_nodes:
      yield decision.condition, True, f"node '{decision.id}'"


##
# @brief Hierarchical state machine of an active object.
##
@dataclass(frozen=True)
class Hsm:
  ##
  # @brief HSM identifier, unique within the project.
  ##
  id: str
  ##
  # @brief HSM file path.
  ##
  path: Path
  ##
  # @brief Headers declaring the user types referenced by the HSM.
  ##
  includes: tuple[str, ...]
  ##
  # @brief Active object priority, unique within the project.
  ##
  priority: int
  ##
  # @brief Active object event queue length.
  ##
  queue_length: int
  ##
  # @brief Active object variables.
  ##
  variables: tuple[Variable, ...]
  ##
  # @brief User functions called by the HSM and its activities.
  ##
  functions: tuple[Function, ...]
  ##
  # @brief Activities of the HSM.
  ##
  activities: tuple[Activity, ...]
  ##
  # @brief Top-level initial transition.
  ##
  initial: InitialTransition
  ##
  # @brief Top-level states.
  ##
  states: tuple[State, ...]

  ##
  # @brief Iterate all states in depth-first pre-order.
  #
  # @return Generator of (state, parent state or @c None) pairs.
  ##
  def iter_states(self):
    pending = [(state, None) for state in reversed(self.states)]
    while pending:
      state, parent = pending.pop()
      yield state, parent
      pending.extend((child, state) for child in reversed(state.states))

  ##
  # @brief Get the parent of each state.
  #
  # @return Dictionary of state identifier to parent state identifier, or
  # @c None for top-level states.
  ##
  def get_state_parents(self):
    return {
      state.id: parent.id if parent is not None else None
      for state, parent in self.iter_states()
    }

  ##
  # @brief Iterate the callables called by the states.
  #
  # @return Generator of (call, is condition, location) tuples.
  ##
  def iter_state_callables(self):
    for call in self.initial.actions:
      yield call, False, "initial"

    for state, _ in self.iter_states():
      location = f"state '{state.id}'"
      for call in state.on_entry:
        yield call, False, f"{location} on_entry"
      for call in state.on_exit:
        yield call, False, f"{location} on_exit"
      if state.initial is not None:
        for call in state.initial.actions:
          yield call, False, f"{location} initial"
      for transition in state.transitions:
        transition_location = f"{location} transition '{transition.event}'"
        if transition.guard is not None:
          yield transition.guard, True, f"{transition_location} guard"
        for call in transition.then_branch.actions:
          yield call, False, transition_location
        if transition.else_branch is not None:
          for call in transition.else_branch.actions:
            yield call, False, f"{transition_location} else"

  ##
  # @brief Iterate the callables called by the states and by the activities.
  #
  # @return Generator of (file path, call, is condition, location) tuples.
  ##
  def iter_callables(self):
    for item in self.iter_state_callables():
      yield self.path, *item
    for activity in self.activities:
      for item in activity.iter_callables():
        yield activity.path, *item

  ##
  # @brief Get a user function by identifier.
  #
  # @param[in] function_id Function identifier.
  # @return Function, or @c None if it is not declared.
  ##
  def get_function(self, function_id):
    for function in self.functions:
      if function.id == function_id:
        return function
    return None

  ##
  # @brief Get an activity by identifier.
  #
  # @param[in] activity_id Activity identifier.
  # @return Activity, or @c None if it does not exist.
  ##
  def get_activity(self, activity_id):
    for activity in self.activities:
      if activity.id == activity_id:
        return activity
    return None


##
# @brief Validated EDF Model project: shared event catalog and HSMs.
##
@dataclass(frozen=True)
class Project:
  ##
  # @brief Project identifier.
  ##
  id: str
  ##
  # @brief Project file path.
  ##
  path: Path
  ##
  # @brief Headers declaring the user types referenced by the events.
  ##
  includes: tuple[str, ...]
  ##
  # @brief Generated code output directory.
  ##
  output: Path
  ##
  # @brief Number of blocks of the mutable event pool, or @c None when no
  # event has parameters.
  ##
  event_pool_size: int | None
  ##
  # @brief Event catalog shared by all HSMs.
  ##
  events: tuple[Event, ...]
  ##
  # @brief Project HSMs.
  ##
  hsms: tuple[Hsm, ...]

  ##
  # @brief Get an HSM by identifier.
  #
  # @param[in] hsm_id HSM identifier.
  # @return HSM, or @c None if it does not exist.
  ##
  def get_hsm(self, hsm_id):
    for hsm in self.hsms:
      if hsm.id == hsm_id:
        return hsm
    return None

  ##
  # @brief Get an event of the event catalog by identifier.
  #
  # @param[in] event_id Event identifier.
  # @return Event, or @c None if it does not exist.
  ##
  def get_event(self, event_id):
    for event in self.events:
      if event.id == event_id:
        return event
    return None


# ==============================================================================
# FUNCTIONS
# ==============================================================================
