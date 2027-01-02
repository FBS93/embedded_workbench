# ==============================================================================
# @brief Linear diagrams of the HSMs of EDF Model.
#
# Builds the rows of a diagram from the model, without geometry.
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
# @brief Text fragment of a row.
##
@dataclass(frozen=True)
class Segment:
  ##
  # @brief Displayed text.
  ##
  text: str
  ##
  # @brief Style name: keyword, state, trigger, guard or call.
  ##
  style: str


##
# @brief Row of a diagram.
##
@dataclass(frozen=True)
class Row:
  ##
  # @brief Row identifier, unique in the project.
  ##
  id: str
  ##
  # @brief Indentation level.
  ##
  depth: int
  ##
  # @brief Leading shape: initial or choice, or @c None.
  ##
  shape: str | None
  ##
  # @brief Text fragments.
  ##
  segments: tuple[Segment, ...]
  ##
  # @brief Whether the row draws a rail, so other rows can point to it.
  ##
  has_rail: bool = False
  ##
  # @brief Identifier of the row pointed to, or @c None.
  ##
  target: str | None = None
  ##
  # @brief Whether the row is an internal transition.
  ##
  is_internal: bool = False

  ##
  # @brief Get the row text.
  #
  # @return Concatenated segment texts.
  ##
  def get_text(self):
    return "".join(segment.text for segment in self.segments)


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Get the identifier of a state row.
#
# @param[in] hsm_id HSM identifier.
# @param[in] state_id State identifier.
# @return Row identifier.
##
def get_state_row_id(hsm_id, state_id):
  return f"{hsm_id}/state/{state_id}"


##
# @brief Build the diagram of an HSM.
#
# States are listed in model order, each followed by its entry, exit, initial
# and transition rows and then by its substates.
#
# @param[in] hsm HSM.
# @return Rows from top to bottom.
##
def build_diagram(hsm):
  rows = [build_initial_row(hsm, hsm.id, 0, hsm.initial)]
  for state in hsm.states:
    rows.extend(build_state_rows(hsm, state, 0))
  return tuple(rows)


##
# @brief Build the rows of a state and its substates.
#
# @param[in] hsm HSM.
# @param[in] state State.
# @param[in] depth Indentation level of the state row.
# @return Rows.
##
def build_state_rows(hsm, state, depth):
  state_row_id = get_state_row_id(hsm.id, state.id)
  rows = [
    Row(state_row_id, depth, None, (Segment(state.id, "state"),), has_rail=True)
  ]

  for part, activities in (("entry", state.on_entry), ("exit", state.on_exit)):
    if activities:
      segments = (
        Segment(part, "keyword"),
        *build_activity_segments(activities),
      )
      rows.append(Row(f"{state_row_id}/{part}", depth + 1, None, segments))

  if state.initial is not None:
    rows.append(build_initial_row(hsm, state_row_id, depth + 1, state.initial))

  for transition in state.transitions:
    row_id = f"{state_row_id}/on/{transition.event}"
    trigger = Segment(transition.event, "trigger")
    if transition.guard is None:
      rows.append(
        build_branch_row(
          hsm, row_id, depth + 1, trigger, transition.then_branch
        )
      )
      continue

    rows.append(Row(row_id, depth + 1, "choice", (trigger,)))
    guard = Segment(f"[{transition.guard}]", "guard")
    rows.append(
      build_branch_row(
        hsm, f"{row_id}/then", depth + 2, guard, transition.then_branch
      )
    )
    if transition.else_branch is not None:
      guard = Segment("[else]", "guard")
      rows.append(
        build_branch_row(
          hsm, f"{row_id}/else", depth + 2, guard, transition.else_branch
        )
      )

  for child in state.states:
    rows.extend(build_state_rows(hsm, child, depth + 1))
  return rows


##
# @brief Build the row of an initial transition.
#
# @param[in] hsm HSM.
# @param[in] owner_id Identifier of the HSM or state row owning the transition.
# @param[in] depth Indentation level.
# @param[in] initial Initial transition.
# @return Row.
##
def build_initial_row(hsm, owner_id, depth, initial):
  return Row(
    f"{owner_id}/initial",
    depth,
    "initial",
    (
      Segment("initial", "keyword"),
      *build_activity_segments(initial.activities),
    ),
    target=get_state_row_id(hsm.id, initial.target),
  )


##
# @brief Build the row of a transition branch.
#
# @param[in] hsm HSM.
# @param[in] row_id Row identifier.
# @param[in] depth Indentation level.
# @param[in] label Trigger or guard shown before the activities.
# @param[in] branch Transition branch.
# @return Row.
##
def build_branch_row(hsm, row_id, depth, label, branch):
  is_internal = branch.target is None
  return Row(
    row_id,
    depth,
    None,
    (label, *build_activity_segments(branch.activities)),
    target=None if is_internal else get_state_row_id(hsm.id, branch.target),
    is_internal=is_internal,
  )


##
# @brief Build the text fragments of some activities, shown after a slash.
#
# @param[in] activities Activities.
# @return Segments.
##
def build_activity_segments(activities):
  if not activities:
    return ()
  return Segment(" / ", "keyword"), Segment(", ".join(activities), "call")
