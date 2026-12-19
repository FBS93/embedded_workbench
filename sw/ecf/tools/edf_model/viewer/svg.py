#!/usr/bin/env python3

# ==============================================================================
# @brief SVG drawing of EDF Model diagrams in the linear notation.
#
# Each row is drawn as text indented by its depth. Rows that can be pointed to
# draw a rail, and each link runs from its row to a vertical lane and ends with
# an arrowhead on the rail of its target. Links with the same target share one
# lane, and lanes are assigned by fixed rules, so the drawing is deterministic.
#
# Usage:
#   python3 -m sw.ecf.tools.edf_model.viewer.svg -i <project_path>
#     -o <output_path>
#
# Parameters:
#   -i Path to the project YAML file.
#   -o Path to the output directory where one SVG file per diagram is stored.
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
import sys
from pathlib import Path
from xml.sax.saxutils import escape
from xml.sax.saxutils import quoteattr

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.viewer.diagram import build_diagrams

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Font size in pixels.
##
FONT_SIZE = 13

##
# @brief Width of one character of the monospace font, in pixels.
##
CHAR_WIDTH = 0.6 * FONT_SIZE

##
# @brief Height of a row.
##
ROW_HEIGHT = 24

##
# @brief Horizontal offset of each indentation level.
##
INDENT = 20

##
# @brief Space around the drawing.
##
MARGIN = 12

##
# @brief Width of the left gutter holding the breakpoint markers.
##
GUTTER = 16

##
# @brief Width reserved for the leading shape of a row.
##
SHAPE_WIDTH = 16

##
# @brief Horizontal distance between lanes.
##
LANE_GAP = 14

##
# @brief Horizontal gap between the end of a label and its rail or link.
##
LABEL_GAP = 8

##
# @brief Minimum horizontal distance from the longest label to the first lane.
##
LANE_OFFSET = 24

##
# @brief Length of a link arrowhead.
##
ARROW_SIZE = 8

##
# @brief Monospace font families, so text widths follow @ref CHAR_WIDTH.
##
FONT_FAMILY = (
  'ui-monospace, Menlo, Consolas, "DejaVu Sans Mono", "Liberation Mono", '
  "monospace"
)

##
# @brief Base style of the diagrams. Viewer states are styled by the viewer.
#
# Row backgrounds multiply with what is below, so the links and arrowheads of
# other rows crossing a highlighted row stay visible.
##
STYLE = """
.edf-model-diagram text { fill: #1f2328; white-space: pre; }
.edf-model-diagram .row-bg { fill: transparent; mix-blend-mode: multiply; }
.edf-model-diagram .marker { fill: transparent; }
.edf-model-diagram .state { font-weight: 600; }
.edf-model-diagram .node { font-weight: 600; }
.edf-model-diagram .keyword { fill: #6e7781; }
.edf-model-diagram .trigger { fill: #0550ae; font-weight: 600; }
.edf-model-diagram .guard { fill: #8250df; }
.edf-model-diagram .call { fill: #1a7f37; }
.edf-model-diagram .activity { text-decoration: underline; }
.edf-model-diagram .value { fill: #953800; }
.edf-model-diagram .rail { stroke: #cf222e; stroke-width: 1.5; }
.edf-model-diagram .guide { stroke: #d0d7de; stroke-width: 1; }
.edf-model-diagram .link { stroke: #57606a; stroke-width: 1.2; fill: none; }
.edf-model-diagram .arrow { fill: #57606a; }
.edf-model-diagram .internal { fill: #57606a; }
.edf-model-diagram .shape { fill: #57606a; }
.edf-model-diagram .shape-final { fill: none; stroke: #57606a;
  stroke-width: 1.5; }
"""

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Assign a lane to each link.
#
# Links with the same target form a net sharing one lane. Shorter nets are
# placed first, each in the leftmost lane where it does not overlap another
# net.
#
# @param[in] links Links as (source row index, target row index) pairs.
# @return Lane index of each link, in the order of @p links.
##
def assign_lanes(links):
  nets = {}
  for source, target in links:
    low, high = nets.get(target, (target, target))
    nets[target] = (min(low, source), max(high, source))

  ordered = sorted(
    nets.items(), key=lambda item: (item[1][1] - item[1][0], item)
  )
  lanes = []
  lane_of_target = {}
  for target, (low, high) in ordered:
    for index, lane in enumerate(lanes):
      if all(
        high < other_low or low > other_high for other_low, other_high in lane
      ):
        lane.append((low, high))
        lane_of_target[target] = index
        break
    else:
      lane_of_target[target] = len(lanes)
      lanes.append([(low, high)])

  return [lane_of_target[target] for _, target in links]


