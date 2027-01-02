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
import json
import zlib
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
# @brief Activity called by an HSM: a user function implemented in C.
##
@dataclass(frozen=True)
class Activity:
  ##
  # @brief Activity identifier, unique within the HSM.
  ##
  id: str
  ##
  # @brief Whether the activity is a guard, which returns a boolean value.
  ##
  is_guard: bool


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
  # @brief Activities run before entering the target.
  ##
  activities: tuple[str, ...]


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
  # @brief Activities run when the branch is taken.
  ##
  activities: tuple[str, ...]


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
  # @brief Guard selecting the branch, or @c None.
  ##
  guard: str | None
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
  # @brief Activities run when the state is entered.
  ##
  on_entry: tuple[str, ...]
  ##
  # @brief Activities run when the state is exited.
  ##
  on_exit: tuple[str, ...]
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
  # @brief Iterate the calls to activities made by the HSM.
  #
  # @return Generator of (activity, location) pairs, in model order.
  ##
  def iter_calls(self):
    for activity in self.initial.activities:
      yield Activity(activity, False), "initial"

    for state, _ in self.iter_states():
      location = f"state '{state.id}'"
      for activity in state.on_entry:
        yield Activity(activity, False), f"{location} on_entry"
      for activity in state.on_exit:
        yield Activity(activity, False), f"{location} on_exit"
      if state.initial is not None:
        for activity in state.initial.activities:
          yield Activity(activity, False), f"{location} initial"
      for transition in state.transitions:
        location = f"state '{state.id}' transition '{transition.event}'"
        if transition.guard is not None:
          yield Activity(transition.guard, True), f"{location} guard"
        for activity in transition.then_branch.activities:
          yield Activity(activity, False), location
        if transition.else_branch is not None:
          for activity in transition.else_branch.activities:
            yield Activity(activity, False), f"{location} else"

  ##
  # @brief Get the activities called by the HSM.
  #
  # @return Activities in the order of their first call.
  ##
  def get_activities(self):
    return tuple(dict.fromkeys(activity for activity, _ in self.iter_calls()))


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
  # @brief Get the signature of the elements identified by their position in the
  # traces of the generated code.
  #
  # @return 32-bit checksum of the events, HSMs and states.
  ##
  def get_signature(self):
    elements = [
      [
        [event.id, [[item.name, item.type] for item in event.parameters]]
        for event in self.events
      ],
      [
        [hsm.id, [state.id for state, _ in hsm.iter_states()]]
        for hsm in self.hsms
      ],
    ]
    return zlib.crc32(json.dumps(elements).encode("utf-8"))


# ==============================================================================
# FUNCTIONS
# ==============================================================================
