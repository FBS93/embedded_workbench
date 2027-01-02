add_library(elevator_trace STATIC src/trace.c)
target_include_directories(elevator_trace PUBLIC inc)
target_compile_definitions(elevator_trace PUBLIC EDF_MODEL_TRACE)
target_link_libraries(
  elevator_trace
  PUBLIC edf
  PRIVATE elevator_events ebf eaf emf
)
