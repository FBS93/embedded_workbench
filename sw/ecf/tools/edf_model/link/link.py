# ==============================================================================
# @brief Link of EDF Model with a running program.
#
# Follows the program generated from a project through its traces and injects
# events into it, without stopping it.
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
import struct
from collections import deque
from dataclasses import dataclass
from dataclasses import replace
from threading import Condition
from threading import Lock
from threading import Thread

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.link import protocol

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Link status: waiting for the program to start, following it, or not
# connected to it.
##
STATUS_WAITING = "waiting"
STATUS_RUNNING = "running"
STATUS_STOPPED = "stopped"

##
# @brief Number of log entries kept, and of characters of program output.
##
LOG_SIZE = 10000
OUTPUT_SIZE = 100000

##
# @brief Default time to wait for a condition, in seconds.
##
WAIT_TIMEOUT_S = 10

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Error raised when the program cannot be reached or an event is not
# valid.
##
class LinkError(Exception):
  pass


##
# @brief Event received by an HSM, or start of the HSM.
##
@dataclass
class LogEntry:
  ##
  # @brief HSM identifier.
  ##
  hsm_id: str
  ##
  # @brief Event identifier, or @c None for the start of the HSM.
  ##
  event_id: str | None
  ##
  # @brief Parameter values by name.
  ##
  parameters: dict
  ##
  # @brief Whether the event was injected, otherwise it is internal.
  ##
  is_injected: bool
  ##
  # @brief Active state before the event, or @c None for the start of the HSM.
  ##
  source: str | None
  ##
  # @brief Active state after the event, or @c None until the HSM starts.
  ##
  target: str | None


