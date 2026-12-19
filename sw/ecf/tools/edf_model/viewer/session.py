# ==============================================================================
# @brief Debugging session of the EDF Model viewer.
#
# Drives the runtime for the viewer: execution control with breakpoints, and
# the state shown by the browser, with the runtime steps mapped to diagram
# element identifiers for highlighting.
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

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_types import ActivityRef
from sw.ecf.tools.edf_model.model.model_types import FunctionRef
from sw.ecf.tools.edf_model.runtime.runtime import Runtime
from sw.ecf.tools.edf_model.viewer.diagram import build_diagrams
from sw.ecf.tools.edf_model.viewer.diagram import get_branch_row_id
from sw.ecf.tools.edf_model.viewer.diagram import get_call_id
from sw.ecf.tools.edf_model.viewer.diagram import get_diagram_id
from sw.ecf.tools.edf_model.viewer.diagram import get_initial_row_id
from sw.ecf.tools.edf_model.viewer.diagram import get_node_row_id
from sw.ecf.tools.edf_model.viewer.diagram import get_state_part_row_id
from sw.ecf.tools.edf_model.viewer.diagram import get_state_row_id
from sw.ecf.tools.edf_model.viewer.diagram import get_transition_row_id
from sw.ecf.tools.edf_model.viewer.svg import render_svg

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Rows of the state handler dispatches of reserved signals.
##
STATE_PARTS = {"entry": "entry", "exit": "exit", "init": "initial"}

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Error raised by an invalid viewer request.
##
class SessionError(Exception):
  pass


