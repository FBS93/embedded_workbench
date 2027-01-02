add_test(
  NAME test_link
  COMMAND
    ${CMAKE_COMMAND} -E env
    EDF_MODEL_ELEVATOR_EXECUTABLE=$<TARGET_FILE:edf_model_elevator_executable>
    EDF_MODEL_PING_PONG_EXECUTABLE=$<TARGET_FILE:edf_model_ping_pong_executable>
    ${PYTHON_EXECUTABLE} -m pytest -q -p no:cacheprovider
    ${CMAKE_CURRENT_SOURCE_DIR}/test_link.py
)
