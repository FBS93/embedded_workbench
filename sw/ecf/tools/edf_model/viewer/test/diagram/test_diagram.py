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
from sw.ecf.tools.edf_model.viewer.diagram import build_diagrams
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
# @brief Get the diagrams of the elevator example by identifier.
#
# @return Diagrams by identifier.
##
def get_elevator_diagrams():
  project = load_project(ELEVATOR_PROJECT_PATH)
  return {diagram.id: diagram for diagram in build_diagrams(project)}


##
# @brief Verify the HSM rows follow the model structure.
##
def test_hsm_rows():
  diagram = get_elevator_diagrams()["elevator"]
  rows = {row.id: row for row in diagram.rows}

  assert diagram.rows[0].id == "elevator/initial"
  assert rows["elevator/state/idle"].depth == 1
  assert rows["elevator/state/idle"].has_rail
  assert rows["elevator/state/idle/on/request_elevator"].shape == "choice"

  then_row = rows["elevator/state/idle/on/request_elevator/then"]
  assert then_row.get_text() == (
    "[requested_floor_is_current] / capture_pickup_floor, set_pickup_phase"
  )
  assert then_row.target == "elevator/state/doors"

  internal = rows[
    "elevator/state/awaiting_destination/on/select_destination/then"
  ]
  assert internal.is_internal and internal.target is None

  assert diagram.targets["elevator/state/planning/entry/call/0"] == (
    "elevator: planning entry · plan_trip"
  )


##
# @brief Verify the activity rows and the fall-through to the following row.
##
def test_activity_rows():
  diagram = get_elevator_diagrams()["elevator/operate_doors"]
  rows = {row.id: row for row in diagram.rows}
  prefix = "elevator/operate_doors/node"

  assert [row.id for row in diagram.rows if row.depth == 0] == [
    "elevator/operate_doors/initial",
    f"{prefix}/doorway_is_clear",
    f"{prefix}/open_doors",
    f"{prefix}/doors_blocked",
    f"{prefix}/close_doors",
    f"{prefix}/doors_closed",
  ]

  # open_doors skips doors_blocked, so its link is drawn, while close_doors
  # flows to the following row.
  assert rows[f"{prefix}/open_doors/next"].target == f"{prefix}/close_doors"
  assert rows[f"{prefix}/close_doors/next"].target is None


##
# @brief Verify links sharing a target share a lane and overlapping links
# do not.
##
def test_assign_lanes():
  # Links to row 5 share a lane, placed right of the shorter overlapping nets.
  assert assign_lanes([(0, 5), (6, 5), (1, 3), (2, 4)]) == [2, 2, 0, 1]


##
# @brief Verify the SVG documents are valid, deterministic and hold every
# row and breakpoint target identifier once.
##
def test_svg():
  for diagram in get_elevator_diagrams().values():
    text = render_svg(diagram)
    assert text == render_svg(diagram)

    ids = [
      node.get("id")
      for node in ElementTree.fromstring(text).iter()
      if node.get("id") is not None
    ]
    assert len(ids) == len(set(ids))
    assert {row.id for row in diagram.rows} <= set(ids)
    assert set(diagram.targets) <= set(ids)