##
# @brief Link with a program generated from a project.
#
# A thread receives the traces. The link can be used from any thread.
##
class Link:
  ##
  # @brief Open the link.
  #
  # @param[in] project Validated project.
  # @param[in] open_channel Function opening a channel to the program.
  ##
  def __init__(self, project, open_channel):
    self.project = project
    self.open_channel = open_channel
    self.changed = Condition()
    self.sending = Lock()
    self.version = 0
    self.states_of = [
      [state.id for state, _ in hsm.iter_states()] for hsm in project.hsms
    ]
    self.events_of = [
      {
        transition.event
        for state, _ in hsm.iter_states()
        for transition in state.transitions
      }
      for hsm in project.hsms
    ]
    self.open()

  ##
  # @brief Open the channel, which starts the program.
  ##
  def open(self):
    self.log = deque(maxlen=LOG_SIZE)
    self.output = ""
    self.received = b""
    self.status = STATUS_WAITING
    self.error = ""
    self.clear()
    try:
      self.channel = self.open_channel()
    except OSError as error:
      raise LinkError(f"cannot reach the program: {error}") from error
    self.thread = Thread(target=self.follow, daemon=True)
    self.thread.start()

  ##
  # @brief Forget the program state.
  ##
  def clear(self):
    self.is_started = False
    self.parameters = []
    self.layouts = [{} for _ in self.project.events]
    self.states = [None] * len(self.project.hsms)
    self.last_entries = [None] * len(self.project.hsms)
    self.injected = [[] for _ in self.project.hsms]

  ##
  # @brief Close the link.
  ##
  def close(self):
    self.channel.close()
    self.thread.join()
    self.channel.release()

  ##
  # @brief Restart the program, discarding the log.
  ##
  def restart(self):
    # Ends a send blocked by a program that does not read its input.
    self.channel.close()
    with self.sending:
      self.close()
      with self.changed:
        try:
          self.open()
        except LinkError as error:
          self.stop(str(error))
          raise
        finally:
          self.notify()

  ##
  # @brief Inject an event.
  #
  # @param[in] event_id Event identifier.
  # @param[in] parameters Parameter values by name, as accepted by
  # @ref protocol.encode_value, or @c None if the event has none.
  ##
  def send_event(self, event_id, parameters=None):
    index = self.get_event_index(event_id)
    receivers = [
      position
      for position, event_ids in enumerate(self.events_of)
      if event_id in event_ids
    ]
    if not receivers:
      raise LinkError(f"no HSM handles event '{event_id}'")

    with self.sending:
      with self.changed:
        if self.status != STATUS_RUNNING:
          raise LinkError(f"the program is not running: {self.status}")
        try:
          data = protocol.encode_parameters(
            self.layouts[index], parameters or {}
          )
        except ValueError as error:
          raise LinkError(f"event '{event_id}': {error}") from error
        # Traces do not tell the origin of the events, so each receiver is
        # expected to get the injected ones.
        for position in receivers:
          self.injected[position].append((index, data))
      # The program output is received while sending, so neither side blocks.
      try:
        self.channel.write(
          protocol.encode_frame(struct.pack("<H", index) + data)
        )
      except OSError as error:
        raise LinkError(f"event '{event_id}': {error}") from error

  ##
  # @brief Get the active state of an HSM.
  #
  # @param[in] hsm_id HSM identifier.
  # @return State identifier, or @c None if it is not known.
  ##
  def get_state(self, hsm_id):
    with self.changed:
      for hsm, state in zip(self.project.hsms, self.states):
        if hsm.id == hsm_id:
          return state
    raise LinkError(f"unknown HSM '{hsm_id}'")

  ##
  # @brief Get the events received by the HSMs since the link was opened.
  #
  # @return Last @ref LOG_SIZE entries, from oldest to newest.
  ##
  def get_log(self):
    with self.changed:
      return [replace(entry) for entry in self.log]

  ##
  # @brief Get the output of the program other than traces.
  #
  # @return Last @ref OUTPUT_SIZE characters.
  ##
  def get_output(self):
    with self.changed:
      # Text is shown as received, before the frame delimiting it.
      pending = decode_text(self.received)
      is_text = all(item.isprintable() or item.isspace() for item in pending)
      return self.output + (pending if is_text else "")

  ##
  # @brief Get the link status.
  #
  # @return Status and error text, empty if there is no error.
  ##
  def get_status(self):
    with self.changed:
      return self.status, self.error

  ##
  # @brief Wait until a condition is met, checked each time something changes.
  #
  # @param[in] condition Function returning whether the condition is met.
  # @param[in] timeout Maximum time to wait, in seconds.
  # @return Whether the condition is met.
  ##
  def wait(self, condition, timeout=WAIT_TIMEOUT_S):
    with self.changed:
      return self.changed.wait_for(condition, timeout)

  ##
  # @brief Receive the program output until the channel ends.
  ##
  def follow(self):
    while True:
      try:
        data = self.channel.read()
      except OSError:
        data = b""
      with self.changed:
        if data:
          self.receive(data)
        elif self.status != STATUS_STOPPED:
          self.stop("the program ended or the connection was lost")
        self.notify()
      if not data:
        return

  ##
  # @brief Notify a change to the waiting threads.
  ##
  def notify(self):
    self.version += 1
    self.changed.notify_all()

  ##
  # @brief Mark the program as not followed.
  #
  # @param[in] error Reason.
  ##
  def stop(self, error):
    self.is_started = False
    self.status = STATUS_STOPPED
    self.error = error

  ##
  # @brief Split the program output into frames and text.
  #
  # @param[in] data Received bytes.
  ##
  def receive(self, data):
    *segments, self.received = (self.received + data).split(protocol.DELIMITER)
    for segment in segments:
      frame = protocol.decode_frame(segment)
      if frame is None:
        self.output = (self.output + decode_text(segment))[-OUTPUT_SIZE:]
      else:
        try:
          self.process(frame)
        except (IndexError, ValueError, struct.error):
          # Previous frames were lost, such as the start of the program.
          self.stop("some traces were lost, restart the program")

  ##
  # @brief Process a frame.
  #
  # @param[in] frame Frame content.
  ##
  def process(self, frame):
    kind = frame[0]
    fields = frame[1:]
    if kind == protocol.FRAME_START:
      self.start(*struct.unpack("<I", fields))
    elif not self.is_started:
      return  # The model of the program is not known.
    elif kind == protocol.FRAME_PARAMETER:
      layout = protocol.ParameterLayout(*struct.unpack("<BHHH", fields))
      self.parameters.append(layout)
    elif kind == protocol.FRAME_READY:
      self.set_layouts()
      self.status = STATUS_RUNNING
    elif kind == protocol.FRAME_EVENT:
      hsm, state, event = struct.unpack_from("<BBH", fields)
      self.log_event(hsm, state, event, fields[struct.calcsize("<BBH") :])
    elif kind == protocol.FRAME_STATE:
      hsm, state = fields
      self.states[hsm] = self.states_of[hsm][state]
      self.last_entries[hsm].target = self.states[hsm]

  ##
  # @brief Process the start of the program.
  #
  # @param[in] signature Signature of the model of the program.
  ##
  def start(self, signature):
    self.clear()
    if signature != self.project.get_signature():
      self.stop("the program was not generated from the current model")
      return
    self.status = STATUS_WAITING
    self.error = ""
    self.is_started = True
    for index, hsm in enumerate(self.project.hsms):
      self.add_entry(index, LogEntry(hsm.id, None, {}, False, None, None))

  ##
  # @brief Set the layouts of the event parameters, received in model order.
  ##
  def set_layouts(self):
    events = self.project.events
    if len(self.parameters) != sum(len(event.parameters) for event in events):
      raise ValueError("unexpected number of parameters")
    layouts = iter(self.parameters)
    self.layouts = [
      {parameter.name: next(layouts) for parameter in event.parameters}
      for event in events
    ]

  ##
  # @brief Log an event received by an HSM.
  #
  # @param[in] hsm Position of the HSM.
  # @param[in] state Position of the active state.
  # @param[in] event Position of the event.
  # @param[in] data Parameter bytes.
  ##
  def log_event(self, hsm, state, event, data):
    is_injected = False
    for item in self.injected[hsm]:
      # The padding at the end of the parameters is only received.
      if item[0] == event and data.startswith(item[1]):
        self.injected[hsm].remove(item)
        is_injected = True
        break
    state_id = self.states_of[hsm][state]
    self.states[hsm] = state_id
    self.add_entry(
      hsm,
      LogEntry(
        self.project.hsms[hsm].id,
        self.project.events[event].id,
        protocol.decode_parameters(self.layouts[event], data),
        is_injected,
        state_id,
        state_id,
      ),
    )

  ##
  # @brief Add the log entry of an HSM, updated by the states it enters.
  #
  # @param[in] hsm Position of the HSM.
  # @param[in] entry Log entry.
  ##
  def add_entry(self, hsm, entry):
    self.log.append(entry)
    self.last_entries[hsm] = entry

  ##
  # @brief Get the position of an event in the project.
  #
  # @param[in] event_id Event identifier.
  # @return Position.
  ##
  def get_event_index(self, event_id):
    for index, event in enumerate(self.project.events):
      if event.id == event_id:
        return index
    raise LinkError(f"unknown event '{event_id}'")


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Decode program text.
#
# @param[in] data Text bytes.
# @return Text with unknown bytes replaced.
##
def decode_text(data):
  return data.decode("utf-8", errors="replace")
