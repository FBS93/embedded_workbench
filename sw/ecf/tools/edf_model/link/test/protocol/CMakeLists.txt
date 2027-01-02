add_test(
  NAME test_protocol
  COMMAND
    ${PYTHON_EXECUTABLE} -m pytest -q -p no:cacheprovider
    ${CMAKE_CURRENT_SOURCE_DIR}/test_protocol.py
)
