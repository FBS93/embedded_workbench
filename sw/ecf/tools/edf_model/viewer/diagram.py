# ==============================================================================
# @brief Diagrams of the HSMs and activities of an EDF Model project.
#
# Builds, from the model, the rows of each diagram in the linear notation: one
# row per state, activity node or behavior, indented as in the model and with
# stable identifiers. Rows hold no geometry: the SVG module draws them.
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
from sw.ecf.tools.edf_model.model.model_types import ActionNode
from sw.ecf.tools.edf_model.model.model_types import ActivityRef
from sw.ecf.tools.edf_model.model.model_types import DecisionNode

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
  # @brief Style name: keyword, state, node, trigger, guard, call or value.
  ##
  style: str
  ##
  # @brief Identifier of a call, otherwise @c None.
  ##
  id: str | None = None
  ##
  # @brief Diagram opened by an activity call, otherwise @c None.
  ##
  link: str | None = None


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
  # @brief Leading shape: initial, choice or final, or @c None.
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


##
# @brief Diagram of an HSM or of an activity.
##
@dataclass(frozen=True)
class Diagram:
  ##
  # @brief Diagram identifier, unique in the project.
  ##
  id: str
  ##
  # @brief Diagram kind: hsm or activity.
  ##
  kind: str
  ##
  # @brief Diagram title.
  ##
  title: str
  ##
  # @brief Rows from top to bottom.
  ##
  rows: tuple[Row, ...]
  ##
  # @brief Executables of each row with calls, by row identifier, in segment
  # order.
  ##
  calls: dict
  ##
  # @brief Rows holding the calls of each step row, including itself.
  ##
  step_rows: dict
  ##
  # @brief Rows of each state: the state row and its behavior rows.
  ##
  state_rows: dict
  ##
  # @brief Breakpoint labels by row or call identifier.
  ##
  targets: dict


##
# @brief Builder of the rows of one diagram.
##
class DiagramBuilder:
  ##
  # @brief Create an empty builder.
  #
  # @param[in] hsm HSM owning the diagram.
  # @param[in] diagram_id Diagram identifier.
  # @param[in] kind Diagram kind.
  # @param[in] title Diagram title.
  ##
  def __init__(self, hsm, diagram_id, kind, title):
    self.hsm = hsm
    self.diagram_id = diagram_id
    self.kind = kind
    self.title = title
    self.rows = []
    self.calls = {}
    self.step_rows = {}
    self.state_rows = {}
    self.targets = {}

  ##
  # @brief Append a row.
  #
  # @param[in] row_id Row identifier.
  # @param[in] depth Indentation level.
  # @param[in] segments Text fragments before the calls.
  # @param[in] shape Leading shape, or @c None.
  # @param[in] calls Functions and activities called by the row, shown after a
  # slash.
  # @param[in] guard Condition called by the row, shown between brackets, or
  # @c None.
  # @param[in] context Text of the element owning the row, used in the
  # breakpoint labels of the row and of its calls.
  # @param[in] is_step Whether the runtime stops at the row, which makes it a
  # breakpoint target.
  # @param[in] kwargs Other row fields.
  # @return Appended row.
  ##
  def add_row(
    self,
    row_id,
    depth,
    segments,
    shape=None,
    calls=(),
    guard=None,
    context=None,
    is_step=False,
    **kwargs,
  ):
    segments = list(segments)
    called = []
    if guard is not None:
      segments.append(Segment("[", "guard"))
      segments.append(self.build_call(row_id, len(called), guard))
      segments.append(Segment("]", "guard"))
      called.append(guard)
    for index, call in enumerate(calls):
      segments.append(Segment(" / " if index == 0 else ", ", "keyword"))
      segments.append(self.build_call(row_id, len(called), call))
      called.append(call)

    row = Row(row_id, depth, shape, tuple(segments), **kwargs)
    self.rows.append(row)

    # Calls and step rows are the breakpoint targets.
    if called:
      self.calls[row_id] = tuple(called)
      for segment in row.segments:
        if segment.id is not None:
          self.targets[segment.id] = f"{self.title}: {context} · {segment.text}"
    if is_step:
      self.targets[row_id] = f"{self.title}: {context}"
    return row

  ##
  # @brief Build the segment of a call.
  #
  # @param[in] row_id Row identifier.
  # @param[in] index Call index within the row.
  # @param[in] call Function or activity reference.
  # @return Segment.
  ##
  def build_call(self, row_id, index, call):
    call_id = get_call_id(row_id, index)
    if isinstance(call, ActivityRef):
      link = get_diagram_id(self.hsm.id, call.id)
      return Segment(call.id, "call activity", call_id, link)
    return Segment(call.id, "call", call_id)

  ##
  # @brief Register the rows holding the calls of a step row.
  #
  # @param[in] step_row_id Step row identifier.
  # @param[in] row_ids Rows holding its calls, including itself.
  ##
  def add_step(self, step_row_id, row_ids):
    self.step_rows[step_row_id] = tuple(row_ids)

  ##
  # @brief Build the diagram.
  #
  # @return Diagram.
  ##
  def build(self):
    return Diagram(
      id=self.diagram_id,
      kind=self.kind,
      title=self.title,
      rows=tuple(self.rows),
      calls=self.calls,
      step_rows=self.step_rows,
      state_rows=self.state_rows,
      targets=self.targets,
    )


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Get the identifier of a diagram.
#
# @param[in] hsm_id HSM identifier.
# @param[in] activity_id Activity identifier, or @c None for the HSM diagram.
# @return Diagram identifier.
##
def get_diagram_id(hsm_id, activity_id=None):
  return hsm_id if activity_id is None else f"{hsm_id}/{activity_id}"


