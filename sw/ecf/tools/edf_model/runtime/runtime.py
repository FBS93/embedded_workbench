# ==============================================================================
# @brief Runtime that executes the generated executable under gdb.
#
# The generated C code runs unmodified, on the host or on the target through
# its gdb server. Python drives it through gdb/MI and exposes a model-level
# debugging API.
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
import os
import re
import select
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
from pygdbmi.gdbcontroller import GdbController

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.codegen import naming
from sw.ecf.tools.edf_model.model.model_types import ActionNode
from sw.ecf.tools.edf_model.model.model_types import ActivityRef
from sw.ecf.tools.edf_model.model.model_types import DecisionNode

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Maximum time to wait for one gdb command to complete.
##
COMMAND_TIMEOUT_SEC = 10.0

##
# @brief EDF reserved signals dispatched to state handlers, by name.
#
# Values of @c EDF_HSM_ENTRY_SIGNAL, @c EDF_HSM_EXIT_SIGNAL and
# @c EDF_HSM_INIT_SIGNAL.
##
RESERVED_SIGNALS = {"entry": 1, "exit": 2, "init": 3}

##
# @brief Supported EDF cores.
#
# The core is the directory of the @c edf_core.c source compiled in the
# executable, relative to the EDF @c src/core directory.
##
SUPPORTED_CORES = {
  "baremetal/non_preemptive",
  "baremetal/preemptive/arm_cortex_m",
  "os/posix_non_preemptive",
}

##
# @brief Supported EDF cores where a dispatch can preempt another one.
##
PREEMPTIVE_CORES = {"baremetal/preemptive/arm_cortex_m"}

##
# @brief Function defined by every EDF core, used to locate its source.
##
CORE_FUNCTION = "EDF_init"

##
# @brief Matches the EDF core directory in the path of its source.
##
CORE_SOURCE_PATTERN = re.compile(r"/src/core/(?P<core>.+)/src/edf_core\.c$")

##
# @brief EDF function that starts an HSM, running its initial transition.
##
START_FUNCTION = "EDF_hsm_start"

##
# @brief EDF function that dispatches an event to an HSM.
##
DISPATCH_FUNCTION = "EDF_hsm_dispatch"

##
# @brief EDF function called when no active object has events.
##
IDLE_FUNCTION = "EDF_onIdle"

##
# @brief Matches a statement row of the gdb line table, with its line and
# address.
##
LINE_TABLE_STATEMENT_PATTERN = re.compile(
  r"^\d+\s+(?P<line>\d+)\s+(?P<address>0x[0-9a-f]+)\s+0x[0-9a-f]+\s+Y\b",
  re.MULTILINE,
)

##
# @brief Offset of the machine field in the ELF header.
##
ELF_MACHINE_OFFSET = 18

##
# @brief Size in bytes of the machine field in the ELF header.
##
ELF_MACHINE_SIZE = 2

##
# @brief ELF machine of the host executables, run under gdb (x86-64).
##
HOST_MACHINE = 0x3E

##
# @brief ELF machine of the target executables, run through the gdb server
# (Arm).
##
TARGET_MACHINE = 0x28

##
# @brief gdb executable by ELF machine of the executable.
##
GDB_EXECUTABLES = {HOST_MACHINE: "gdb", TARGET_MACHINE: "arm-none-eabi-gdb"}

##
# @brief Register with the boolean result of a function just returned, by ELF
# machine of the executable.
##
RETURN_REGISTERS = {HOST_MACHINE: "$al", TARGET_MACHINE: "$r0"}

##
# @brief Script that starts the target gdb server, shared with the target
# tests.
##
GDB_SERVER_SCRIPT = (
  Path(__file__).parents[5] / ".vscode" / "tasks" / "run_target_gdb_server.sh"
)

##
# @brief Address of the control register of the Arm Cortex-M breakpoint unit,
# which gives the number of code comparators.
##
FPB_CONTROL_ADDRESS = 0xE0002000

##
# @brief Position and width of the low bits of the number of code comparators
# in the breakpoint unit control register.
##
FPB_NUM_CODE_LOW = (4, 4)

##
# @brief Position and width of the high bits of the number of code comparators
# in the breakpoint unit control register.
##
FPB_NUM_CODE_HIGH = (12, 3)

##
# @brief Address of the first code comparator of the Arm Cortex-M breakpoint
# unit.
##
FPB_COMPARATOR_ADDRESS = 0xE0002008

##
# @brief Size in bytes of a code comparator of the breakpoint unit.
##
FPB_COMPARATOR_SIZE = 4