##
# @brief Debugging session of a project running under gdb.
##
class Session:
  ##
  # @brief Start a session stopped at the first step of the execution.
  #
  # @param[in] project Validated project.
  # @param[in] executable Executable generated from the project.
  ##
  def __init__(self, project, executable):
    self.project = project
    self.executable = executable
    self.diagrams = {item.id: item for item in build_diagrams(project)}
    self.parents = {hsm.id: hsm.get_state_parents() for hsm in project.hsms}
    self.breakpoints = {}
    self.runtime = Runtime()
    self.playing = False
    self.traces = []
    self.log_ids = []
    self.reset()

  ##
  # @brief Restart the execution, stopped at its first step.
  ##
  def reset(self):
    self.runtime.init(self.project, self.executable)
    self.playing = False
    self.traces = [{"start": 0, "events": []}]
    self.log_ids = []

  ##
  # @brief Stop the execution.
  ##
  def close(self):
    self.runtime.close()

  ##
  # @brief Run until idle or until a breakpoint after the current step.
  ##
  def play(self):
    self.playing = True
    self.run(check_current=False)

  ##
  # @brief Stop running when events are sent.
  ##
  def pause(self):
    self.playing = False

  ##
  # @brief Execute the next step, entering activities.
  ##
  def step_into(self):
    self.playing = False
    self.runtime.step_into()

  ##
  # @brief Execute the next step, running called activities to completion.
  ##
  def step_over(self):
    self.playing = False
    self.runtime.step_over()

  ##
  # @brief Run until the active activity returns.
  ##
  def step_out(self):
    self.playing = False
    self.runtime.step_out()

  ##
  # @brief Send an event, running it while playing.
  #
  # An event sent while idle starts a new trace. Otherwise it joins the
  # current trace.
  #
  # @param[in] event_id Event identifier.
  # @param[in] parameters Parameter values by name.
  ##
  def send_event(self, event_id, parameters):
    is_idle = not self.runtime.has_pending_execution()
    self.runtime.send_event(event_id, parameters)
    if is_idle:
      start = len(self.runtime.get_execution_log())
      self.traces.append({"start": start, "events": []})
    event = {"event_id": event_id, "parameters": parameters or {}}
    self.traces[-1]["events"].append({**event, "text": describe_event(event)})
    if self.playing:
      self.run(check_current=True)

  ##
  # @brief Set an HSM variable.
  #
  # @param[in] hsm_id HSM identifier.
  # @param[in] name Variable name.
  # @param[in] value Value as C expression text.
  ##
  def set_variable(self, hsm_id, name, value):
    self.runtime.set_variable(hsm_id, name, value)

  ##
  # @brief Add a breakpoint, or remove it if it exists.
  #
  # @param[in] target_id Row or call identifier.
  ##
  def toggle_breakpoint(self, target_id):
    self.get_target_label(target_id)
    if target_id in self.breakpoints:
      del self.breakpoints[target_id]
    else:
      self.breakpoints[target_id] = True

  ##
  # @brief Remove a breakpoint.
  #
  # @param[in] target_id Breakpoint identifier.
  ##
  def remove_breakpoint(self, target_id):
    self.breakpoints.pop(target_id, None)

  ##
  # @brief Enable or disable a breakpoint.
  #
  # @param[in] target_id Breakpoint identifier.
  # @param[in] enabled Whether the breakpoint stops execution.
  ##
  def enable_breakpoint(self, target_id, enabled):
    self.get_breakpoint(target_id)
    self.breakpoints[target_id] = bool(enabled)

  ##
  # @brief Move a breakpoint in the breakpoint list.
  #
  # @param[in] target_id Breakpoint identifier.
  # @param[in] index New position in the list.
  ##
  def move_breakpoint(self, target_id, index):
    enabled = self.get_breakpoint(target_id)
    items = [item for item in self.breakpoints.items() if item[0] != target_id]
    items.insert(max(0, min(int(index), len(items))), (target_id, enabled))
    self.breakpoints = dict(items)

  ##
  # @brief Get the project data shown by the viewer, which does not change
  # during the session.
  #
  # @return Diagrams with their SVG documents, and event catalog.
  ##
  def get_project(self):
    return {
      "diagrams": [
        {
          "id": item.id,
          "kind": item.kind,
          "title": item.title,
          "svg": render_svg(item),
        }
        for item in self.diagrams.values()
      ],
      "events": [
        {
          "id": event.id,
          "parameters": [
            {"name": parameter.name, "type": parameter.type}
            for parameter in event.parameters
          ],
        }
        for event in self.project.events
      ],
    }

  ##
  # @brief Get the state shown by the viewer.
  #
  # @return JSON-serializable session state.
  ##
  def get_state(self):
    runtime = self.runtime
    log = runtime.get_execution_log()
    log_ids = self.get_log_ids(log)
    frames = get_frames(runtime.get_call_stack())
    states = {
      hsm.id: runtime.get_state(hsm.id)["id"] for hsm in self.project.hsms
    }
    return {
      "playing": self.playing,
      "pending": runtime.has_pending_execution(),
      "hsms": [
        {
          "id": hsm.id,
          "state": states[hsm.id],
          "variables": [
            {
              "name": variable.name,
              "type": variable.type,
              "value": runtime.get_variable(hsm.id, variable.name),
            }
            for variable in hsm.variables
          ],
          "queue": [
            describe_event(event) for event in runtime.get_event_queue(hsm.id)
          ],
        }
        for hsm in self.project.hsms
      ],
      "call_stack": [
        {
          "text": describe_step(frame["step"]),
          "ids": self.get_step_ids(frame["step"], log),
        }
        for frame in frames
      ],
      "log": [
        {"text": describe_step(entry["trace"]), "ids": ids}
        for entry, ids in zip(log, log_ids)
      ],
      "traces": self.traces,
      "breakpoints": [
        {
          "id": target_id,
          "label": self.get_target_label(target_id),
          "enabled": enabled,
        }
        for target_id, enabled in self.breakpoints.items()
      ],
      "highlights": self.get_highlights(frames, log, log_ids, states),
    }

  ##
  # @brief Run steps until idle or until a breakpoint is reached.
  #
  # @param[in] check_current Whether the current step can stop execution.
  ##
  def run(self, check_current):
    if check_current and self.is_at_breakpoint():
      self.playing = False
      return
    while self.runtime.step_into():
      if self.is_at_breakpoint():
        self.playing = False
        return

  ##
  # @brief Return whether the current step reaches an enabled breakpoint.
  #
  # @return Whether execution shall stop.
  ##
  def is_at_breakpoint(self):
    frames = get_frames(self.runtime.get_call_stack())
    if not frames:
      return False
    log = self.runtime.get_execution_log()
    step = frames[-1]["step"]
    return any(
      self.breakpoints.get(target_id)
      for target_id in [
        *self.get_step_ids(step, log),
        *self.get_caller_ids(step, log),
      ]
    )

  ##
  # @brief Get the element identifiers to highlight.
  #
  # @param[in] frames Active frames, from outermost to innermost.
  # @param[in] log Execution log.
  # @param[in] log_ids Element identifiers of each execution log entry.
  # @param[in] states Active state identifier by HSM identifier.
  # @return Identifiers by highlight kind.
  ##
  def get_highlights(self, frames, log, log_ids, states):
    # The innermost frame is the current step, the outer ones are frames.
    current = []
    outer = []
    for index, frame in enumerate(frames):
      step_ids = self.get_step_ids(frame["step"], log)
      if index == len(frames) - 1:
        current = step_ids
      else:
        outer.extend(step_ids)
      outer.extend(self.get_caller_ids(frame["step"], log))

    # Active states from the innermost one up to the top-level state.
    active = []
    state_focus = []
    for hsm in self.project.hsms:
      diagram = self.diagrams[get_diagram_id(hsm.id)]
      targets = {row.id: row.target for row in diagram.rows if row.target}
      state_id = states[hsm.id]
      while state_id is not None:
        active.append(get_state_row_id(hsm.id, state_id))
        rows = diagram.state_rows[state_id]
        state_focus.extend(rows)
        state_focus.extend(targets[row] for row in rows if row in targets)
        state_id = self.parents[hsm.id][state_id]

    trace_start = self.traces[-1]["start"]
    trace = [target_id for ids in log_ids[trace_start:] for target_id in ids]
    trace_states = [
      get_state_row_id(entry["trace"]["hsm_id"], entry["trace"]["state_id"])
      for entry in log[trace_start:]
      if entry["trace"]["kind"] == "dispatch"
    ]

    outer = list(dict.fromkeys(outer))
    return {
      "active": active,
      "current": current,
      "frames": outer,
      "trace": trace,
      "state_focus": [*state_focus, *current, *outer],
      "trace_focus": [*trace, *trace_states, *active, *current, *outer],
    }

  ##
  # @brief Get the element identifiers of each execution log entry.
  #
  # Logged entries do not change, so their identifiers are kept and only new
  # entries are mapped.
  #
  # @param[in] log Execution log.
  # @return Step and caller identifiers of each entry.
  ##
  def get_log_ids(self, log):
    for index in range(len(self.log_ids), len(log)):
      step = log[index]["trace"]
      previous = log[:index]
      self.log_ids.append(
        [
          *self.get_step_ids(step, previous),
          *self.get_caller_ids(step, previous),
        ]
      )
    return self.log_ids

  ##
  # @brief Get the identifiers of the elements of a step.
  #
  # A condition with its result is identified by its call and the branch it
  # selects, so the other branch is not part of a trace.
  #
  # @param[in] step Runtime step or execution log trace.
  # @param[in] log Execution log before the step.
  # @return Row and call identifiers.
  ##
  def get_step_ids(self, step, log):
    if step["kind"] != "function":
      return [get_step_row_id(step)]
    target_ids = self.find_call(
      step["caller"], FunctionRef(step["function_id"]), log
    )
    if "result" in step:
      caller_row_id = get_step_row_id(step["caller"])
      target_ids = [
        *target_ids[1:],
        get_branch_row_id(caller_row_id, step["result"]),
      ]
    return target_ids

  ##
  # @brief Get the identifiers of the call that entered an activity, for a step
  # at the initial node of a called activity.
  #
  # @param[in] step Runtime step or execution log trace.
  # @param[in] log Execution log before the step.
  # @return Row and call identifiers, or none for other steps.
  ##
  def get_caller_ids(self, step, log):
    if step["kind"] != "node" or "caller" not in step:
      return []
    hsm = self.project.get_hsm(step["hsm_id"])
    activity = hsm.get_activity(step["activity_id"])
    if step["node_id"] != activity.initial:
      return []
    return self.find_call(step["caller"], ActivityRef(activity.id), log)

  ##
  # @brief Find the call of a function or activity made by a step.
  #
  # An action can be called from both branches of a guarded transition: the
  # branch is the one selected by the last result of its guard.
  #
  # @param[in] caller Step making the call.
  # @param[in] called Called function or activity reference.
  # @param[in] log Execution log before the call.
  # @return Identifiers of the row and of the call, or of the caller row if
  # the call is not found.
  ##
  def find_call(self, caller, called, log):
    caller_row_id = get_step_row_id(caller)
    diagram = self.diagrams[get_step_diagram_id(caller)]
    calls = [
      (row_id, index)
      for row_id in diagram.step_rows.get(caller_row_id, ())
      for index, call in enumerate(diagram.calls.get(row_id, ()))
      if call == called
    ]
    if not calls:
      return [caller_row_id]

    result = get_last_guard_result(caller, log)
    if result is not None:
      branch_id = get_branch_row_id(caller_row_id, result)
      calls = [call for call in calls if call[0] == branch_id] or calls
    row_id, index = calls[0]
    return [row_id, get_call_id(row_id, index)]

  ##
  # @brief Get the label of a breakpoint target.
  #
  # @param[in] target_id Row or call identifier.
  # @return Label.
  ##
  def get_target_label(self, target_id):
    for item in self.diagrams.values():
      if target_id in item.targets:
        return item.targets[target_id]
    raise SessionError(f"unknown breakpoint target '{target_id}'")

  ##
  # @brief Get whether an existing breakpoint is enabled.
  #
  # @param[in] target_id Breakpoint identifier.
  # @return Whether it is enabled.
  ##
  def get_breakpoint(self, target_id):
    if target_id not in self.breakpoints:
      raise SessionError(f"unknown breakpoint '{target_id}'")
    return self.breakpoints[target_id]


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Flatten a runtime call stack.
#
# @param[in] call_stack Runtime call stack, or @c None.
# @return Frames from outermost to innermost.
##
def get_frames(call_stack):
  frames = []
  while call_stack is not None:
    frames.append(call_stack)
    call_stack = call_stack["nested"]
  return frames


