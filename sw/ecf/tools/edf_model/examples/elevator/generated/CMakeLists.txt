add_subdirectory(events)
add_subdirectory(elevator)

ew_add_executable(edf_model_elevator_executable main.c)
target_link_libraries(edf_model_elevator_executable PRIVATE elevator emf)

# Unused code is kept.
target_link_options(edf_model_elevator_executable PRIVATE -Wl,--no-gc-sections)
