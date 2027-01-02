add_library(elevator STATIC src/elevator.c src/elevator_activities.c)
target_include_directories(elevator PUBLIC inc)
target_link_libraries(
  elevator
  PUBLIC elevator_events
  PRIVATE elevator_trace eaf emf
)