##
# @brief Get the diagram of a dispatch, initial or node step.
#
# @param[in] step Runtime step.
# @return Diagram identifier.
##
def get_step_diagram_id(step):
  return get_diagram_id(step["hsm_id"], step.get("activity_id"))


##
# @brief Get the row of a dispatch, initial or node step.
#
# @param[in] step Runtime step.
# @return Row identifier.
##
def get_step_row_id(step):
  hsm_id = step["hsm_id"]
  if step["kind"] == "initial":
    return get_initial_row_id(get_diagram_id(hsm_id))
  if step["kind"] == "node":
    return get_node_row_id(hsm_id, step["activity_id"], step["node_id"])
  if step["event_id"] in STATE_PARTS:
    part = STATE_PARTS[step["event_id"]]
    return get_state_part_row_id(hsm_id, step["state_id"], part)
  return get_transition_row_id(hsm_id, step["state_id"], step["event_id"])


##
# @brief Get the last guard result of a step.
#
# @param[in] caller Dispatch or node step.
# @param[in] log Execution log.
# @return Last result of a condition called by the step, or @c None.
##
def get_last_guard_result(caller, log):
  for entry in reversed(log):
    trace = entry["trace"]
    if trace["kind"] == "function" and trace["caller"] == caller:
      if "result" in trace:
        return trace["result"]
    # Results logged before the caller step belong to an earlier dispatch.
    elif trace == caller:
      return None
  return None


##
# @brief Describe an event.
#
# @param[in] event Event identifier and parameters.
# @return Text.
##
def describe_event(event):
  parameters = ", ".join(
    f"{name}={value}" for name, value in event["parameters"].items()
  )
  return (
    f"{event['event_id']}({parameters})" if parameters else event["event_id"]
  )


##
# @brief Describe a step.
#
# @param[in] step Runtime step or execution log trace.
# @return Text.
##
def describe_step(step):
  if step["kind"] == "dispatch":
    return f"{step['hsm_id']} {step['state_id']}: {describe_event(step)}"
  if step["kind"] == "initial":
    return f"{step['hsm_id']}: initial"
  if step["kind"] == "node":
    return f"{step['hsm_id']} {step['activity_id']}: {step['node_id']}"
  text = f"{step['hsm_id']}: {step['function_id']}()"
  if "result" in step:
    text += f" = {'true' if step['result'] else 'false'}"
  return text