##
# @brief Hardware breakpoints left for the return of the gdb calls that send
# events.
##
GDB_CALL_HARDWARE_BREAKPOINTS = 1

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
# @brief Step of the model with its code location.
##
@dataclass(frozen=True)
class Point:
  ##
  # @brief gdb location, or @c None if the point has no single code location,
  # so it is not a step.
  ##
  location: str | None

  ##
  # @brief gdb condition of its breakpoint, or @c None.
  ##
  condition: str | None

  ##
  # @brief Whether the step is a condition function, whose result decides the
  # next point.
  ##
  returns: bool

  ##
  # @brief Step, without its frame.
  ##
  step: dict

  ##
  # @brief Description used in error messages.
  ##
  description: str


##
# @brief HSM start or event dispatch being followed through its points.
##
@dataclass
class Activation:
  ##
  # @brief Generator of the points, receiving the result of condition
  # functions.
  ##
  points: object

  ##
  # @brief Next point where execution stops.
  ##
  point: Point | None = None

  ##
  # @brief Number of the temporary breakpoint at the next point, or at the
  # return of its condition function.
  ##
  breakpoint: str | None = None

  ##
  # @brief Whether the condition function of the point is returning.
  ##
  returning: bool = False

  ##
  # @brief Logged trace of the returning condition function, completed with
  # its result.
  ##
  trace: dict | None = None


