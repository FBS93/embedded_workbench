# ==============================================================================
# @brief Tests of the EDF Model diagrams and their SVG drawing.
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
import xml.etree.ElementTree as ElementTree
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.viewer.diagram import build_diagram
from sw.ecf.tools.edf_model.viewer.svg import assign_lanes
from sw.ecf.tools.edf_model.viewer.svg import render_svg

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
# @brief Build the diagram of the elevator example.
#
# @return Diagram rows.
##
def build_elevator_diagram():
  return build_diagram(load_project(ELEVATOR_PROJECT_PATH).hsms[0])


##
# @brief Verify the rows follow the model structure.
##
def test_rows():
  diagram = build_elevator_diagram()
  rows = {row.id: row for row in diagram}

  assert diagram[0].id == "elevator/initial"
  assert diagram[0].target == "elevator/state/operational"
  assert rows["elevator/state/idle"].depth == 1
  assert rows["elevator/state/idle"].has_rail
  assert rows["elevator/state/planning/entry"].get_text() == (
    "entry / plan_trip, publish_trip_ready"
  )
  assert rows["elevator/state/idle/on/request_elevator"].shape == "choice"

  then_row = rows["elevator/state/idle/on/request_elevator/then"]
  assert then_row.get_text() == (
    "[requested_floor_is_current] / capture_pickup_floor, set_pickup_phase"
  )
  assert then_row.target == "elevator/state/doors"

  internal = rows["elevator/state/operational/on/doorway_changed"]
  assert internal.is_internal and internal.target is None


##
# @brief Verify links sharing a target share a lane and overlapping links
# do not.
##
def test_assign_lanes():
  # Links to row 5 share a lane, placed right of the shorter overlapping nets.
  assert assign_lanes([(0, 5), (6, 5), (1, 3), (2, 4)]) == [2, 2, 0, 1]


##
# @brief Verify the SVG document is valid, deterministic and holds every row
# identifier once.
##
def test_svg():
  diagram = build_elevator_diagram()
  text = render_svg(diagram)
  assert text == render_svg(diagram)

  ids = [
    node.get("id")
    for node in ElementTree.fromstring(text).iter()
    if node.get("id") is not None
  ]
  assert ids == [row.id for row in diagram]
