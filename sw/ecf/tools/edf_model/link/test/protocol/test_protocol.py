# ==============================================================================
# @brief Tests of the protocol of EDF Model.
#
# @copyright
# Copyright (c) 2026 FBS93.
# See the LICENSE file of this project for license details.
# This notice shall be retained in all copies or substantial portions
# of the software.
#
# @warning
# This software is provided "as is", without any express or implied warranty.
# The user assumes all responsibility for its use and any consequences.
# ==============================================================================

# ==============================================================================
# IMPORTS
# ==============================================================================

# ------------------------------------------------------------------------------
# Standard library imports
# ------------------------------------------------------------------------------
import struct

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import pytest

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.link import protocol
from sw.ecf.tools.edf_model.link.protocol import ParameterLayout

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Layouts with a value and its bytes.
##
VALUE_CASES = (
  (ParameterLayout(protocol.KIND_BOOL, 1, 0, 1), True, b"\x01"),
  (ParameterLayout(protocol.KIND_UNSIGNED, 1, 0, 1), 255, b"\xff"),
  (ParameterLayout(protocol.KIND_SIGNED, 2, 0, 2), -2, b"\xfe\xff"),
  (
    ParameterLayout(protocol.KIND_UNSIGNED, 8, 0, 8),
    2**64 - 1,
    b"\xff" * 8,
  ),
  (ParameterLayout(protocol.KIND_FLOAT, 4, 0, 4), 0.5, struct.pack("<f", 0.5)),
  (ParameterLayout(protocol.KIND_FLOAT, 8, 0, 8), 0.1, struct.pack("<d", 0.1)),
  (
    ParameterLayout(protocol.KIND_UNSIGNED, 2, 0, 6),
    [1, 2, 3],
    b"\x01\x00\x02\x00\x03\x00",
  ),
  (ParameterLayout(protocol.KIND_RAW, 3, 0, 3), "0a 00 ff", b"\x0a\x00\xff"),
)

##
# @brief Layouts with a value that does not fit them.
##
INVALID_VALUE_CASES = (
  (ParameterLayout(protocol.KIND_BOOL, 1, 0, 1), 2),
  (ParameterLayout(protocol.KIND_UNSIGNED, 1, 0, 1), 256),
  (ParameterLayout(protocol.KIND_UNSIGNED, 1, 0, 1), -1),
  (ParameterLayout(protocol.KIND_SIGNED, 1, 0, 1), "text"),
  (ParameterLayout(protocol.KIND_UNSIGNED, 1, 0, 2), [1]),
  (ParameterLayout(protocol.KIND_UNSIGNED, 1, 0, 2), 1),
  (ParameterLayout(protocol.KIND_FLOAT, 4, 0, 4), 1e300),
  (ParameterLayout(protocol.KIND_RAW, 2, 0, 2), "0a"),
)

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Verify frames of any length and content are decoded.
#
# @param[in] payload Frame content.
##
@pytest.mark.parametrize(
  "payload",
  [b"\x00", b"\x01\x00\x00", bytes(range(256)) * 3]
  + [b"\x01" * length for length in range(250, 258)],
  ids=len,
)
def test_frame(payload):
  encoded = protocol.encode_frame(payload)

  assert encoded[:1] == encoded[-1:] == protocol.DELIMITER
  assert protocol.DELIMITER not in encoded[1:-1]
  assert protocol.decode_frame(encoded[1:-1]) == payload


##
# @brief Verify program text and corrupted frames are not decoded.
##
def test_invalid_frame():
  encoded = protocol.encode_frame(b"\x04\x00\x01")[1:-1]

  assert protocol.decode_frame(b"") is None
  assert protocol.decode_frame(b"program text\n") is None
  assert protocol.decode_frame(encoded[:-1]) is None
  assert protocol.decode_frame(encoded[:-1] + b"\x7f") is None


##
# @brief Verify each kind of value is converted, also from its text.
#
# @param[in] layout Parameter layout.
# @param[in] value Value.
# @param[in] data Value bytes.
##
@pytest.mark.parametrize(("layout", "value", "data"), VALUE_CASES)
def test_value(layout, value, data):
  assert protocol.encode_value(layout, value) == data
  assert protocol.decode_value(layout, data) == value

  text = str(value).strip("[]")
  assert protocol.encode_value(layout, text) == data


##
# @brief Verify the values that do not fit a parameter are rejected.
#
# @param[in] layout Parameter layout.
# @param[in] value Value.
##
@pytest.mark.parametrize(("layout", "value"), INVALID_VALUE_CASES)
def test_invalid_value(layout, value):
  with pytest.raises(ValueError, match="invalid value of item"):
    protocol.encode_parameters({"item": layout}, {"item": value})


##
# @brief Verify the parameters are placed at their offsets.
##
def test_parameters():
  layouts = {
    "first": ParameterLayout(protocol.KIND_UNSIGNED, 1, 0, 1),
    "second": ParameterLayout(protocol.KIND_UNSIGNED, 2, 2, 2),
  }
  values = {"first": 1, "second": 2}

  data = protocol.encode_parameters(layouts, values)
  assert data == b"\x01\x00\x02\x00"
  assert protocol.decode_parameters(layouts, data) == values

  with pytest.raises(ValueError, match="expected parameters: first, second"):
    protocol.encode_parameters(layouts, {"first": 1})