##
# @brief Get the identifier of the top-level initial row of a diagram.
#
# @param[in] diagram_id Diagram identifier.
# @return Row identifier.
##
def get_initial_row_id(diagram_id):
  return f"{diagram_id}/initial"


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
# @brief Get the identifier of an entry, exit or initial row of a state.
#
# @param[in] hsm_id HSM identifier.
# @param[in] state_id State identifier.
# @param[in] part Row part: entry, exit or initial.
# @return Row identifier.
##
def get_state_part_row_id(hsm_id, state_id, part):
  return f"{get_state_row_id(hsm_id, state_id)}/{part}"


##
# @brief Get the identifier of a transition row.
#
# @param[in] hsm_id HSM identifier.
# @param[in] state_id Identifier of the state handling the event.
# @param[in] event_id Event identifier.
# @return Row identifier.
##
def get_transition_row_id(hsm_id, state_id, event_id):
  return f"{get_state_row_id(hsm_id, state_id)}/on/{event_id}"


##
# @brief Get the identifier of an activity node row.
#
# @param[in] hsm_id HSM identifier.
# @param[in] activity_id Activity identifier.
# @param[in] node_id Node identifier.
# @return Row identifier.
##
def get_node_row_id(hsm_id, activity_id, node_id):
  return f"{get_diagram_id(hsm_id, activity_id)}/node/{node_id}"


##
# @brief Get the identifier of a branch row of a choice.
#
# @param[in] owner_row_id Identifier of the transition or decision row.
# @param[in] is_then Whether it is the branch taken on a true condition.
# @return Row identifier.
##
def get_branch_row_id(owner_row_id, is_then):
  return f"{owner_row_id}/{'then' if is_then else 'else'}"


##
# @brief Get the identifier of the row with the call and the next node of an
# activity action node.
#
# @param[in] node_row_id Action node row identifier.
# @return Row identifier.
##
def get_next_row_id(node_row_id):
  return f"{node_row_id}/next"


##
# @brief Get the identifier of a call of a row.
#
# @param[in] row_id Row identifier.
# @param[in] index Call index within the row.
# @return Call identifier.
##
def get_call_id(row_id, index):
  return f"{row_id}/call/{index}"


