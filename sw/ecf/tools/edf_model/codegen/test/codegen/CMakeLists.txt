ecf_create_edf_test(
  test_codegen
  src/test_codegen.c
  LINKS test_codegen_elevator emf
)

set(
  elevator_dir
  ${CMAKE_CURRENT_SOURCE_DIR}/../../../examples/elevator/generated
)

# Checks that the code also builds without EDF_MODEL_TRACE, as in the product.
add_library(
  test_codegen_elevator
  STATIC
  ${elevator_dir}/events/src/events.c
  ${elevator_dir}/trace/src/trace.c
  ${elevator_dir}/elevator/src/elevator.c
  ${elevator_dir}/elevator/src/elevator_activities.c
)
target_include_directories(
  test_codegen_elevator
  PUBLIC
    ${elevator_dir}/events/inc
    ${elevator_dir}/trace/inc
    ${elevator_dir}/elevator/inc
)
target_link_libraries(test_codegen_elevator PUBLIC edf PRIVATE ebf eaf emf)
