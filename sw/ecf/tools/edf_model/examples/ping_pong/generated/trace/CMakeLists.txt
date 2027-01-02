add_library(ping_pong_trace STATIC src/trace.c)
target_include_directories(ping_pong_trace PUBLIC inc)
target_compile_definitions(ping_pong_trace PUBLIC EDF_MODEL_TRACE)
target_link_libraries(
  ping_pong_trace
  PUBLIC edf
  PRIVATE ping_pong_events ebf eaf emf
)
