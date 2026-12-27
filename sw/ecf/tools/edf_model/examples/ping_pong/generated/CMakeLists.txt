add_subdirectory(events)
add_subdirectory(player)
add_subdirectory(partner)

ew_add_executable(edf_model_ping_pong_executable main.c)
target_link_libraries(edf_model_ping_pong_executable PRIVATE player partner emf)

# Unused code is kept.
target_link_options(edf_model_ping_pong_executable PRIVATE -Wl,--no-gc-sections)