##
# @brief Return the vertical center of a row.
#
# @param[in] index Row index.
# @return Vertical position.
##
def get_row_center_y(index):
  return MARGIN + index * ROW_HEIGHT + ROW_HEIGHT / 2


##
# @brief Render a diagram as an SVG document.
#
# @param[in] diagram Diagram.
# @return SVG text.
##
def render_svg(diagram):
  rows = diagram.rows
  index_of = {row.id: index for index, row in enumerate(rows)}
  links = [
    (index, index_of[row.target])
    for index, row in enumerate(rows)
    if row.target is not None
  ]
  lanes = dict(zip((source for source, _ in links), assign_lanes(links)))

  # Lanes start right of the longest text, so links never cross a label.
  text_x = [
    MARGIN + GUTTER + row.depth * INDENT + (SHAPE_WIDTH if row.shape else 0)
    for row in rows
  ]
  label_end = [
    x + len(row.get_text()) * CHAR_WIDTH for x, row in zip(text_x, rows)
  ]
  lane_x0 = max(label_end) + LANE_OFFSET
  width = lane_x0 + max(len(set(lanes.values())), 1) * LANE_GAP + MARGIN
  height = 2 * MARGIN + len(rows) * ROW_HEIGHT

  parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" class="edf-model-diagram" '
    f'width="{width:g}" height="{height:g}" '
    f'viewBox="0 0 {width:g} {height:g}" font-size="{FONT_SIZE}" '
    f"font-family={quoteattr(FONT_FAMILY)}>",
    f"<style>{STYLE}</style>",
  ]
  parts.extend(render_guides(rows))

  for index, row in enumerate(rows):
    y = get_row_center_y(index)
    classes = ["row"]
    if row.id in diagram.targets:
      classes.append("target")
    attributes = f'id={quoteattr(row.id)} class="{" ".join(classes)}"'
    if row.target is not None:
      attributes += f" data-target={quoteattr(row.target)}"
    parts.append(f"<g {attributes}>")

    # Background and gutter marker, styled by the page for highlights and
    # breakpoints.
    parts.append(
      f'<rect class="row-bg" x="0" y="{y - ROW_HEIGHT / 2:g}" '
      f'width="{width:g}" height="{ROW_HEIGHT}"/>'
    )
    parts.append(
      f'<circle class="marker" cx="{MARGIN + GUTTER / 2:g}" cy="{y:g}" r="4"/>'
    )
    if row.shape is not None:
      parts.append(render_shape(row.shape, text_x[index] - SHAPE_WIDTH, y))
    parts.append(render_text(row, text_x[index], y))

    start = label_end[index] + LABEL_GAP
    if row.has_rail:
      parts.append(
        f'<line class="rail" x1="{start:g}" y1="{y:g}" '
        f'x2="{width - MARGIN:g}" y2="{y:g}"/>'
      )
    if row.target is not None:
      lane_x = lane_x0 + lanes[index] * LANE_GAP
      target_y = get_row_center_y(index_of[row.target])
      parts.append(
        f'<path class="link" d="M{start:g},{y:g} H{lane_x:g} V{target_y:g}"/>'
      )
      parts.append(render_arrow(lane_x, target_y, target_y > y))
    if row.is_internal:
      parts.append(
        f'<rect class="internal" x="{start:g}" y="{y - 3:g}" '
        'width="6" height="6"/>'
      )
    parts.append("</g>")

  parts.append("</svg>")
  return "\n".join(parts) + "\n"


