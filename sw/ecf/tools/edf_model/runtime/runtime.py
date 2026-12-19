# ==============================================================================
# @brief Runtime that executes the generated executable under gdb.
#
# The generated C code runs unmodified on the host. Python drives it through
# gdb/MI, stepping source lines until a model element (state handler, activity
# node or user function) is reached, and exposes a model-level debugging API.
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
import re
import select
import time
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
from pygdbmi.gdbcontroller import GdbController

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.codegen import naming

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Maximum time to wait for one gdb command to complete.
##
COMMAND_TIMEOUT_SEC = 10.0

##
# @brief Names of the EDF reserved signals dispatched to state handlers.
#
# Values of @c EDF_HSM_ENTRY_SIGNAL, @c EDF_HSM_EXIT_SIGNAL and
# @c EDF_HSM_INIT_SIGNAL.
##
RESERVED_SIGNALS = {1: "entry", 2: "exit", 3: "init"}

##
# @brief Function where EDF waits when no active object has events.
##
IDLE_FUNCTION = "EDF_onIdle"

##
# @brief Matches the switch case of an activity node in the generated source.
##
NODE_CASE_PATTERN = re.compile(r"\s*case (?P<node>\w+):")

##
# @brief gdb convenience variable holding the event being sent.
##
EVENT_VARIABLE = "$edf_model_event"

##
# @brief Matches the function name printed by gdb for a function pointer.
##
FUNCTION_POINTER_PATTERN = re.compile(r"<(?P<name>\w+)>")

##
# @brief Matches an integer printed by gdb, optionally followed by a character.
##
INTEGER_PATTERN = re.compile(r"^-?\d+(\s'.*')?$")

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Error raised when the execution cannot be controlled.
##
class ExecutionError(Exception):
  pass


