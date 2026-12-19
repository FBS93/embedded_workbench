# ==============================================================================
# @brief Tests that the versioned code of the elevator example is up to date.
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
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.codegen.codegen import get_outdated_files
from sw.ecf.tools.edf_model.codegen.codegen import render
from sw.ecf.tools.edf_model.model.model_loader import load_project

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
# @brief Verify the versioned code matches the code generated from the model.
##
def test_example_up_to_date():
  project = load_project(ELEVATOR_PROJECT_PATH)

  assert get_outdated_files(render(project), project.output) == []
