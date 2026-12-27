add_library(elevator_events STATIC src/events.c)
target_include_directories(elevator_events PUBLIC inc)
target_link_libraries(elevator_events PUBLIC edf)
