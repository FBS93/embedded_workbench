# Link test overview
Verifies that the link follows a running program and injects events into it.

# Use case
The elevator and ping pong executables run on host while events are injected and their logs are compared with the model. A TCP server plays the program of a target.

# Verification scope
- Injected and internal events are logged with their parameters, origin and active states before and after them, for every kind of transition and with several active objects.
- No event of a long sequence is lost.
- Unknown events and invalid parameters are rejected.
- The end of the program is reported and the link can be restarted, also while the program does not read its input.
- Program text is separated from the traces.
- A target that cannot be reset is reported.
- A target reset and the loss of its first traces are detected, and a program that is not started or was generated from another model is not followed.
