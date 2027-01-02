# Protocol test overview
Verifies the frames and the conversion of event parameters.

# Use case
Frames and parameter values are encoded and decoded without a program.

# Verification scope
- Frames of any length and content are recovered, and program text and corrupted frames are rejected.
- Each kind of value is converted in both directions, also from its text, and the values that do not fit are rejected.
- Parameters are placed at their offsets.