##
# @brief Model-level runtime of an EDF Model project running under gdb.
#
# Execution stops at steps: a state handling an event (entry, exit, initial
# transition or modeled transition), an activity node or a user function call.
# Model elements without code in the executable, such as nodes removed by
# optimization, are not steps. The runtime starts paused at the first step.
##
class Runtime:
  ##
  # @brief Create a runtime without project.
  ##
  def __init__(self):
    self.project = None
    self.gdb = None
    self.token = 0
    self.thread_id = None
    self.frame = None
    self.paused = True
    self.execution_log = []
    self.signals = {}
    self.state_handlers = {}
    self.initial_handlers = {}
    self.activity_functions = {}
    self.user_functions = {}
    self.activity_nodes = {}
    self.step_addresses = {}

  ##
  # @brief Start the execution of a project and stop at its first step.
  #
  # @param[in] project Validated project.
  # @param[in] executable Executable generated from the project.
  ##
  def init(self, project, executable):
    self.close()
    self.project = project
    self.thread_id = None
    self.frame = None
    self.paused = True
    self.execution_log = []
    self.build_lookups()

    self.gdb = GdbController(
      ["gdb", "--nx", "--quiet", "--interpreter=mi3", str(executable)]
    )
    self.command("-gdb-set confirm off")
    for event in project.events:
      signal = self.evaluate_int(f"(int){naming.get_signal(event.id)}")
      self.signals[signal] = event.id

    # Addresses are resolved once started, as the executable is relocated.
    self.execute("-exec-run --start")
    self.build_step_addresses()
    self.command(f"-break-insert {IDLE_FUNCTION}")
    self.step_to_next()

  ##
  # @brief Stop the execution and gdb.
  ##
  def close(self):
    if self.gdb is not None:
      self.gdb.exit()
      self.gdb = None

  ##
  # @brief Resume execution until it is idle.
  #
  # Execution stays resumed, so later events run to completion when sent.
  #
  # @return Whether any step was executed.
  ##
  def play(self):
    self.paused = False
    did_work = False
    while self.run_step():
      did_work = True
    return did_work

  ##
  # @brief Pause execution, so later events wait at their first step.
  ##
  def pause(self):
    self.paused = True

  ##
  # @brief Return whether execution is paused.
  #
  # @return Whether execution is paused.
  ##
  def is_paused(self):
    return self.paused

  ##
  # @brief Pause and execute the next step, entering nested activities.
  #
  # @return Whether a step was executed.
  ##
  def step_into(self):
    self.paused = True
    return self.run_step()

  ##
  # @brief Pause and execute the next step, running nested activities to
  # completion.
  #
  # @return Whether a step was executed.
  ##
  def step_over(self):
    depth = len(self.get_frames())
    if not self.step_into():
      return False
    while len(self.get_frames()) > depth and self.run_step():
      pass
    return True

  ##
  # @brief Pause and run until the active activity returns to its caller.
  #
  # @return Whether a step was executed.
  ##
  def step_out(self):
    depth = len(self.get_frames())
    if depth <= 1:
      return self.step_over()
    if not self.step_into():
      return False
    while len(self.get_frames()) >= depth and self.run_step():
      pass
    return True

  ##
  # @brief Publish an event to the active objects subscribed to it.
  #
  # When paused, execution stops at the next step. Otherwise it runs until the
  # execution is idle.
  #
  # @param[in] event_id Event identifier.
  # @param[in] parameters Parameter values by name, or @c None. Arrays are
  # given as lists, nested for several dimensions.
  ##
  def send_event(self, event_id, parameters=None):
    event = self.get_event(event_id)
    parameters = parameters or {}
    expected = [parameter.name for parameter in event.parameters]
    if sorted(parameters) != sorted(expected):
      raise ExecutionError(
        f"event '{event_id}' expects parameters {expected}, got "
        f"{list(parameters)}"
      )

    # Published from gdb as the application would, through the EDF API.
    if event.parameters:
      event_type = naming.get_event_type(event.id)
      self.evaluate(
        f"{EVENT_VARIABLE} = EDF_event_initMutable(sizeof({event_type}), "
        f"(int){naming.get_signal(event.id)})"
      )
      pointer = f"(({event_type}*){EVENT_VARIABLE})"
      for parameter in event.parameters:
        for target, value in iter_assignments(
          f"{pointer}->{parameter.name}", parameters[parameter.name]
        ):
          self.evaluate(f"{target} = {format_value(value)}")
      self.evaluate(f"EDF_activeObject_publish(&{pointer}->super)")
    else:
      instance = naming.get_event_instance(event.id)
      self.evaluate(f"EDF_activeObject_publish(&{instance})")

    # From idle, return from the idle callback so EDF dispatches the event.
    if self.is_idle():
      self.execute("-exec-finish")
      self.step_to_next()
    if not self.paused:
      self.play()

  ##
  # @brief Get the active state of an HSM.
  #
  # @param[in] hsm_id HSM identifier.
  # @return Dictionary with the active state identifier, or @c None before the
  # HSM enters its first state.
  ##
  def get_state(self, hsm_id):
    hsm = self.get_hsm(hsm_id)
    # The current state is a handler pointer, printed by gdb with its name.
    text = self.evaluate(f"{get_instance(hsm_id)}.super.super.current_state")
    match = FUNCTION_POINTER_PATTERN.search(text)
    source = naming.get_active_object_source(hsm.id)
    found = self.state_handlers.get((source, match["name"])) if match else None
    return {"id": found[1].id if found else None}

  ##
  # @brief Get the events waiting in the queue of an HSM.
  #
  # @param[in] hsm_id HSM identifier.
  # @return Events in dispatch order, as dictionaries with the event
  # identifier and its parameters.
  ##
  def get_event_queue(self, hsm_id):
    self.get_hsm(hsm_id)
    queue = f"{get_instance(hsm_id)}.super.e_queue"
    if self.evaluate_int(f"{queue}.front_e == 0"):
      return []

    # The front event is kept apart, followed by the ring buffer from its tail.
    end = self.evaluate_int(f"{queue}.end")
    tail = self.evaluate_int(f"{queue}.tail")
    count = end + 1 - self.evaluate_int(f"{queue}.n_free")
    pointers = [f"{queue}.front_e"]
    pointers.extend(
      f"{queue}.ring[{(tail - index) % end}]" for index in range(count - 1)
    )
    return [self.read_event(pointer) for pointer in pointers]

  ##
  # @brief Return whether execution is stopped at a step.
  #
  # @return @c False when the execution is idle.
  ##
  def has_pending_execution(self):
    return not self.is_idle()

  ##
  # @brief Get the step where execution is stopped.
  #
  # @return Step with its frame metadata, or @c None when idle.
  ##
  def get_next_step(self):
    frames = self.get_frames()
    return frames[-1] if frames else None

  ##
  # @brief Get the steps of every active HSM and activity frame.
  #
  # @return Outermost frame step with its nested frame step under @c nested,
  # or @c None when idle.
  ##
  def get_call_stack(self):
    call_stack = None
    for frame in reversed(self.get_frames()):
      call_stack = {**frame, "nested": call_stack}
    return call_stack

  ##
  # @brief Get the innermost active HSM or activity frame.
  #
  # @return Frame metadata, or @c None when idle.
  ##
  def get_active_frame(self):
    step = self.get_next_step()
    if step is None:
      return None
    return {"runtime": step["runtime"], "model_id": step["model_id"]}

  ##
  # @brief Get the executed steps.
  #
  # @return Executed steps with their frame metadata, in execution order.
  ##
  def get_execution_log(self):
    return self.execution_log

  ##
  # @brief Get the value of an HSM variable.
  #
  # @param[in] hsm_id HSM identifier.
  # @param[in] name Variable name.
  # @return Value as bool, int or float, or as gdb text for other types.
  ##
  def get_variable(self, hsm_id, name):
    self.get_hsm(hsm_id)
    return parse_value(self.evaluate(f"{get_instance(hsm_id)}.{name}"))

  ##
  # @brief Set the value of an HSM variable.
  #
  # @param[in] hsm_id HSM identifier.
  # @param[in] name Variable name.
  # @param[in] value Value as bool, int or float, or as C expression text.
  ##
  def set_variable(self, hsm_id, name, value):
    self.get_hsm(hsm_id)
    self.evaluate(f"{get_instance(hsm_id)}.{name} = {format_value(value)}")

  ##
  # @brief Build the lookups from generated symbols to model elements.
  ##
  def build_lookups(self):
    self.signals = {}
    self.state_handlers = {}
    self.initial_handlers = {}
    self.activity_functions = {}
    self.user_functions = {}

    for hsm in self.project.hsms:
      source = naming.get_active_object_source(hsm.id)
      self.initial_handlers[(source, naming.get_initial_handler())] = hsm
      for state, _ in hsm.iter_states():
        handler = naming.get_state_handler(state.id)
        self.state_handlers[(source, handler)] = (hsm, state)

      for activity in hsm.activities:
        function = naming.get_activity_function(hsm.id, activity.id)
        self.activity_functions[function] = (hsm, activity)

      for function in hsm.functions:
        name = naming.get_user_function(hsm.id, function.id)
        self.user_functions[name] = (hsm, function.id, function.is_condition)

  ##
  # @brief Build the code addresses of the model steps.
  #
  # Activity nodes are located at the first statement of their switch case,
  # and are steps only if that line has code in the executable.
  ##
  def build_step_addresses(self):
    self.activity_nodes = {}
    self.step_addresses = {}
    reserved = {name: signal for signal, name in RESERVED_SIGNALS.items()}
    events = {event_id: signal for signal, event_id in self.signals.items()}
    # A state handler is a step only for the signals its state handles.
    for (source, handler), (_, state) in self.state_handlers.items():
      handled = {events[transition.event] for transition in state.transitions}
      if state.on_entry:
        handled.add(reserved["entry"])
      if state.on_exit:
        handled.add(reserved["exit"])
      if state.initial is not None:
        handled.add(reserved["init"])
      if handled:
        for location in self.resolve(f"{source}:{handler}"):
          self.step_addresses[location["addr"]] = handled

    for function, (_, activity) in self.activity_functions.items():
      path = Path(self.resolve(function)[0]["fullname"])
      lines = path.read_text(encoding="utf-8").splitlines()
      nodes = {
        naming.get_activity_node(activity.id, node.id): node.id
        for node in activity.get_nodes()
      }
      for index, text in enumerate(lines):
        # A node is located at the first statement of its case, after any brace.
        match = NODE_CASE_PATTERN.match(text)
        if match is None or match["node"] not in nodes:
          continue
        line = next(
          number + 1
          for number in range(index + 1, len(lines))
          if lines[number].strip() != "{"
        )
        self.activity_nodes[(function, line)] = nodes[match["node"]]

        # A line without code resolves to another line, so it is not a step.
        for location in self.resolve(f"{path.name}:{line}"):
          if int(location["line"]) == line:
            self.step_addresses[location["addr"]] = None

    for function in self.user_functions:
      for location in self.resolve(function):
        self.step_addresses[location["addr"]] = None

  ##
  # @brief Resolve a source location to its code addresses.
  #
  # @param[in] location gdb location.
  # @return gdb breakpoint locations, with their address, file and line.
  ##
  def resolve(self, location):
    breakpoint = self.command(f"-break-insert {location}")["bkpt"]
    self.command(f"-break-delete {breakpoint['number']}")
    return breakpoint.get("locations", [breakpoint])

  ##
  # @brief Step source lines until a model step or the idle point is reached.
  ##
  def step_to_next(self):
    while True:
      self.execute("-exec-step")
      if self.is_idle() or self.is_step(self.frame["addr"]):
        return

  ##
  # @brief Return whether execution stopped at a model step.
  #
  # @param[in] address Code address where execution stopped.
  # @return Whether the address is a step, handling the dispatched signal in
  # the case of a state handler.
  ##
  def is_step(self, address):
    if address not in self.step_addresses:
      return False
    handled = self.step_addresses[address]
    return (
      handled is None
      or self.evaluate_int(f"{naming.EVENT_ARGUMENT}->sig") in handled
    )

  ##
  # @brief Execute the step where execution is stopped and stop at the next.
  #
  # @return Whether a step was executed.
  ##
  def run_step(self):
    step = self.get_next_step()
    if step is None:
      return False

    trace = {**step, "trace": dict(step["step"])}
    del trace["step"]

    # User functions are not modeled, so they run to completion.
    if step["step"]["kind"] == "function":
      stop = self.execute("-exec-finish")
      if step["step"]["role"] == "condition":
        trace["trace"]["result"] = parse_value(stop["return-value"])

    self.execution_log.append(trace)
    self.step_to_next()
    return True

  ##
  # @brief Get the HSM and activity frames of the current stop.
  #
  # The innermost frame step is the user function where execution is stopped,
  # if any. Function and nested activity node steps have the step of the
  # enclosing frame as @c caller.
  #
  # @return Frames from outermost to innermost, as dictionaries with the
  # runtime kind, the model identifier and the step.
  ##
  def get_frames(self):
    frames = []
    function_step = None
    stack = self.command(f"-stack-list-frames --thread {self.thread_id}")

    # Only frames running model elements are kept, so EDF frames are skipped.
    for frame in reversed(stack["stack"]):
      name = frame["func"]
      source = Path(frame.get("fullname", "")).name
      level = frame["level"]

      if (source, name) in self.state_handlers:
        hsm, state = self.state_handlers[(source, name)]
        frames.append(
          {
            "runtime": "hsm",
            "model_id": hsm.id,
            "step": {
              "kind": "dispatch",
              "hsm_id": hsm.id,
              "state_id": state.id,
              **self.read_dispatched_event(level),
            },
          }
        )
      elif (source, name) in self.initial_handlers:
        hsm = self.initial_handlers[(source, name)]
        frames.append(
          {
            "runtime": "hsm",
            "model_id": hsm.id,
            "step": {"kind": "initial", "hsm_id": hsm.id},
          }
        )
      elif name in self.activity_functions:
        hsm, activity = self.activity_functions[name]
        step = {
          "kind": "node",
          "hsm_id": hsm.id,
          "activity_id": activity.id,
          "node_id": self.activity_nodes.get((name, int(frame.get("line", 0)))),
        }
        if frames:
          step["caller"] = frames[-1]["step"]
        frames.append(
          {"runtime": "activity", "model_id": activity.id, "step": step}
        )
      # A user function is a step only where execution is stopped.
      elif name in self.user_functions and level == "0":
        hsm, function_id, is_condition = self.user_functions[name]
        function_step = {
          "kind": "function",
          "hsm_id": hsm.id,
          "function_id": function_id,
          "role": "condition" if is_condition else "action",
        }

    # A user function has no frame, so its step replaces the caller step.
    if function_step is not None and frames:
      caller = frames[-1]["step"]
      frames[-1] = {**frames[-1], "step": {**function_step, "caller": caller}}
    return frames

  ##
  # @brief Read the event dispatched to the state handler of a frame.
  #
  # @param[in] level gdb frame level of the state handler.
  # @return Dictionary with the event identifier and its parameters.
  ##
  def read_dispatched_event(self, level):
    signal = self.evaluate_int(f"{naming.EVENT_ARGUMENT}->sig", level)
    if signal in RESERVED_SIGNALS:
      return {"event_id": RESERVED_SIGNALS[signal], "parameters": {}}
    return self.read_event(naming.EVENT_ARGUMENT, level)

  ##
  # @brief Read an event of the project event catalog.
  #
  # @param[in] pointer C expression of the event pointer.
  # @param[in] level gdb frame level where the expression is evaluated.
  # @return Dictionary with the event identifier and its parameters.
  ##
  def read_event(self, pointer, level="0"):
    event = self.get_event(
      self.signals[self.evaluate_int(f"{pointer}->sig", level)]
    )
    event_type = naming.get_event_type(event.id)
    return {
      "event_id": event.id,
      "parameters": {
        parameter.name: parse_value(
          self.evaluate(f"(({event_type}*){pointer})->{parameter.name}", level)
        )
        for parameter in event.parameters
      },
    }

  ##
  # @brief Return whether the execution is idle.
  #
  # @return Whether execution is stopped where EDF waits for events.
  ##
  def is_idle(self):
    return self.frame["func"] == IDLE_FUNCTION

  ##
  # @brief Get an HSM by identifier.
  #
  # @param[in] hsm_id HSM identifier.
  # @return HSM.
  ##
  def get_hsm(self, hsm_id):
    hsm = self.project.get_hsm(hsm_id)
    if hsm is None:
      raise ExecutionError(f"unknown HSM '{hsm_id}'")
    return hsm

  ##
  # @brief Get an event of the project event catalog by identifier.
  #
  # @param[in] event_id Event identifier.
  # @return Event.
  ##
  def get_event(self, event_id):
    event = self.project.get_event(event_id)
    if event is None:
      raise ExecutionError(f"unknown event '{event_id}'")
    return event

  ##
  # @brief Evaluate a C expression in the execution.
  #
  # @param[in] expression C expression.
  # @param[in] level gdb frame level where the expression is evaluated.
  # @return Value text printed by gdb.
  ##
  def evaluate(self, expression, level="0"):
    frame = ""
    if self.thread_id is not None:
      frame = f"--thread {self.thread_id} --frame {level} "
    escaped = expression.replace("\\", "\\\\").replace('"', '\\"')
    return self.command(f'-data-evaluate-expression {frame}"{escaped}"')[
      "value"
    ]

  ##
  # @brief Evaluate an integer C expression in the execution.
  #
  # @param[in] expression C expression.
  # @param[in] level gdb frame level where the expression is evaluated.
  # @return Integer value.
  ##
  def evaluate_int(self, expression, level="0"):
    return int(parse_value(self.evaluate(expression, level)))

  ##
  # @brief Run an execution command and wait until the execution stops.
  #
  # @param[in] command gdb/MI execution command.
  # @return Payload of the stop record.
  ##
  def execute(self, command):
    stop = self.command(command, wait_stop=True)
    reason = stop.get("reason", "")
    if reason.startswith("exited") or reason == "signal-received":
      raise ExecutionError(f"execution stopped: {reason}")
    self.thread_id = stop["thread-id"]
    self.frame = stop["frame"]
    return stop

  ##
  # @brief Run a gdb/MI command and wait for its result.
  #
  # @param[in] command gdb/MI command.
  # @param[in] wait_stop Whether to wait for the stop record of an execution
  # command.
  # @return Payload of the result record, or of the stop record if
  # @p wait_stop is set.
  ##
  def command(self, command, wait_stop=False):
    self.token += 1
    self.gdb.write(f"{self.token}{command}", read_response=False)

    # The token identifies the result of this command among the gdb records.
    result = None
    deadline = time.monotonic() + COMMAND_TIMEOUT_SEC
    output = [self.gdb.gdb_process.stdout]
    while select.select(output, [], [], max(deadline - time.monotonic(), 0))[0]:
      for response in self.gdb.get_gdb_response(
        0, raise_error_on_timeout=False
      ):
        if response["type"] == "result" and response["token"] == self.token:
          if response["message"] == "error":
            raise ExecutionError(f"{command}: {response['payload']['msg']}")
          result = response["payload"] or {}
        # An execution command stops after its result.
        elif response["type"] == "notify" and response["message"] == "stopped":
          if wait_stop and result is not None:
            return response["payload"]
      if result is not None and not wait_stop:
        return result
    raise ExecutionError(f"{command}: no response from gdb")


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Get the C expression of an active object instance.
#
# @param[in] hsm_id HSM identifier.
# @return C expression.
##
def get_instance(hsm_id):
  instance = naming.get_active_object_instance(hsm_id)
  return f"'{naming.MAIN_FILE}'::{instance}"


##
# @brief Expand a value into scalar assignments, one per array element.
#
# @param[in] target C expression of the assigned element.
# @param[in] value Scalar value, or list for arrays.
# @return Generator of (C expression, scalar value) pairs.
##
def iter_assignments(target, value):
  if isinstance(value, (list, tuple)):
    for index, item in enumerate(value):
      yield from iter_assignments(f"{target}[{index}]", item)
  else:
    yield target, value


##
# @brief Convert a gdb value to Python.
#
# @param[in] text Value text printed by gdb.
# @return Value as bool, int or float, or the text for other types.
##
def parse_value(text):
  if text in ("true", "false"):
    return text == "true"
  if INTEGER_PATTERN.match(text):
    return int(text.split()[0])
  try:
    return float(text)
  except ValueError:
    return text


##
# @brief Convert a Python value to a C expression.
#
# @param[in] value Value as bool, int or float, or as C expression text.
# @return C expression.
##
def format_value(value):
  if isinstance(value, bool):
    return "1" if value else "0"
  return str(value)
