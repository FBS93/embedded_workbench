add_subdirectory(events)
add_subdirectory(trace)
add_subdirectory(player)
add_subdirectory(partner)

ew_add_executable(edf_model_ping_pong_executable main.c)
target_link_libraries(
  edf_model_ping_pong_executable
  PRIVATE player partner ping_pong_trace emf
)
