add_test(
  NAME test_server
  COMMAND
    ${CMAKE_COMMAND} -E env
    EDF_MODEL_ELEVATOR_EXECUTABLE=$<TARGET_FILE:edf_model_elevator_executable>
    ${PYTHON_EXECUTABLE} -m pytest -q -p no:cacheprovider
    ${CMAKE_CURRENT_SOURCE_DIR}/test_server.py
)
