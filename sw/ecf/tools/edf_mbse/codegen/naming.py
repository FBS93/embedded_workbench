# ==============================================================================
# @brief Naming rules from EDF MBSE model identifiers to generated C names.
#
# Single source of the generated file and symbol names, shared by the code
# generator and by any layer that locates generated symbols. Names follow the
# embedded C coding guidelines: global symbols are prefixed with their module
# name in lowerCamelCase (UPPER_CASE for enumerators), module-scope symbols use
# lowerCamelCase and struct members keep the model snake_case identifier.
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
# @brief Event module name, shared by all active objects of a project.
##
EVENTS_MODULE = "events"

##
# @brief Header directory of a module, relative to the module directory.
##
INC_DIR = "inc"

##
# @brief Source directory of a module, relative to the module directory.
##
SRC_DIR = "src"

##
# @brief Source file of the main module, at the root of the output directory.
##
MAIN_FILE = "main.c"

##
# @brief Active object argument of handlers, activities and user functions.
#
# @note The names of the generated C elements written in the templates shall
# match the argument and variable names of this module.
##
ACTIVE_OBJECT_ARGUMENT = "me"

##
# @brief Event argument of handlers, activities and user functions.
##
EVENT_ARGUMENT = "e"

##
# @brief Local variable of a state handler holding its return value.
##
STATE_RETURN_VARIABLE = "state"

##
# @brief Local variable of an activity function holding its current node.
##
ACTIVITY_NODE_VARIABLE = "node"

##
# @brief Local variable of an activity function that keeps its loop running.
##
ACTIVITY_RUNNING_VARIABLE = "running"

##
# @brief Local variable of a condition activity function holding its result.
##
ACTIVITY_RESULT_VARIABLE = "result"

# ==============================================================================
# CLASSES
# ==============================================================================

# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Convert a snake_case identifier to lowerCamelCase.
#
# @param[in] identifier snake_case identifier.
# @return lowerCamelCase name.
##
def to_lower_camel(identifier):
  first, *rest = identifier.split("_")
  return first + "".join(part.capitalize() for part in rest)


##
# @brief Convert a snake_case identifier to UPPER_CASE.
#
# @param[in] identifier snake_case identifier.
# @return UPPER_CASE name.
##
def to_upper(identifier):
  return identifier.upper()


##
# @brief Get the signal enumerator of an event.
#
# @param[in] event_id Event identifier.
# @return Signal enumerator name.
##
def get_signal(event_id):
  return f"{to_upper(EVENTS_MODULE)}_{to_upper(event_id)}_SIG"


##
# @brief Get the last signal enumerator.
#
# @return Last signal enumerator name.
##
def get_last_signal():
  return f"{to_upper(EVENTS_MODULE)}_LAST_SIG"


##
# @brief Get the signal typedef.
#
# @return Signal typedef name.
##
def get_signal_type():
  return f"{to_lower_camel(EVENTS_MODULE)}_signal_t"


##
# @brief Get the typedef of an event with parameters.
#
# @param[in] event_id Event identifier.
# @return Event typedef name.
##
def get_event_type(event_id):
  prefix = to_lower_camel(EVENTS_MODULE)
  return f"{prefix}_{to_lower_camel(event_id)}Event_t"


##
# @brief Get the immutable instance of an event without parameters.
#
# @param[in] event_id Event identifier.
# @return Event variable name.
##
def get_event_instance(event_id):
  prefix = to_lower_camel(EVENTS_MODULE)
  return f"{prefix}_{to_lower_camel(event_id)}Event"


##
# @brief Get the active object module name of an HSM.
#
# @param[in] hsm_id HSM identifier.
# @return Module name, used as base name of its files.
##
def get_active_object_module(hsm_id):
  return hsm_id


##
# @brief Get the source file of the active object module of an HSM.
#
# @param[in] hsm_id HSM identifier.
# @return File name.
##
def get_active_object_source(hsm_id):
  return f"{get_active_object_module(hsm_id)}.c"


##
# @brief Get the activities module name of an HSM.
#
# @param[in] hsm_id HSM identifier.
# @return Module name, used as base name of its files.
##
def get_activities_module(hsm_id):
  return f"{hsm_id}_activities"


##
# @brief Get the user functions module name of an HSM.
#
# @param[in] hsm_id HSM identifier.
# @return Module name, used as base name of its files.
##
def get_functions_module(hsm_id):
  return f"{hsm_id}_functions"


##
# @brief Get the active object typedef of an HSM.
#
# @param[in] hsm_id HSM identifier.
# @return Active object typedef name.
##
def get_active_object_type(hsm_id):
  return f"{to_lower_camel(hsm_id)}_t"


##
# @brief Get the active object initialization function of an HSM.
#
# @param[in] hsm_id HSM identifier.
# @return Function name.
##
def get_init_function(hsm_id):
  return f"{to_lower_camel(hsm_id)}_init"


##
# @brief Get the module-scope handler of the top-level initial transition.
#
# @return Function name.
##
def get_initial_handler():
  return "initialTransition"


##
# @brief Get the module-scope handler of a state.
#
# @param[in] state_id State identifier.
# @return Function name.
##
def get_state_handler(state_id):
  return f"{to_lower_camel(state_id)}State"


##
# @brief Get the function implementing an activity.
#
# @param[in] hsm_id HSM identifier.
# @param[in] activity_id Activity identifier.
# @return Function name.
##
def get_activity_function(hsm_id, activity_id):
  prefix = to_lower_camel(get_activities_module(hsm_id))
  return f"{prefix}_{to_lower_camel(activity_id)}"


##
# @brief Get the module-scope node typedef of an activity.
#
# @param[in] activity_id Activity identifier.
# @return Node typedef name.
##
def get_activity_node_type(activity_id):
  return f"{to_lower_camel(activity_id)}Node_t"


##
# @brief Get the module-scope enumerator of an activity node.
#
# @param[in] activity_id Activity identifier.
# @param[in] node_id Node identifier.
# @return Enumerator name.
##
def get_activity_node(activity_id, node_id):
  return f"{to_upper(activity_id)}_{to_upper(node_id)}"


##
# @brief Get the user function name of a function reference.
#
# @param[in] hsm_id HSM identifier.
# @param[in] function_id Function identifier.
# @return Function name.
##
def get_user_function(hsm_id, function_id):
  prefix = to_lower_camel(get_functions_module(hsm_id))
  return f"{prefix}_{to_lower_camel(function_id)}"


##
# @brief Get the instance of an active object, defined in the main module.
#
# @param[in] hsm_id HSM identifier.
# @return Variable name.
##
def get_active_object_instance(hsm_id):
  return to_lower_camel(hsm_id)


##
# @brief Get the event queue length macro of an active object, defined in the
# main module.
#
# @param[in] hsm_id HSM identifier.
# @return Macro name.
##
def get_queue_length_macro(hsm_id):
  return f"{to_upper(hsm_id)}_QUEUE_LENGTH"


##
# @brief Get the event queue storage of an active object, defined in the main
# module.
#
# @param[in] hsm_id HSM identifier.
# @return Variable name.
##
def get_queue_storage(hsm_id):
  return f"{to_lower_camel(hsm_id)}QueueStorage"