##
# @brief Build the diagrams of a project.
#
# @param[in] project Validated project.
# @return Diagrams: each HSM followed by its activities.
##
def build_diagrams(project):
  diagrams = []
  for hsm in project.hsms:
    diagrams.append(build_hsm_diagram(hsm))
    diagrams.extend(
      build_activity_diagram(hsm, activity) for activity in hsm.activities
    )
  return diagrams


##
# @brief Build the diagram of an HSM.
#
# States are listed in model order, each followed by its entry, exit, initial
# and transition rows and then by its substates.
#
# @param[in] hsm HSM.
# @return Diagram.
##
def build_hsm_diagram(hsm):
  diagram_id = get_diagram_id(hsm.id)
  builder = DiagramBuilder(hsm, diagram_id, "hsm", hsm.id)

  initial_row_id = get_initial_row_id(diagram_id)
  builder.add_row(
    initial_row_id,
    0,
    [Segment("initial", "keyword")],
    shape="initial",
    calls=hsm.initial.actions,
    target=get_state_row_id(hsm.id, hsm.initial.target),
    context="initial",
  )
  builder.add_step(initial_row_id, [initial_row_id])

  for state in hsm.states:
    add_state_rows(builder, hsm, state, 0)
  return builder.build()


##
# @brief Add the rows of a state and its substates to an HSM diagram.
#
# @param[in,out] builder Builder of the HSM diagram.
# @param[in] hsm HSM.
# @param[in] state State.
# @param[in] depth Indentation depth of the state row.
##
def add_state_rows(builder, hsm, state, depth):
  state_row_id = get_state_row_id(hsm.id, state.id)
  builder.add_row(
    state_row_id, depth, [Segment(state.id, "state")], has_rail=True
  )
  row_ids = [state_row_id]

  for part, actions in (("entry", state.on_entry), ("exit", state.on_exit)):
    if actions:
      row_id = get_state_part_row_id(hsm.id, state.id, part)
      builder.add_row(
        row_id,
        depth + 1,
        [Segment(part, "keyword")],
        calls=actions,
        context=f"{state.id} {part}",
        is_step=True,
      )
      builder.add_step(row_id, [row_id])
      row_ids.append(row_id)

  if state.initial is not None:
    row_id = get_state_part_row_id(hsm.id, state.id, "initial")
    builder.add_row(
      row_id,
      depth + 1,
      [Segment("initial", "keyword")],
      shape="initial",
      calls=state.initial.actions,
      target=get_state_row_id(hsm.id, state.initial.target),
      context=f"{state.id} initial",
      is_step=True,
    )
    builder.add_step(row_id, [row_id])
    row_ids.append(row_id)

  for transition in state.transitions:
    row_id = get_transition_row_id(hsm.id, state.id, transition.event)
    context = f"{state.id} {transition.event}"
    trigger = Segment(transition.event, "trigger")
    if transition.guard is None:
      branch = transition.then_branch
      builder.add_row(
        row_id,
        depth + 1,
        [trigger],
        calls=branch.actions,
        target=get_target_row_id(hsm, branch),
        is_internal=branch.target is None,
        context=context,
        is_step=True,
      )
      step_row_ids = [row_id]
    else:
      builder.add_row(
        row_id,
        depth + 1,
        [trigger],
        shape="choice",
        context=context,
        is_step=True,
      )
      step_row_ids = [row_id]
      branches = [(True, transition.then_branch)]
      if transition.else_branch is not None:
        branches.append((False, transition.else_branch))
      for is_then, branch in branches:
        step_row_ids.append(
          add_branch_row(
            builder,
            hsm,
            row_id,
            is_then,
            depth + 2,
            branch,
            transition.guard,
            context,
          )
        )
    builder.add_step(row_id, step_row_ids)
    row_ids.extend(step_row_ids)

  builder.state_rows[state.id] = tuple(row_ids)
  for child in state.states:
    add_state_rows(builder, hsm, child, depth + 1)


