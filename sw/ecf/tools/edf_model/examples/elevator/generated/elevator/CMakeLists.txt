add_library(
  elevator
  STATIC
  src/elevator.c
  src/elevator_activities.c
  src/elevator_functions.c
)
target_include_directories(elevator PUBLIC inc)
target_link_libraries(elevator PUBLIC elevator_events PRIVATE eaf emf)
