add_test(
  NAME test_model_loader
  COMMAND
    ${PYTHON_EXECUTABLE} -m pytest -q -p no:cacheprovider
    ${CMAKE_CURRENT_SOURCE_DIR}/test_model_loader.py
)
