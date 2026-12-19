#!/usr/bin/env python3

# ==============================================================================
# @brief HTTP server of the EDF Model viewer.
#
# Serves the browser page and exposes the debugging session as a JSON API. The
# server handles one request at a time, so the session is never accessed
# concurrently.
#
# Usage:
#   python3 -m sw.ecf.tools.edf_model.viewer.server -i <project_path>
#     -e <executable_path> [-p <port>]
#
# Parameters:
#   -i Path to the project YAML file.
#   -e Path to the executable generated from the project.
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
import sys
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Lock

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.runtime.runtime import ExecutionError
from sw.ecf.tools.edf_model.viewer.session import Session
from sw.ecf.tools.edf_model.viewer.session import SessionError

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
# @brief Session commands by request path, with their argument names.
##
COMMANDS = {
  "/api/reset": ("reset", ()),
  "/api/play": ("play", ()),
  "/api/pause": ("pause", ()),
  "/api/step_into": ("step_into", ()),
  "/api/step_over": ("step_over", ()),
  "/api/step_out": ("step_out", ()),
  "/api/send_event": ("send_event", ("event_id", "parameters")),
  "/api/set_variable": ("set_variable", ("hsm_id", "name", "value")),
  "/api/toggle_breakpoint": ("toggle_breakpoint", ("id",)),
  "/api/remove_breakpoint": ("remove_breakpoint", ("id",)),
  "/api/enable_breakpoint": ("enable_breakpoint", ("id", "enabled")),
  "/api/move_breakpoint": ("move_breakpoint", ("id", "index")),
}

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Handler of the viewer HTTP requests.
##
class RequestHandler(BaseHTTPRequestHandler):
  ##
  # @brief Serve the browser page, the project data and the session state.
  ##
  def do_GET(self):
    session = self.server.session
    if self.path in STATIC_FILES:
      file_name, content_type = STATIC_FILES[self.path]
      self.send(200, (STATIC_DIR / file_name).read_bytes(), content_type)
    elif self.path == "/api/project":
      self.send_json(200, session.get_project())
    elif self.path == "/api/session":
      with self.server.lock:
        state = session.get_state()
      self.send_json(200, state)
    else:
      self.send_json(404, {"error": f"unknown path {self.path}"})

  ##
  # @brief Run a session command and return the new session state.
  ##
  def do_POST(self):
    session = self.server.session
    if self.path not in COMMANDS:
      self.send_json(404, {"error": f"unknown path {self.path}"})
      return

    method, names = COMMANDS[self.path]
    length = int(self.headers.get("Content-Length", 0))
    try:
      body = json.loads(self.rfile.read(length) or b"{}")
      with self.server.lock:
        getattr(session, method)(*(body.get(name) for name in names))
        state = session.get_state()
    except (ExecutionError, SessionError, TypeError, ValueError) as error:
      self.send_json(400, {"error": str(error)})
      return
    self.send_json(200, state)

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
# @brief HTTP server holding the debugging session.
#
# Connections are served in parallel, as browsers keep idle ones open, and the
# session is used by one request at a time.
##
class ViewerServer(ThreadingHTTPServer):
  ##
  # @brief Create a server bound to a local port.
  #
  # @param[in] session Debugging session.
  # @param[in] port Local port, or 0 for a free port.
  ##
  def __init__(self, session, port=0):
    super().__init__(("127.0.0.1", port), RequestHandler)
    self.session = session
    self.lock = Lock()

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
# @brief Parse command-line arguments.
#
# @return Parsed arguments.
##
def parse_arguments():
  parser = argparse.ArgumentParser(
    description="Debug an EDF Model project running under gdb."
  )
  parser.add_argument("-i", required=True, help="Path to the project file.")
  parser.add_argument("-e", required=True, help="Path to the executable.")
  parser.add_argument("-p", type=int, default=0, help="Local port.")
  return parser.parse_args()


##
# @brief Serve the viewer of the project given on the command line.
#
# @return Process exit code.
##
def main():
  arguments = parse_arguments()
  try:
    session = Session(load_project(arguments.i), arguments.e)
  except (ModelError, ExecutionError) as error:
    print(f"❌ Error: {error}", file=sys.stderr)
    return 1

  server = ViewerServer(session, arguments.p)
  print(f"EDF Model viewer: {server.get_url()}")
  try:
    server.serve_forever()
  except KeyboardInterrupt:
    pass
  finally:
    server.server_close()
    session.close()
  return 0


# ==============================================================================
# SCRIPT ENTRY POINT
# ==============================================================================

if __name__ == "__main__":
  sys.exit(main())