##
# @brief Add the row of a guarded transition branch to an HSM diagram.
#
# @param[in,out] builder Builder of the HSM diagram.
# @param[in] hsm HSM.
# @param[in] owner_row_id Row of the guarded transition.
# @param[in] is_then Whether the branch is taken when the guard is true.
# @param[in] depth Indentation depth of the row.
# @param[in] branch Branch.
# @param[in] guard Guard call of the transition.
# @param[in] context Context text of the transition.
# @return Row identifier.
##
def add_branch_row(
  builder, hsm, owner_row_id, is_then, depth, branch, guard, context
):
  row_id = get_branch_row_id(owner_row_id, is_then)
  segments = [] if is_then else [Segment("[else]", "guard")]
  guard_text = guard.id if is_then else "else"
  builder.add_row(
    row_id,
    depth,
    segments,
    calls=branch.actions,
    guard=guard if is_then else None,
    target=get_target_row_id(hsm, branch),
    is_internal=branch.target is None,
    context=f"{context} [{guard_text}]",
  )
  return row_id


##
# @brief Build the diagram of an activity.
#
# Nodes are listed in flow order from the initial node. An action node is
# followed by a row with its call, which points to the next node unless the
# next node is the following row.
#
# @param[in] hsm HSM owning the activity.
# @param[in] activity Activity.
# @return Diagram.
##
def build_activity_diagram(hsm, activity):
  diagram_id = get_diagram_id(hsm.id, activity.id)
  builder = DiagramBuilder(hsm, diagram_id, "activity", activity.id)
  builder.add_row(
    get_initial_row_id(diagram_id),
    0,
    [Segment("initial", "keyword")],
    shape="initial",
  )

  nodes = activity.get_flow_ordered_nodes()
  for position, node in enumerate(nodes):
    row_id = get_node_row_id(hsm.id, activity.id, node.id)
    context = node.id

    if isinstance(node, ActionNode):
      builder.add_row(
        row_id,
        0,
        [Segment(node.id, "node")],
        has_rail=True,
        context=context,
        is_step=True,
      )
      following = nodes[position + 1] if position + 1 < len(nodes) else None
      next_row_id = get_next_row_id(row_id)
      builder.add_row(
        next_row_id,
        1,
        [],
        calls=(node.action,),
        target=(
          None
          if following is not None and following.id == node.next
          else get_node_row_id(hsm.id, activity.id, node.next)
        ),
        context=context,
      )
      builder.add_step(row_id, [row_id, next_row_id])
    elif isinstance(node, DecisionNode):
      builder.add_row(
        row_id,
        0,
        [Segment(node.id, "node")],
        shape="choice",
        has_rail=True,
        context=context,
        is_step=True,
      )
      then_row_id = get_branch_row_id(row_id, True)
      builder.add_row(
        then_row_id,
        1,
        [],
        guard=node.condition,
        target=get_node_row_id(hsm.id, activity.id, node.if_true),
        context=context,
      )
      else_row_id = get_branch_row_id(row_id, False)
      builder.add_row(
        else_row_id,
        1,
        [Segment("[else]", "guard")],
        target=get_node_row_id(hsm.id, activity.id, node.if_false),
      )
      builder.add_step(row_id, [row_id, then_row_id, else_row_id])
    else:
      segments = [Segment(node.id, "node")]
      if node.returns is not None:
        segments.append(Segment(" = ", "keyword"))
        segments.append(Segment("true" if node.returns else "false", "value"))
      builder.add_row(
        row_id,
        0,
        segments,
        shape="final",
        has_rail=True,
        context=context,
        is_step=True,
      )
      builder.add_step(row_id, [row_id])

  return builder.build()


##
# @brief Get the row pointed to by a transition branch.
#
# @param[in] hsm HSM.
# @param[in] branch Transition branch.
# @return Target state row identifier, or @c None for an internal transition.
##
def get_target_row_id(hsm, branch):
  if branch.target is None:
    return None
  return get_state_row_id(hsm.id, branch.target)
