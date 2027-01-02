add_subdirectory(events)
add_subdirectory(trace)
add_subdirectory(elevator)

ew_add_executable(edf_model_elevator_executable main.c)
target_link_libraries(
  edf_model_elevator_executable
  PRIVATE elevator elevator_trace emf
)
