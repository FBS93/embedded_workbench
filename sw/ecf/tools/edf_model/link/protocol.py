# ==============================================================================
# @brief Protocol between EDF Model and the generated code.
#
# Implements the PC side of the generated trace module: the frames and the
# conversion of the event parameters. See its description in link.md.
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
import binascii
import struct
from dataclasses import dataclass

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Types of the frames sent by the program.
##
FRAME_START = 1
FRAME_PARAMETER = 2
FRAME_READY = 3
FRAME_EVENT = 4
FRAME_STATE = 5

##
# @brief Kinds of the elements of a parameter.
##
KIND_RAW = 0
KIND_BOOL = 1
KIND_SIGNED = 2
KIND_UNSIGNED = 3
KIND_FLOAT = 4

##
# @brief Byte delimiting the frames, never present inside them.
##
DELIMITER = b"\x00"

##
# @brief Maximum number of bytes of a COBS block, including its code.
##
COBS_BLOCK_SIZE = 0xFF

##
# @brief Size of the frame checksum.
##
CHECKSUM_SIZE = 2

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Memory layout of an event parameter, described by the program.
##
@dataclass(frozen=True)
class ParameterLayout:
  ##
  # @brief Kind of its elements.
  ##
  kind: int
  ##
  # @brief Size of its elements in bytes.
  ##
  element_size: int
  ##
  # @brief Offset from the start of the event parameters.
  ##
  offset: int
  ##
  # @brief Size in bytes, larger than its element size in arrays.
  ##
  size: int


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Encode a frame.
#
# @param[in] payload Frame content.
# @return Encoded frame, delimited at both ends.
##
def encode_frame(payload):
  data = payload + get_checksum(payload)
  encoded = bytearray()
  for group in data.split(DELIMITER):
    # A full block is not followed by an implicit delimiter.
    while len(group) >= COBS_BLOCK_SIZE - 1:
      encoded.append(COBS_BLOCK_SIZE)
      encoded += group[: COBS_BLOCK_SIZE - 1]
      group = group[COBS_BLOCK_SIZE - 1 :]
    encoded.append(len(group) + 1)
    encoded += group
  return DELIMITER + bytes(encoded) + DELIMITER


##
# @brief Decode a frame.
#
# @param[in] encoded Bytes between two delimiters.
# @return Frame content, or @c None if the bytes are not a frame.
##
def decode_frame(encoded):
  data = bytearray()
  position = 0
  while position < len(encoded):
    code = encoded[position]
    block = encoded[position + 1 : position + code]
    if len(block) != code - 1:
      return None
    data += block
    position += code
    if code < COBS_BLOCK_SIZE and position < len(encoded):
      data += DELIMITER

  payload = bytes(data[:-CHECKSUM_SIZE])
  if not payload or data[-CHECKSUM_SIZE:] != get_checksum(payload):
    return None
  return payload


##
# @brief Get the checksum of a frame.
#
# @param[in] payload Frame content.
# @return Checksum bytes.
##
def get_checksum(payload):
  return struct.pack("<H", binascii.crc_hqx(payload, 0))


##
# @brief Encode the parameters of an event.
#
# @param[in] layouts Layout of each parameter by name.
# @param[in] values Value of each parameter by name.
# @return Parameter bytes. Raises @c ValueError if a value is not valid.
##
def encode_parameters(layouts, values):
  if set(values) != set(layouts):
    raise ValueError(f"expected parameters: {', '.join(layouts) or 'none'}")

  size = max((item.offset + item.size for item in layouts.values()), default=0)
  data = bytearray(size)
  for name, layout in layouts.items():
    try:
      encoded = encode_value(layout, values[name])
    except (OverflowError, TypeError, ValueError) as error:
      raise ValueError(f"invalid value of {name}: {error}") from error
    data[layout.offset : layout.offset + layout.size] = encoded
  return bytes(data)


##
# @brief Decode the parameters of an event.
#
# @param[in] layouts Layout of each parameter by name.
# @param[in] data Parameter bytes.
# @return Value of each parameter by name.
##
def decode_parameters(layouts, data):
  return {
    name: decode_value(
      layout, data[layout.offset : layout.offset + layout.size]
    )
    for name, layout in layouts.items()
  }


##
# @brief Encode the value of a parameter.
#
# @param[in] layout Parameter layout.
# @param[in] value Value, or its text. The elements of an array are given as a
# list, or as a text separated by commas, and raw bytes as a hexadecimal text.
# @return Value bytes.
##
def encode_value(layout, value):
  if layout.kind == KIND_RAW:
    data = bytes.fromhex(value)
    if len(data) != layout.size:
      raise ValueError(f"expected {layout.size} hexadecimal bytes")
    return data

  count = layout.size // layout.element_size
  if count == 1:
    return encode_element(layout, value)
  elements = value.split(",") if isinstance(value, str) else value
  if len(elements) != count:
    raise ValueError(f"expected {count} elements")
  return b"".join(encode_element(layout, element) for element in elements)


##
# @brief Encode an element of a parameter.
#
# @param[in] layout Parameter layout.
# @param[in] value Value, or its text.
# @return Element bytes.
##
def encode_element(layout, value):
  text = str(value).strip()
  if layout.kind == KIND_BOOL:
    if text.lower() not in ("false", "true"):
      raise ValueError(f"'{text}' is not a boolean")
    return int(text.lower() == "true").to_bytes(layout.element_size, "little")
  if layout.kind == KIND_FLOAT:
    return struct.pack(get_float_format(layout), float(text))
  return int(text, 0).to_bytes(
    layout.element_size, "little", signed=layout.kind == KIND_SIGNED
  )


##
# @brief Decode the value of a parameter.
#
# @param[in] layout Parameter layout.
# @param[in] data Value bytes.
# @return Value, as accepted by @ref encode_value.
##
def decode_value(layout, data):
  if layout.kind == KIND_RAW:
    return data.hex(" ")

  elements = [
    decode_element(layout, data[index : index + layout.element_size])
    for index in range(0, layout.size, layout.element_size)
  ]
  return elements[0] if len(elements) == 1 else elements


##
# @brief Decode an element of a parameter.
#
# @param[in] layout Parameter layout.
# @param[in] data Element bytes.
# @return Value.
##
def decode_element(layout, data):
  if layout.kind == KIND_BOOL:
    return any(data)
  if layout.kind == KIND_FLOAT:
    return struct.unpack(get_float_format(layout), data)[0]
  return int.from_bytes(data, "little", signed=layout.kind == KIND_SIGNED)


##
# @brief Get the format of a floating point element.
#
# @param[in] layout Parameter layout.
# @return Format of the struct module.
##
def get_float_format(layout):
  return "<f" if layout.element_size == struct.calcsize("<f") else "<d"
