# Diagram test overview
Verifies that the elevator diagram is built and rendered deterministically.

# Use case
The elevator example is turned into a diagram and SVG without execution.

# Verification scope
- Rows, targets and called activities match the model.
- Links with the same target share a lane and overlapping links use different lanes.
- The SVG is valid, deterministic and has one id per row.
