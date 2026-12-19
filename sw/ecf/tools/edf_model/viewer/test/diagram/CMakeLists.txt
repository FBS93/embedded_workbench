add_test(
  NAME test_diagram
  COMMAND
    ${PYTHON_EXECUTABLE} -m pytest -q -p no:cacheprovider
    ${CMAKE_CURRENT_SOURCE_DIR}/test_diagram.py
)