##
# @brief Model-level runtime of an EDF Model project running under gdb.
#
# Execution pauses at steps: a state handling an event (entry, exit, initial
# transition or modeled transition), an activity node or a user function call.
# Model elements without code in the executable, such as nodes removed by
# optimization, are not steps. The runtime starts paused at the first step.
#
# Fixed breakpoints where EDF starts an HSM, dispatches an event and is idle
# give the active object and its event. The model then gives the next steps.
# Execution stops only at the condition functions, whose result selects the
# next step, and at the steps where it pauses, with one temporary breakpoint at
# the next of them. The steps passed without stopping are logged as the model
# gives them. Reaching a fixed breakpoint before the expected point means that
# the code does not follow the model.
##
class Runtime:
  ##
  # @brief Create a runtime without project.
  ##
  def __init__(self):
    self.project = None
    self.gdb = None
    self.token = 0
    self.console_output = ""
    self.call_stop = None
    self.thread_id = None
    self.frame = None
    self.paused = True
    self.is_breakpoint = None
    self.pauses_at = pauses_at_every_step
    self.execution_log = []
    self.signals = {}
    self.state_handlers = {}
    self.states = {}
    self.state_parents = {}
    self.model_states = {}
    self.node_locations = {}
    self.hsm_addresses = {}
    self.preemptive = False
    self.return_register = None
    self.breakpoint_option = ""
    self.fixed_breakpoints = {}
    self.started_hsms = 0
    self.activations = []
    self.activation = None
    self.calls = []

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
    self.is_breakpoint = None
    self.pauses_at = pauses_at_every_step
    self.execution_log = []
    self.fixed_breakpoints = {}
    self.started_hsms = 0
    self.model_states = {}
    self.activations = []
    self.activation = None
    self.calls = []
    self.build_lookups()

    machine = read_elf_machine(executable)
    if machine not in GDB_EXECUTABLES:
      raise ExecutionError(f"unsupported executable machine {machine:#x}")
    self.gdb = GdbController(
      [
        GDB_EXECUTABLES[machine],
        "--nx",
        "--quiet",
        "--interpreter=mi3",
        str(executable),
      ]
    )
    self.command("-gdb-set confirm off")
    # Breakpoints stay inserted and code is read from the executable, so that
    # each stop takes fewer round trips to the target.
    self.command("-gdb-set breakpoint always-inserted on")
    self.command("-gdb-set trust-readonly-sections on")
    for event in project.events:
      signal = self.evaluate_int(f"(int){naming.get_signal(event.id)}")
      self.signals[signal] = event.id
    self.detect_core()
    self.return_register = RETURN_REGISTERS[machine]

    # Addresses are resolved once started, as the executable is relocated.
    # The target code runs from flash, so its breakpoints are hardware ones.
    if machine == TARGET_MACHINE:
      self.breakpoint_option = "-h "
      self.start_target()
    else:
      self.breakpoint_option = ""
      self.execute("-exec-run --start")
    self.build_point_lookups()
    self.insert_fixed_breakpoint(START_FUNCTION)
    self.run_to_next_point()

  ##
  # @brief Stop the execution and gdb.
  ##
  def close(self):
    if self.gdb is not None:
      self.gdb.exit()
      self.gdb = None

  ##
  # @brief Resume execution until it is idle or reaches a breakpoint.
  #
  # Execution stays resumed, so later events also run until idle or a
  # breakpoint. Reaching a breakpoint pauses execution.
  #
  # @param[in] is_breakpoint Function that receives a step and returns whether
  # execution pauses at it, or @c None to run until idle.
  # @return Whether any step was executed.
  ##
  def play(self, is_breakpoint=None):
    self.paused = False
    self.is_breakpoint = is_breakpoint
    return self.run(self.pauses_at_breakpoint)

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
    return self.run(pauses_at_every_step)

  ##
  # @brief Pause and execute the next step, running nested activities and
  # preempting dispatches to completion.
  #
  # @return Whether a step was executed.
  ##
  def step_over(self):
    self.paused = True
    if self.is_idle():
      return False
    level = self.get_level(self.activation, self.activation.point.step)
    return self.run(
      lambda activation, step: self.get_level(activation, step) <= level
    )

  ##
  # @brief Pause and run until the active activity returns to its caller.
  #
  # @return Whether a step was executed.
  ##
  def step_out(self):
    self.paused = True
    if self.is_idle():
      return False
    index, depth = self.get_level(self.activation, self.activation.point.step)
    if depth <= 1:
      return self.step_over()
    return self.run(
      lambda activation, step: self.get_level(activation, step) < (index, depth)
    )

  ##
  # @brief Publish an event to the active objects subscribed to it.
  #
  # When paused, execution pauses at the next step. Otherwise it runs until
  # idle or a breakpoint.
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
    symbols = ["EDF_activeObject_publish"]
    if event.parameters:
      symbols.append("EDF_event_initMutable")
    else:
      symbols.append(naming.get_event_instance(event.id))
    for symbol in symbols:
      try:
        self.evaluate(f"&{symbol}")
      except ExecutionError:
        raise ExecutionError(
          f"event '{event_id}' cannot be sent: '{symbol}' is not in the "
          "executable, which shall be linked without removing unused code"
        ) from None

    self.pauses_at = (
      pauses_at_every_step if self.paused else self.pauses_at_breakpoint
    )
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
      self.publish(f"&{pointer}->super")
    else:
      self.publish(f"&{naming.get_event_instance(event.id)}")

    # From idle, EDF dispatches the event once the idle callback returns.
    if self.is_idle():
      self.run_to_next_point()

  ##
  # @brief Publish an event from gdb.
  #
  # A preemptive core activates a higher-priority receiver inside the gdb
  # call, as inside a publish of the application. The call then stops at the
  # dispatch breakpoint and its dispatches are followed until it returns.
  #
  # @param[in] event C expression of the event pointer.
  ##
  def publish(self, event):
    try:
      self.evaluate(f"EDF_activeObject_publish({event})")
    except ExecutionError:
      if self.call_stop is None:
        raise
      self.calls.append(self.activation)
      self.run_to_next_point(self.update_stop(self.call_stop))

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
  # @brief Get the step where execution is paused.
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
    self.states = {}
    self.state_parents = {}

    for hsm in self.project.hsms:
      source = naming.get_active_object_source(hsm.id)
      self.state_parents[hsm.id] = hsm.get_state_parents()
      for state, _ in hsm.iter_states():
        handler = naming.get_state_handler(state.id)
        self.state_handlers[(source, handler)] = (hsm, state)
        self.states[(hsm.id, state.id)] = state

  ##
  # @brief Detect the EDF core compiled in the executable.
  #
  # The core is given by the path of the source that defines its functions.
  ##
  def detect_core(self):
    fullname = self.resolve(CORE_FUNCTION)[0].get("fullname", "")
    match = CORE_SOURCE_PATTERN.search(fullname)
    core = match["core"] if match else fullname
    if core not in SUPPORTED_CORES:
      raise ExecutionError(f"unsupported EDF core '{core}'")
    self.preemptive = core in PREEMPTIVE_CORES

  ##
  # @brief Load the executable on the target and run it to @c main.
  #
  # The target is reached through the gdb server of the target tests. The
  # target shall be an Arm Cortex-M, whose breakpoint comparators are cleared
  # here.
  ##
  def start_target(self):
    if subprocess.run([GDB_SERVER_SCRIPT], check=False).returncode != 0:
      raise ExecutionError("target gdb server cannot be started")
    self.command(
      f"-target-select remote {os.environ['RPI_HOST']}:{os.environ['GDB_PORT']}"
    )
    self.command('-interpreter-exec console "monitor reset"')
    self.command('-interpreter-exec console "monitor halt"')

    # The comparators left by a session that ended without removing them
    # survive system resets, so they are cleared. gdb refuses the hardware
    # breakpoints that exceed them, but one is left for the return of the gdb
    # calls that send events.
    control = self.evaluate_int(f"*(unsigned int *) {FPB_CONTROL_ADDRESS:#x}")
    count = get_bits(control, *FPB_NUM_CODE_LOW) | (
      get_bits(control, *FPB_NUM_CODE_HIGH) << FPB_NUM_CODE_LOW[1]
    )
    for index in range(count):
      address = FPB_COMPARATOR_ADDRESS + FPB_COMPARATOR_SIZE * index
      self.evaluate(f"*(unsigned int *) {address:#x} = 0")
    limit = count - GDB_CALL_HARDWARE_BREAKPOINTS
    self.command(f"-gdb-set remote hardware-breakpoint-limit {limit}")

    self.command("-target-download")
    self.command('-interpreter-exec console "monitor reset"')
    self.command('-interpreter-exec console "monitor halt"')
    self.command(f"-break-insert -t {self.breakpoint_option}main")
    self.execute("-exec-continue")

  ##
  # @brief Build the lookups from model elements to code locations.
  #
  # Activity nodes are located at the first statement of their switch case,
  # and are steps only if that line starts at one statement address of the
  # line table. Without code, or with the code of the line duplicated by
  # optimization, there is no single point to stop at.
  ##
  def build_point_lookups(self):
    self.node_locations = {}
    activities = [
      (naming.get_activity_function(hsm.id, activity.id), activity)
      for hsm in self.project.hsms
      for activity in hsm.activities
    ]
    for function, activity in activities:
      path = Path(self.resolve(function)[0]["fullname"])
      lines = path.read_text(encoding="utf-8").splitlines()
      statements = {}
      self.command(f'-interpreter-exec console "maint info line-table {path}"')
      for row in LINE_TABLE_STATEMENT_PATTERN.finditer(self.console_output):
        addresses = statements.setdefault(int(row["line"]), [])
        if f"*{row['address']}" not in addresses:
          addresses.append(f"*{row['address']}")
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
        node_id = nodes[match["node"]]
        addresses = statements.get(line, [])
        self.node_locations[(function, node_id)] = (
          addresses[0] if len(addresses) == 1 else None
        )

    # EDF identifies the HSM of an active object by its address.
    self.hsm_addresses = {
      self.evaluate_int(
        f"(unsigned long)&{get_instance(hsm.id)}.super.super"
      ): hsm
      for hsm in self.project.hsms
    }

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
  # @brief Insert a breakpoint kept while the execution runs.
  #
  # @param[in] function EDF function where execution stops.
  ##
  def insert_fixed_breakpoint(self, function):
    number = self.command(f"-break-insert {self.breakpoint_option}{function}")[
      "bkpt"
    ]["number"]
    self.fixed_breakpoints[number] = function

  ##
  # @brief Insert a breakpoint deleted when reached.
  #
  # @param[in] location gdb location.
  # @param[in] condition gdb condition, or @c None.
  # @return Breakpoint number.
  ##
  def insert_temporary_breakpoint(self, location, condition=None):
    option = f'-c "{condition}" ' if condition is not None else ""
    return self.command(
      f"-break-insert -t {self.breakpoint_option}{option}{location}"
    )["bkpt"]["number"]

  ##
  # @brief Execute the step where execution is paused and run until it pauses
  # again or is idle.
  #
  # @param[in] pauses_at Function that receives the activation and the step of
  # each next step and returns whether execution pauses at it.
  # @return Whether a step was executed.
  ##
  def run(self, pauses_at):
    if self.is_idle():
      return False
    self.pauses_at = pauses_at
    self.pass_point(self.activation)
    self.run_to_next_point()
    return True

  ##
  # @brief Run until execution pauses at a step or is idle.
  #
  # Stops at the fixed breakpoints, at the condition functions and at their
  # return only update the followed activations.
  #
  # @param[in] stop Stop record where execution already stopped, or @c None
  # to resume execution.
  ##
  def run_to_next_point(self, stop=None):
    while True:
      stop = stop or self.execute("-exec-continue")
      number = stop.get("bkptno")

      # A gdb call that stopped inside returns with a stop without reason,
      # where gdb restores the stop where the call was made.
      if "reason" not in stop:
        if not self.calls:
          raise ExecutionError("unexpected stop without reason")
        self.activation = self.calls.pop()
        return
      function = self.fixed_breakpoints.get(number)
      if function == IDLE_FUNCTION:
        if self.activations:
          raise ExecutionError(
            f"idle before {self.activations[-1].point.description}"
          )
        return
      if function is not None:
        self.start_activation(number)
        stop = None
        continue

      activation = next(
        (item for item in self.activations if item.breakpoint == number),
        None,
      )
      if activation is None:
        raise ExecutionError(f"unexpected stop: {stop.get('reason')}")
      if activation.returning:
        result = bool(self.evaluate_int(self.return_register))
        activation.trace["result"] = result
        self.advance(activation, result)
      elif self.pauses_at(activation, activation.point.step):
        self.activation = activation
        self.paused = True
        return
      else:
        # A condition function, or a step set before execution resumed, is
        # passed without pausing.
        self.pass_point(activation)
      stop = None

  ##
  # @brief Follow the HSM start or event dispatch where execution stopped.
  #
  # @param[in] number Number of the fixed breakpoint where execution stopped.
  ##
  def start_activation(self, number):
    function = self.fixed_breakpoints[number]
    # Without preemption, a dispatch starts only once the previous one ended.
    if self.activations and not self.preemptive:
      raise ExecutionError(
        f"{function} before {self.activations[-1].point.description}"
      )

    hsm = self.hsm_addresses[self.evaluate_int("(unsigned long)me")]
    if function == START_FUNCTION:
      points = self.iter_start_points(hsm)
      self.started_hsms += 1
      # Once every HSM started, only dispatches and idle are followed.
      if self.started_hsms == len(self.project.hsms):
        self.command(f"-break-delete {number}")
        del self.fixed_breakpoints[number]
        self.insert_fixed_breakpoint(DISPATCH_FUNCTION)
        self.insert_fixed_breakpoint(IDLE_FUNCTION)
    else:
      # The model left the HSM in the state where the executable dispatches.
      state_id = self.get_state(hsm.id)["id"]
      if state_id != self.model_states[hsm.id]:
        raise ExecutionError(
          f"HSM '{hsm.id}' is in state '{state_id}', but the model left it in "
          f"'{self.model_states[hsm.id]}'"
        )
      points = self.iter_dispatch_points(hsm, state_id, self.read_event("e"))

    activation = Activation(points)
    self.activations.append(activation)
    self.advance(activation)

  ##
  # @brief Set the breakpoint at the next point of an activation where
  # execution stops.
  #
  # Execution stops at the condition functions, whose result selects the next
  # point, and at the steps where it pauses. The steps before them are logged
  # as executed. The activation ends when it has no more points.
  #
  # @param[in] activation Activation.
  # @param[in] result Result of the condition function of the previous point,
  # or @c None.
  ##
  def advance(self, activation, result=None):
    try:
      point = activation.points.send(result)
      while point.location is None or not (
        point.returns or self.pauses_at(activation, point.step)
      ):
        # A point without code is not a step.
        if point.location is not None:
          self.log_step(point.step)
        point = activation.points.send(None)
    except StopIteration:
      self.activations.remove(activation)
      return
    activation.point = point
    activation.returning = False
    activation.breakpoint = self.insert_temporary_breakpoint(
      point.location, point.condition
    )

  ##
  # @brief Execute the point where an activation stopped.
  #
  # The step is logged. A condition function then runs to its caller, where
  # its result is read.
  #
  # @param[in] activation Activation.
  ##
  def pass_point(self, activation):
    trace = self.log_step(activation.point.step)
    if not activation.point.returns:
      self.advance(activation)
      return
    caller = self.command(f"-stack-list-frames --thread {self.thread_id} 1 1")[
      "stack"
    ][0]
    activation.breakpoint = self.insert_temporary_breakpoint(
      f"*{caller['addr']}"
    )
    activation.returning = True
    activation.trace = trace

  ##
  # @brief Log a step as executed.
  #
  # @param[in] step Step.
  # @return Logged trace of the step.
  ##
  def log_step(self, step):
    trace = dict(step)
    self.execution_log.append({**get_step_frame(step), "trace": trace})
    return trace

  ##
  # @brief Return whether execution pauses at a step while playing.
  #
  # @param[in] activation Activation of the step.
  # @param[in] step Step.
  # @return Whether the step is a breakpoint.
  ##
  def pauses_at_breakpoint(self, activation, step):
    return self.is_breakpoint is not None and self.is_breakpoint(step)

  ##
  # @brief Get the nesting level of a step.
  #
  # Preempting dispatches are nested in the preempted ones, so they come later
  # in the followed activations.
  #
  # @param[in] activation Activation of the step.
  # @param[in] step Step.
  # @return Position of the activation and depth of the step frame.
  ##
  def get_level(self, activation, step):
    return self.activations.index(activation), get_depth(step)

  ##
  # @brief Iterate the points of an HSM start.
  #
  # @param[in] hsm HSM.
  # @return Generator of points.
  ##
  def iter_start_points(self, hsm):
    initial = {"kind": "initial", "hsm_id": hsm.id}
    yield from self.iter_call_points(hsm, hsm.initial.actions, initial)
    target = hsm.initial.target
    yield from self.iter_entry_points(hsm, reversed(self.get_path(hsm, target)))
    self.model_states[hsm.id] = yield from self.iter_init_points(hsm, target)

  ##
  # @brief Iterate the points of an event dispatch.
  #
  # The event goes up from the active state to the first state that takes a
  # transition for it, as EDF does.
  #
  # @param[in] hsm HSM.
  # @param[in] active_id Active state identifier.
  # @param[in] event Event identifier and parameters.
  # @return Generator of points.
  ##
  def iter_dispatch_points(self, hsm, active_id, event):
    for state_id in self.get_path(hsm, active_id):
      state = self.states[(hsm.id, state_id)]
      transition = next(
        (item for item in state.transitions if item.event == event["event_id"]),
        None,
      )
      if transition is None:
        continue

      handler = self.get_handler_point(
        hsm, state, event["event_id"], event["parameters"]
      )
      yield handler
      branch = transition.then_branch
      if transition.guard is not None:
        guard = (transition.guard,)
        if not (yield from self.iter_call_points(hsm, guard, handler.step)):
          # A false guard without else returns the event to the parent state.
          if transition.else_branch is None:
            continue
          branch = transition.else_branch

      yield from self.iter_call_points(hsm, branch.actions, handler.step)
      if branch.target is not None:
        self.model_states[hsm.id] = yield from self.iter_transition_points(
          hsm, active_id, state_id, branch.target
        )
      return

  ##
  # @brief Iterate the points of a transition.
  #
  # The active state exits up to the source, then the source exits and the
  # target enters below their lowest common ancestor, or the source exits and
  # enters again in a self transition, as EDF does.
  #
  # @param[in] hsm HSM.
  # @param[in] active_id Active state identifier.
  # @param[in] source_id Source state identifier.
  # @param[in] target_id Target state identifier.
  # @return Generator of points, returning the identifier of the state where
  # the transition ends.
  ##
  def iter_transition_points(self, hsm, active_id, source_id, target_id):
    active_path = self.get_path(hsm, active_id)
    yield from self.iter_exit_points(
      hsm, active_path[: active_path.index(source_id)]
    )

    source_path = self.get_path(hsm, source_id)
    target_path = self.get_path(hsm, target_id)
    if source_id == target_id:
      exits, entries = [source_id], [target_id]
    else:
      # States below the lowest common ancestor are the ones not shared.
      exits = [item for item in source_path if item not in target_path]
      entries = [item for item in target_path if item not in source_path]
    yield from self.iter_exit_points(hsm, exits)
    yield from self.iter_entry_points(hsm, reversed(entries))
    return (yield from self.iter_init_points(hsm, target_id))

  ##
  # @brief Iterate the points of the initial transitions from a state.
  #
  # @param[in] hsm HSM.
  # @param[in] state_id Identifier of the state entered.
  # @return Generator of points, returning the identifier of the innermost
  # state entered.
  ##
  def iter_init_points(self, hsm, state_id):
    state = self.states[(hsm.id, state_id)]
    while state.initial is not None:
      handler = self.get_handler_point(hsm, state, "init")
      yield handler
      yield from self.iter_call_points(hsm, state.initial.actions, handler.step)
      path = self.get_path(hsm, state.initial.target)
      yield from self.iter_entry_points(
        hsm, reversed(path[: path.index(state.id)])
      )
      state = self.states[(hsm.id, state.initial.target)]
    return state.id

  ##
  # @brief Iterate the points of the states entered.
  #
  # @param[in] hsm HSM.
  # @param[in] state_ids Identifiers of the states, in entry order.
  # @return Generator of points.
  ##
  def iter_entry_points(self, hsm, state_ids):
    for state_id in state_ids:
      state = self.states[(hsm.id, state_id)]
      if state.on_entry:
        handler = self.get_handler_point(hsm, state, "entry")
        yield handler
        yield from self.iter_call_points(hsm, state.on_entry, handler.step)

  ##
  # @brief Iterate the points of the states exited.
  #
  # @param[in] hsm HSM.
  # @param[in] state_ids Identifiers of the states, in exit order.
  # @return Generator of points.
  ##
  def iter_exit_points(self, hsm, state_ids):
    for state_id in state_ids:
      state = self.states[(hsm.id, state_id)]
      if state.on_exit:
        handler = self.get_handler_point(hsm, state, "exit")
        yield handler
        yield from self.iter_call_points(hsm, state.on_exit, handler.step)

  ##
  # @brief Iterate the points of function and activity calls.
  #
  # @param[in] hsm HSM.
  # @param[in] calls Calls, in call order.
  # @param[in] caller Step that makes the calls.
  # @return Generator of points, returning the result of the last call.
  ##
  def iter_call_points(self, hsm, calls, caller):
    result = None
    for call in calls:
      if isinstance(call, ActivityRef):
        activity = hsm.get_activity(call.id)
        result = yield from self.iter_activity_points(hsm, activity, caller)
      else:
        function = hsm.get_function(call.id)
        result = yield Point(
          naming.get_user_function(hsm.id, function.id),
          None,
          function.is_condition,
          {
            "kind": "function",
            "hsm_id": hsm.id,
            "function_id": function.id,
            "role": "condition" if function.is_condition else "action",
            "caller": caller,
          },
          f"function '{function.id}'",
        )
    return result

  ##
  # @brief Iterate the points of an activity, following its flow.
  #
  # @param[in] hsm HSM.
  # @param[in] activity Activity.
  # @param[in] caller Step that calls the activity.
  # @return Generator of points, returning the value of the final node.
  ##
  def iter_activity_points(self, hsm, activity, caller):
    function = naming.get_activity_function(hsm.id, activity.id)
    nodes = {node.id: node for node in activity.get_nodes()}
    node = nodes[activity.initial]
    while True:
      step = {
        "kind": "node",
        "hsm_id": hsm.id,
        "activity_id": activity.id,
        "node_id": node.id,
        "caller": caller,
      }
      yield Point(
        self.node_locations[(function, node.id)],
        None,
        False,
        step,
        f"activity '{activity.id}' node '{node.id}'",
      )
      if isinstance(node, ActionNode):
        yield from self.iter_call_points(hsm, (node.action,), step)
        node = nodes[node.next]
      elif isinstance(node, DecisionNode):
        result = yield from self.iter_call_points(hsm, (node.condition,), step)
        node = nodes[node.if_true if result else node.if_false]
      else:
        return node.returns

  ##
  # @brief Get the point of a state handler handling a signal.
  #
  # @param[in] hsm HSM.
  # @param[in] state State.
  # @param[in] event_id Event identifier, or reserved signal name.
  # @param[in] parameters Event parameter values by name, or @c None.
  # @return Point.
  ##
  def get_handler_point(self, hsm, state, event_id, parameters=None):
    events = {event: signal for signal, event in self.signals.items()}
    signal = RESERVED_SIGNALS.get(event_id, events.get(event_id))
    source = naming.get_active_object_source(hsm.id)
    return Point(
      f"{source}:{naming.get_state_handler(state.id)}",
      f"{naming.EVENT_ARGUMENT}->sig == {signal}",
      False,
      {
        "kind": "dispatch",
        "hsm_id": hsm.id,
        "state_id": state.id,
        "event_id": event_id,
        "parameters": parameters or {},
      },
      f"state '{state.id}' {event_id}",
    )

  ##
  # @brief Get the path from a state up to its top-level ancestor.
  #
  # @param[in] hsm HSM.
  # @param[in] state_id State identifier.
  # @return State identifiers, from the state up.
  ##
  def get_path(self, hsm, state_id):
    path = []
    parents = self.state_parents[hsm.id]
    while state_id is not None:
      path.append(state_id)
      state_id = parents[state_id]
    return path

  ##
  # @brief Get the HSM and activity frames of the step where execution is
  # paused, as the model gives them.
  #
  # @return Frames from outermost to innermost, as dictionaries with the
  # runtime kind, the model identifier and the step.
  ##
  def get_frames(self):
    if self.is_idle():
      return []
    steps = get_frame_steps(self.activation.point.step)
    return [{**get_step_frame(step), "step": step} for step in reversed(steps)]

  ##
  # @brief Read an event of the project event catalog.
  #
  # @param[in] pointer C expression of the event pointer.
  # @return Dictionary with the event identifier and its parameters.
  ##
  def read_event(self, pointer):
    event = self.get_event(self.signals[self.evaluate_int(f"{pointer}->sig")])
    event_type = naming.get_event_type(event.id)
    return {
      "event_id": event.id,
      "parameters": {
        parameter.name: parse_value(
          self.evaluate(f"(({event_type}*){pointer})->{parameter.name}")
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
  # Evaluated in the innermost frame of the stopped thread.
  #
  # @param[in] expression C expression.
  # @return Value text printed by gdb.
  ##
  def evaluate(self, expression):
    frame = ""
    if self.thread_id is not None:
      frame = f"--thread {self.thread_id} --frame 0 "
    escaped = expression.replace("\\", "\\\\").replace('"', '\\"')
    return self.command(f'-data-evaluate-expression {frame}"{escaped}"')[
      "value"
    ]

  ##
  # @brief Evaluate an integer C expression in the execution.
  #
  # @param[in] expression C expression.
  # @return Integer value.
  ##
  def evaluate_int(self, expression):
    return int(parse_value(self.evaluate(expression)))

  ##
  # @brief Run an execution command and wait until the execution stops.
  #
  # @param[in] command gdb/MI execution command.
  # @return Payload of the stop record.
  ##
  def execute(self, command):
    return self.update_stop(self.command(command, wait_stop=True))

  ##
  # @brief Update the thread and frame where execution stopped.
  #
  # @param[in] stop Payload of the stop record.
  # @return Payload of the stop record.
  ##
  def update_stop(self, stop):
    reason = stop.get("reason", "")
    if reason.startswith("exited") or reason == "signal-received":
      raise ExecutionError(f"execution stopped: {reason}")
    # The stop where a gdb call returns has no thread or frame.
    self.thread_id = stop.get("thread-id", self.thread_id)
    self.frame = stop.get("frame") or self.command("-stack-info-frame")["frame"]
    return stop

  ##
  # @brief Run a gdb/MI command and wait for its result.
  #
  # The console output of the command is kept in @c console_output, and the
  # stop record of a gdb call that stops inside in @c call_stop.
  #
  # @param[in] command gdb/MI command.
  # @param[in] wait_stop Whether to wait for the stop record of an execution
  # command.
  # @return Payload of the result record, or of the stop record if
  # @p wait_stop is set.
  ##
  def command(self, command, wait_stop=False):
    self.token += 1
    self.console_output = ""
    self.call_stop = None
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
        elif response["type"] == "console":
          self.console_output += response["payload"]
        # An execution command stops after its result.
        elif response["type"] == "notify" and response["message"] == "stopped":
          if wait_stop and result is not None:
            return response["payload"] or {}
          self.call_stop = response["payload"] or {}
      if result is not None and not wait_stop:
        return result
    raise ExecutionError(f"{command}: no response from gdb")


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Read the machine of an ELF executable.
#
# @param[in] executable Executable path.
# @return ELF machine.
##
def read_elf_machine(executable):
  with Path(executable).open("rb") as file:
    header = file.read(ELF_MACHINE_OFFSET + ELF_MACHINE_SIZE)
  return int.from_bytes(header[ELF_MACHINE_OFFSET:], "little")


##
# @brief Read a bit field of a register value.
#
# @param[in] value Register value.
# @param[in] position Position of the lowest bit of the field.
# @param[in] width Number of bits of the field.
# @return Field value.
##
def get_bits(value, position, width):
  return (value >> position) & ((1 << width) - 1)


##
# @brief Pause at every step.
#
# @param[in] activation Activation of the step.
# @param[in] step Step.
# @return @c True.
##
def pauses_at_every_step(activation, step):
  return True


##
# @brief Get the step that opens the frame of a step.
#
# A user function step belongs to the frame that calls it.
#
# @param[in] step Step.
# @return Step that opens the frame.
##
def get_frame_step(step):
  return step["caller"] if step["kind"] == "function" else step


##
# @brief Get a step and the steps that call its enclosing frames.
#
# @param[in] step Step.
# @return Steps from the step to the outermost frame, one per frame.
##
def get_frame_steps(step):
  steps = []
  while step is not None:
    steps.append(step)
    step = get_frame_step(step).get("caller")
  return steps


##
# @brief Get the frame of a step.
#
# @param[in] step Step.
# @return Runtime kind and model identifier of the frame.
##
def get_step_frame(step):
  frame = get_frame_step(step)
  if frame["kind"] == "node":
    return {"runtime": "activity", "model_id": frame["activity_id"]}
  return {"runtime": "hsm", "model_id": frame["hsm_id"]}


##
# @brief Get the depth of the frame of a step.
#
# @param[in] step Step.
# @return Number of frames from the outermost one to the one of the step.
##
def get_depth(step):
  return len(get_frame_steps(step))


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
