#!/usr/bin/env python3

# ==============================================================================
# @brief HTTP server of the EDF Model viewer.
#
# Serves the browser page and exposes the link with the program as a JSON API.
#
# Usage:
#   python3 -m sw.ecf.tools.edf_model.viewer.server -i <project_path>
#     (-e <executable_path> | -t <log_host>:<log_port> <gdb_host>:<gdb_port>)
#     [-p <port>]
#
# Parameters:
#   -i Path to the project YAML file.
#   -e Path to the executable generated from the project, run on host.
#   -t Addresses of the logging and GDB servers of the target, already flashed
#      with the project.
#   -p Optional local port; by default a free port is chosen.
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
import argparse
import json
import signal
import sys
from functools import partial
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from urllib.parse import urlsplit

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.link.channel import ProcessChannel
from sw.ecf.tools.edf_model.link.channel import TargetChannel
from sw.ecf.tools.edf_model.link.link import Link
from sw.ecf.tools.edf_model.link.link import LinkError
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.viewer.diagram import build_diagram
from sw.ecf.tools.edf_model.viewer.diagram import get_state_row_id
from sw.ecf.tools.edf_model.viewer.svg import render_svg

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Directory of the browser page files.
##
STATIC_DIR = Path(__file__).parent / "static"

##
# @brief Browser page files by request path, with their content type.
##
STATIC_FILES = {
  "/": ("index.html", "text/html"),
  "/viewer.css": ("viewer.css", "text/css"),
  "/viewer.js": ("viewer.js", "text/javascript"),
}

##
# @brief Number of log entries shown.
##
LOG_SIZE = 500