##
# @brief Render the nesting guides of the rows.
#
# A guide runs down from each row with deeper rows below it to its last
# deeper row.
#
# @param[in] rows Diagram rows.
# @return SVG elements.
##
def render_guides(rows):
  elements = []
  for index, row in enumerate(rows):
    last = index
    while last + 1 < len(rows) and rows[last + 1].depth > row.depth:
      last += 1
    if last > index:
      x = MARGIN + GUTTER + row.depth * INDENT + 5
      elements.append(
        f'<line class="guide" x1="{x:g}" y1="{get_row_center_y(index) + 6:g}" '
        f'x2="{x:g}" y2="{get_row_center_y(last):g}"/>'
      )
  return elements


##
# @brief Render the arrowhead of a link.
#
# Drawn inside the row group, so the row highlights also style it.
#
# @param[in] x Horizontal position of the tip.
# @param[in] y Vertical position of the tip.
# @param[in] is_down Whether the link goes down to its target.
# @return SVG element.
##
def render_arrow(x, y, is_down):
  base = y - ARROW_SIZE if is_down else y + ARROW_SIZE
  return (
    f'<polygon class="arrow" points="{x - ARROW_SIZE / 2:g},{base:g} '
    f'{x + ARROW_SIZE / 2:g},{base:g} {x:g},{y:g}"/>'
  )


##
# @brief Render the leading shape of a row.
#
# @param[in] shape Shape name: initial, choice or final.
# @param[in] x Left position of the shape area.
# @param[in] y Vertical center of the row.
# @return SVG element.
##
def render_shape(shape, x, y):
  cx = x + 5
  if shape == "initial":
    return f'<circle class="shape" cx="{cx:g}" cy="{y:g}" r="4"/>'
  if shape == "choice":
    return (
      f'<polygon class="shape" points="{cx:g},{y - 5:g} {cx + 5:g},{y:g} '
      f'{cx:g},{y + 5:g} {cx - 5:g},{y:g}"/>'
    )
  return (
    f'<circle class="shape-final" cx="{cx:g}" cy="{y:g}" r="5"/>'
    f'<circle class="shape" cx="{cx:g}" cy="{y:g}" r="2.5"/>'
  )


##
# @brief Render the text of a row.
#
# The text length is fixed to the computed width, so rails and links never
# overlap the text whatever the font.
#
# @param[in] row Diagram row.
# @param[in] x Left position of the text.
# @param[in] y Vertical center of the row.
# @return SVG element.
##
def render_text(row, x, y):
  spans = []
  for segment in row.segments:
    attributes = f'class="{segment.style}"'
    if segment.id is not None:
      attributes += f" id={quoteattr(segment.id)}"
    if segment.link is not None:
      attributes += f" data-diagram={quoteattr(segment.link)}"
    spans.append(f"<tspan {attributes}>{escape(segment.text)}</tspan>")
  length = len(row.get_text()) * CHAR_WIDTH
  return (
    f'<text x="{x:g}" y="{y + 4:g}" textLength="{length:g}" '
    f'lengthAdjust="spacing">{"".join(spans)}</text>'
  )


##
# @brief Parse command-line arguments.
#
# @return Parsed arguments.
##
def parse_arguments():
  parser = argparse.ArgumentParser(
    description="Render the diagrams of an EDF Model project as SVG files."
  )
  parser.add_argument("-i", required=True, help="Path to the project file.")
  parser.add_argument("-o", required=True, help="Path to the output directory.")
  return parser.parse_args()


##
# @brief Render the diagrams of the project given on the command line.
#
# @return Process exit code.
##
def main():
  arguments = parse_arguments()
  try:
    project = load_project(arguments.i)
  except ModelError as error:
    print(f"❌ Error: {error}", file=sys.stderr)
    return 1

  output_path = Path(arguments.o)
  output_path.mkdir(parents=True, exist_ok=True)
  for diagram in build_diagrams(project):
    file_name = f"{diagram.id.replace('/', '.')}.svg"
    (output_path / file_name).write_text(render_svg(diagram), encoding="utf-8")
  return 0


# ==============================================================================
# SCRIPT ENTRY POINT
# ==============================================================================

if __name__ == "__main__":
  sys.exit(main())
