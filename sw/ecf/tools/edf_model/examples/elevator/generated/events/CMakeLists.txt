add_library(events STATIC src/events.c)
target_include_directories(events PUBLIC inc)
target_link_libraries(events PUBLIC edf)
