# ==============================================================================
# @brief Channels between EDF Model and a program.
#
# A channel gives access to the standard input and output of the program,
# wherever it runs. Opening a channel starts the program.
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
import socket
import subprocess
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

##
# @brief Maximum number of bytes read at once.
##
READ_SIZE = 4096

##
# @brief Time to connect to a server, in seconds.
##
CONNECT_TIMEOUT_S = 3

##
# @brief Time to reset the target, in seconds.
##
RESET_TIMEOUT_S = 10

##
# @brief GDB executable.
##
GDB = "arm-none-eabi-gdb"

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Channel to an executable run on host.
##
class ProcessChannel:
  ##
  # @brief Run the executable.
  #
  # @param[in] executable Path to the executable.
  ##
  def __init__(self, executable):
    self.process = subprocess.Popen(
      [Path(executable).resolve()],
      stdin=subprocess.PIPE,
      stdout=subprocess.PIPE,
      stderr=subprocess.STDOUT,
      bufsize=0,
    )

  ##
  # @brief Wait for output of the program.
  #
  # @return Received bytes, empty when the program ends.
  ##
  def read(self):
    return self.process.stdout.read(READ_SIZE)

  ##
  # @brief Send input to the program.
  #
  # @param[in] data Bytes to send.
  ##
  def write(self, data):
    self.process.stdin.write(data)

  ##
  # @brief Terminate the program, which ends a pending read.
  ##
  def close(self):
    self.process.kill()
    self.process.wait()

  ##
  # @brief Release the channel, once no read is pending.
  ##
  def release(self):
    self.process.stdin.close()
    self.process.stdout.close()


##
# @brief Channel to a program flashed on target.
##
class TargetChannel:
  ##
  # @brief Connect to the logging server and reset the target.
  #
  # @param[in] log_address Host and port of the logging server.
  # @param[in] gdb_address Host and port of the GDB server.
  ##
  def __init__(self, log_address, gdb_address):
    self.socket = socket.create_connection(log_address, CONNECT_TIMEOUT_S)
    self.socket.settimeout(None)
    try:
      reset_target(*gdb_address)
    except OSError:
      self.socket.close()
      raise

  ##
  # @brief Wait for output of the program.
  #
  # @return Received bytes, empty when the connection ends.
  ##
  def read(self):
    return self.socket.recv(READ_SIZE)

  ##
  # @brief Send input to the program.
  #
  # @param[in] data Bytes to send.
  ##
  def write(self, data):
    self.socket.sendall(data)

  ##
  # @brief End the connection, which ends a pending read.
  ##
  def close(self):
    try:
      self.socket.shutdown(socket.SHUT_RDWR)
    except OSError:
      pass  # Already disconnected by the server.

  ##
  # @brief Release the channel, once no read is pending.
  ##
  def release(self):
    self.socket.close()


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Reset the target and let it run.
#
# @param[in] host GDB server host.
# @param[in] port GDB server port.
##
def reset_target(host, port):
  # fmt: off
  command = [
    GDB,
    "-nx",
    "-batch",
    "-ex", f"set tcp connect-timeout {CONNECT_TIMEOUT_S}",
    "-ex", f"target remote {host}:{port}",
    "-ex", "monitor reset",
    "-ex", "continue&",
    "-ex", "disconnect",
  ]
  # fmt: on
  try:
    subprocess.run(
      command, check=True, capture_output=True, timeout=RESET_TIMEOUT_S
    )
  except subprocess.SubprocessError as error:
    raise OSError(
      f"cannot reset the target with the GDB server {host}:{port}"
    ) from error
