add_test(
  NAME test_codegen_check
  COMMAND
    ${PYTHON_EXECUTABLE} -m pytest -q -p no:cacheprovider
    ${CMAKE_CURRENT_SOURCE_DIR}/test_codegen_check.py
)
