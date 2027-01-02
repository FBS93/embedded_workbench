# ==============================================================================
# @brief Tests of the HTTP server of the EDF Model viewer.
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
import os
from functools import partial
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import pytest

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.link.channel import ProcessChannel
from sw.ecf.tools.edf_model.link.link import Link
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.viewer.server import ViewerServer

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Elevator example project file path.
##
ELEVATOR_PROJECT_PATH = (
  Path(__file__).parents[3] / "examples" / "elevator" / "project.yaml"
)

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Provide the URL of a viewer of the elevator example.
#
# @return Generator of the URL.
##
@pytest.fixture
def url():
  executable = os.environ["EDF_MODEL_ELEVATOR_EXECUTABLE"]
  link = Link(
    load_project(ELEVATOR_PROJECT_PATH), partial(ProcessChannel, executable)
  )
  server = ViewerServer(link)
  Thread(target=server.serve_forever, daemon=True).start()
  yield server.get_url()
  server.shutdown()
  server.server_close()
  link.close()


##
# @brief Request the JSON API.
#
# @param[in] url Request URL.
# @param[in] body Command arguments, or @c None for a GET request.
# @return Response data.
##
def request(url, body=None):
  data = None if body is None else json.dumps(body).encode("utf-8")
  with urlopen(url, data) as response:
    return json.loads(response.read())


##
# @brief Request the state until a condition is met, as the page does.
#
# @param[in] url Viewer URL.
# @param[in] condition Function returning whether a state is the expected one.
# @return State.
##
def wait_state(url, condition):
  state = request(f"{url}api/state")
  while not condition(state):
    version = state["version"]
    state = request(f"{url}api/state?version={version}")
    assert state["version"] != version, state
  return state


##
# @brief Verify the page files and the project are served.
#
# @param[in] url Viewer URL.
##
def test_page(url):
  for path in ("", "viewer.css", "viewer.js"):
    with urlopen(url + path) as response:
      assert response.read()

  project = request(f"{url}api/project")
  assert [diagram["id"] for diagram in project["diagrams"]] == ["elevator"]
  assert project["events"][0] == {
    "id": "request_elevator",
    "parameters": [{"name": "floor", "type": "uint8_t"}],
  }


##
# @brief Verify an event sent from the page updates the state.
#
# @param[in] url Viewer URL.
##
def test_send_event(url):
  state = wait_state(url, lambda state: state["status"] == "running")
  assert state["states"] == {"elevator": "idle"}

  request(
    f"{url}api/send_event",
    {"event_id": "request_elevator", "parameters": {"floor": "3"}},
  )
  state = wait_state(
    url, lambda state: state["states"]["elevator"] == "awaiting_destination"
  )
  assert state["active"] == [
    "elevator/state/awaiting_destination",
    "elevator/state/operational",
  ]
  assert state["log"][1] == {
    "hsm_id": "elevator",
    "event": "request_elevator(floor=3)",
    "is_injected": True,
    "transition": "elevator: idle → planning",
    "row": "elevator/state/planning",
  }

  request(f"{url}api/restart", {})
  state = wait_state(url, lambda state: state["status"] == "running")
  assert [entry["event"] for entry in state["log"]] == ["start"]


##
# @brief Verify the errors of the requests are returned.
#
# @param[in] url Viewer URL.
##
@pytest.mark.parametrize(
  ("path", "body", "status", "message"),
  [
    ("api/missing", None, 404, "unknown path"),
    ("api/missing", {}, 404, "unknown path"),
    ("api/send_event", {"event_id": "missing"}, 400, "unknown event"),
    ("api/send_event", {}, 400, "event_id"),
    ("api/send_event", [], 400, "list"),
  ],
)
def test_invalid_request(url, path, body, status, message):
  with pytest.raises(HTTPError) as error:
    request(url + path, body)
  assert error.value.code == status
  assert message in json.loads(error.value.read())["error"]
