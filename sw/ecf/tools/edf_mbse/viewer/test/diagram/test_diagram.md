# Diagram test overview
Verifies that the elevator diagrams are built and rendered deterministically.

# Use case
The elevator example is turned into diagrams and SVG without execution.

# Verification scope
- HSM and activity rows, targets and calls match the model.
- Links with the same target share a lane and overlapping links use different lanes.
- The SVG is valid, deterministic and has unique ids for rows and calls.
