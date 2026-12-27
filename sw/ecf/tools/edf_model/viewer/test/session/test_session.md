# Session test overview
Verifies that the viewer session and server drive the elevator executable.

# Use case
A floor request is sent with a breakpoint on a user function call inside nested activities, and the session is inspected, resumed and reset. The server is queried over HTTP.

# Verification scope
- Breakpoints stop execution and can be disabled, removed and reordered.
- The log is grouped by trace with the events sent, and its entries locate their rows.
- Highlights show the active states, frames, current step and trace, with only the taken guard branches and the called activities.
- Reset restarts the execution and keeps the breakpoints.
- The server serves the page, also with idle connections open, and runs session commands.
