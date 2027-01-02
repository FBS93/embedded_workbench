# Server test overview
Verifies that the viewer server exposes a running program to the page.

# Use case
The elevator executable runs on host while the server is queried over HTTP as the page does.

# Verification scope
- The page files, diagrams and event catalog are served.
- An event sent from the page updates the active states and the log.
- The program can be restarted.
- Invalid requests return their error.
