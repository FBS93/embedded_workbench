add_library(ping_pong_events STATIC src/events.c)
target_include_directories(ping_pong_events PUBLIC inc)
target_link_libraries(ping_pong_events PUBLIC edf)