##
# @brief Maximum time a state request waits for a change, in seconds.
##
STATE_TIMEOUT_S = 5

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Handler of the viewer HTTP requests.
##
class RequestHandler(BaseHTTPRequestHandler):
  ##
  # @brief Handle a connection.
  ##
  def handle(self):
    try:
      super().handle()
    except OSError:
      pass  # The page or the server was closed.

  ##
  # @brief Serve the browser page, the project and the program state.
  ##
  def do_GET(self):
    link = self.server.link
    url = urlsplit(self.path)
    if url.path in STATIC_FILES:
      file_name, content_type = STATIC_FILES[url.path]
      self.send(200, (STATIC_DIR / file_name).read_bytes(), content_type)
    elif url.path == "/api/project":
      self.send_json(200, build_project(link.project))
    elif url.path == "/api/state":
      # Wait for a version other than the one known by the page.
      version = parse_qs(url.query).get("version", [""])[0]
      link.wait(lambda: str(link.version) != version, STATE_TIMEOUT_S)
      self.send_json(200, build_state(link))
    else:
      self.send_json(404, {"error": f"unknown path {url.path}"})

  ##
  # @brief Run a command.
  ##
  def do_POST(self):
    link = self.server.link
    length = int(self.headers.get("Content-Length", 0))
    try:
      body = json.loads(self.rfile.read(length) or b"{}")
      if self.path == "/api/send_event":
        link.send_event(body["event_id"], body.get("parameters"))
      elif self.path == "/api/restart":
        link.restart()
      else:
        self.send_json(404, {"error": f"unknown path {self.path}"})
        return
    except (KeyError, LinkError, TypeError, ValueError) as error:
      self.send_json(400, {"error": str(error)})
      return
    self.send_json(200, {})

  ##
  # @brief Send a JSON response.
  #
  # @param[in] status HTTP status code.
  # @param[in] data JSON-serializable data.
  ##
  def send_json(self, status, data):
    self.send(status, json.dumps(data).encode("utf-8"), "application/json")

  ##
  # @brief Send a response.
  #
  # @param[in] status HTTP status code.
  # @param[in] body Response body.
  # @param[in] content_type Response content type.
  ##
  def send(self, status, body, content_type):
    self.send_response(status)
    self.send_header("Content-Type", f"{content_type}; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  ##
  # @brief Silence the request log.
  #
  # @param[in] format_text Log format.
  # @param[in] args Log arguments.
  ##
  def log_message(self, format_text, *args):
    pass


##
# @brief HTTP server holding the link with the program.
##
class ViewerServer(ThreadingHTTPServer):
  ##
  # @brief Create a server bound to a local port.
  #
  # @param[in] link Link with the program.
  # @param[in] port Local port, or 0 for a free port.
  ##
  def __init__(self, link, port=0):
    super().__init__(("127.0.0.1", port), RequestHandler)
    self.link = link

  ##
  # @brief Get the page URL.
  #
  # @return URL.
  ##
  def get_url(self):
    return f"http://127.0.0.1:{self.server_address[1]}/"


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Build the project data shown by the viewer, which does not change.
#
# @param[in] project Validated project.
# @return Diagram of each HSM and event catalog.
##
def build_project(project):
  return {
    "diagrams": [
      {"id": hsm.id, "svg": render_svg(build_diagram(hsm))}
      for hsm in project.hsms
    ],
    "events": [
      {
        "id": event.id,
        "parameters": [
          {"name": parameter.name, "type": parameter.type}
          for parameter in event.parameters
        ],
      }
      for event in project.events
    ],
  }


##
# @brief Build the program state shown by the viewer.
#
# @param[in] link Link with the program.
# @return JSON-serializable state.
##
def build_state(link):
  # The version is read first, so later changes are requested again.
  version = link.version
  status, error = link.get_status()
  states = {hsm.id: link.get_state(hsm.id) for hsm in link.project.hsms}
  return {
    "version": version,
    "status": status,
    "error": error,
    "states": states,
    "active": [
      get_state_row_id(hsm.id, state_id)
      for hsm in link.project.hsms
      for state_id in get_active_states(hsm, states[hsm.id])
    ],
    "log": [
      {
        "hsm_id": entry.hsm_id,
        "event": describe_event(entry),
        "is_injected": entry.is_injected,
        "transition": describe_transition(entry),
        "row": entry.target and get_state_row_id(entry.hsm_id, entry.target),
      }
      for entry in link.get_log()[-LOG_SIZE:]
    ],
    "output": link.get_output(),
  }


##
# @brief Get the active states of an HSM.
#
# @param[in] hsm HSM.
# @param[in] state_id Innermost active state, or @c None if it is not known.
# @return State identifiers from the innermost to the top-level one.
##
def get_active_states(hsm, state_id):
  parents = hsm.get_state_parents()
  active = []
  while state_id is not None:
    active.append(state_id)
    state_id = parents[state_id]
  return active


##
# @brief Describe the event of a log entry.
#
# @param[in] entry Log entry.
# @return Text.
##
def describe_event(entry):
  if entry.event_id is None:
    return "start"
  parameters = ", ".join(
    f"{name}={json.dumps(value)}" for name, value in entry.parameters.items()
  )
  return f"{entry.event_id}({parameters})" if parameters else entry.event_id


##
# @brief Describe the state change of a log entry.
#
# @param[in] entry Log entry.
# @return Text.
##
def describe_transition(entry):
  if entry.source == entry.target:
    return f"{entry.hsm_id}: {entry.target or ''}"
  source = f"{entry.source} → " if entry.source else "→ "
  return f"{entry.hsm_id}: {source}{entry.target}"


##
# @brief Parse command-line arguments.
#
# @return Parsed arguments.
##
def parse_arguments():
  parser = argparse.ArgumentParser(
    description="View a running EDF Model project and inject events into it."
  )
  parser.add_argument("-i", required=True, help="Path to the project file.")
  program = parser.add_mutually_exclusive_group(required=True)
  program.add_argument("-e", help="Path to the executable, run on host.")
  program.add_argument(
    "-t",
    nargs=2,
    type=parse_address,
    metavar=("LOG", "GDB"),
    help="Logging and GDB servers of the target, as <host>:<port>.",
  )
  parser.add_argument("-p", type=int, default=0, help="Local port.")
  return parser.parse_args()


##
# @brief Parse a network address.
#
# @param[in] text Address, as host and port separated by a colon.
# @return Host and port.
##
def parse_address(text):
  host, _, port = text.rpartition(":")
  return host, int(port)


##
# @brief Serve the viewer of the project given on the command line.
#
# @return Process exit code.
##
def main():
  arguments = parse_arguments()
  # Close the program also when the viewer is terminated.
  signal.signal(signal.SIGTERM, signal.default_int_handler)
  if arguments.e is not None:
    open_channel = partial(ProcessChannel, arguments.e)
  else:
    open_channel = partial(TargetChannel, *arguments.t)

  try:
    link = Link(load_project(arguments.i), open_channel)
  except (ModelError, LinkError) as error:
    print(f"❌ Error: {error}", file=sys.stderr)
    return 1

  server = ViewerServer(link, arguments.p)
  print(f"EDF Model viewer: {server.get_url()}", flush=True)
  try:
    server.serve_forever()
  except KeyboardInterrupt:
    pass
  finally:
    server.server_close()
    link.close()
  return 0


# ==============================================================================
# SCRIPT ENTRY POINT
# ==============================================================================

if __name__ == "__main__":
  sys.exit(main())
