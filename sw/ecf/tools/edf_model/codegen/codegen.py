#!/usr/bin/env python3

# ==============================================================================
# @brief EDF C code generator for EDF Model projects.
#
# Generates, from a validated project, the event module of the project, the
# active object, activities and user function modules of each HSM and the
# main module. Generated files are formatted with the workspace
# clang-format configuration.
#
# Usage:
#   python3 -m sw.ecf.tools.edf_model.codegen.codegen -i <project_path>
#     [-o <output_path>] [-c]
#
# Parameters:
#   -i Path to the project YAML file.
#   -o Optional path to the output directory, overriding the project output.
#   -c Optional flag to check that the generated files are up to date, without
#      writing them.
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
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

# ------------------------------------------------------------------------------
# External library imports
# ------------------------------------------------------------------------------
import jinja2

# ------------------------------------------------------------------------------
# Project-specific imports
# ------------------------------------------------------------------------------
from sw.ecf.tools.edf_model.codegen import naming
from sw.ecf.tools.edf_model.model.model_loader import ModelError
from sw.ecf.tools.edf_model.model.model_loader import load_project
from sw.ecf.tools.edf_model.model.model_types import ActionNode
from sw.ecf.tools.edf_model.model.model_types import ActivityRef
from sw.ecf.tools.edf_model.model.model_types import DecisionNode
from sw.ecf.tools.edf_model.model.model_types import FunctionRef

# ==============================================================================
# CONSTANTS
# ==============================================================================

##
# @brief Directory containing the code templates.
##
TEMPLATE_DIR = Path(__file__).parent / "templates"

##
# @brief Workspace clang-format configuration file.
##
CLANG_FORMAT_CONFIG = Path(__file__).parents[5] / ".clang-format"

##
# @brief Matches a type with trailing array dimensions, such as @c int[4].
##
ARRAY_TYPE_PATTERN = re.compile(
  r"^(?P<base>[^\[]+?)\s*(?P<dims>(\[[^\]]*\])+)$"
)

##
# @brief Superstate handler of the top-level states.
##
TOP_STATE_HANDLER = "&EDF_hsm_top"

# ==============================================================================
# CLASSES
# ==============================================================================


##
# @brief Error raised when code cannot be generated.
##
class CodegenError(Exception):
  pass


# ==============================================================================
# FUNCTIONS
# ==============================================================================


##
# @brief Render the code of a project.
#
# The main module goes to the root of the output directory, and the event
# module and the modules of each HSM to their own directory, with headers in
# @c inc and sources in @c src.
#
# @param[in] project Validated project.
# @return Formatted file texts by path relative to the output directory.
##
def render(project):
  environment = jinja2.Environment(
    loader=jinja2.FileSystemLoader(TEMPLATE_DIR),
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
    undefined=jinja2.StrictUndefined,
  )

  files = {}

  events_context = build_events_context(project)
  add_module(
    files,
    environment,
    naming.EVENTS_MODULE,
    events_context["events_module"],
    f"Events of the {project.id} project.",
    (("h", "events.h.j2"), ("c", "events.c.j2")),
    events_context,
  )

  for hsm in project.hsms:
    context = build_hsm_context(project, hsm)
    directory = hsm.id
    add_module(
      files,
      environment,
      directory,
      context["ao_module"],
      f"{hsm.id} active object.",
      (("h", "active_object.h.j2"), ("c", "active_object.c.j2")),
      context,
    )
    if context["activities_module"]:
      add_module(
        files,
        environment,
        directory,
        context["activities_module"],
        f"Activities of the {hsm.id} active object.",
        (("h", "activities.h.j2"), ("c", "activities.c.j2")),
        context,
      )
    if context["functions_module"]:
      add_module(
        files,
        environment,
        directory,
        context["functions_module"],
        f"User functions of the {hsm.id} active object.",
        (("h", "functions.h.j2"),),
        context,
      )

  add_file(
    files,
    environment,
    ".",
    naming.MAIN_FILE,
    "main.c.j2",
    {
      **build_main_context(project, events_context),
      "brief": f"Main module of the {project.id} project.",
    },
  )

  return {
    relative_path: format_code(text, relative_path.name)
    for relative_path, text in files.items()
  }


##
# @brief Get the generated files that are missing or differ from their
# rendered text.
#
# @param[in] files Rendered file texts by relative path.
# @param[in] output_path Output directory.
# @return Paths of the outdated files.
##
def get_outdated_files(files, output_path):
  paths = []
  for relative_path, text in files.items():
    path = Path(output_path) / relative_path
    if not path.exists() or path.read_text(encoding="utf-8") != text:
      paths.append(path)
  return paths


##
# @brief Write the outdated generated files.
#
# Unchanged files are not rewritten, so builds do not recompile them, and other
# files of the output directory are kept.
#
# @param[in] files Rendered file texts by relative path.
# @param[in] output_path Output directory.
##
def write_files(files, output_path):
  for path in get_outdated_files(files, output_path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(files[path.relative_to(output_path)], encoding="utf-8")


##
# @brief Render a template into a generated file.
#
# @param[in,out] files Generated file texts by relative path, updated with the
# rendered file.
# @param[in] environment Jinja environment.
# @param[in] directory Relative directory of the file.
# @param[in] file_name File name, unique among the generated files.
# @param[in] template_name Template file name.
# @param[in] context Template context.
##
def add_file(files, environment, directory, file_name, template_name, context):
  # Generated files include each other by file name, so names are unique across
  # directories.
  if any(path.name == file_name for path in files):
    raise CodegenError(f"generated file name collision: {file_name}")
  files[Path(directory) / file_name] = environment.get_template(
    template_name
  ).render(context)


##
# @brief Render the files of a module.
#
# @param[in,out] files Generated file texts by relative path, updated with the
# module files.
# @param[in] environment Jinja environment.
# @param[in] directory Relative directory of the module, holding its headers in
# @c inc and its sources in @c src.
# @param[in] module Module name.
# @param[in] brief Brief description of the module.
# @param[in] templates (extension, template name) pairs of the module files.
# @param[in] context Template context.
##
def add_module(
  files, environment, directory, module, brief, templates, context
):
  for extension, template_name in templates:
    subdirectory = naming.INC_DIR if extension == "h" else naming.SRC_DIR
    add_file(
      files,
      environment,
      Path(directory) / subdirectory,
      f"{module}.{extension}",
      template_name,
      {
        **context,
        "module": module,
        "guard": build_guard(module),
        "brief": brief,
      },
    )


##
# @brief Format C code with the workspace clang-format configuration.
#
# @param[in] text C code.
# @param[in] file_name File name, used to select the language.
# @return Formatted C code.
##
def format_code(text, file_name):
  clang_format = shutil.which("clang-format")
  if clang_format is None:
    raise CodegenError("clang-format not found")

  result = subprocess.run(
    [
      clang_format,
      f"--style=file:{CLANG_FORMAT_CONFIG}",
      f"--assume-filename={file_name}",
    ],
    input=text,
    capture_output=True,
    text=True,
    check=False,
  )
  if result.returncode != 0:
    raise CodegenError(f"clang-format failed on {file_name}: {result.stderr}")
  return result.stdout


##
# @brief Build a C declaration of a named element with a verbatim type.
#
# @param[in] type_text Type text, possibly with array dimensions.
# @param[in] name Element name.
# @return C declaration without trailing semicolon.
##
def build_declaration(type_text, name):
  match = ARRAY_TYPE_PATTERN.match(type_text.strip())
  if match is None:
    return f"{type_text.strip()} {name}"
  return f"{match['base']} {name}{match['dims']}"


##
# @brief Build the header guard of a module.
#
# @param[in] module Module name.
# @return Header guard macro.
##
def build_guard(module):
  return f"{naming.to_upper(module)}_H"


##
# @brief Build the template context of the project event module.
#
# @param[in] project Validated project.
# @return Template context.
##
def build_events_context(project):
  return {
    "source": project.path.name,
    "events_module": naming.EVENTS_MODULE,
    "project_id": project.id,
    "includes": project.includes,
    "signal_type": naming.get_signal_type(),
    "last_signal": naming.get_last_signal(),
    "events": [
      {
        "id": event.id,
        "signal": naming.get_signal(event.id),
        "type": naming.get_event_type(event.id),
        "instance": naming.get_event_instance(event.id),
        "parameters": [
          {
            "name": parameter.name,
            "declaration": build_declaration(parameter.type, parameter.name),
          }
          for parameter in event.parameters
        ],
      }
      for event in project.events
    ],
  }


##
# @brief Build the template context of the main module.
#
# @param[in] project Validated project.
# @param[in] events_context Template context of the event module.
# @return Template context.
##
def build_main_context(project, events_context):
  return {
    "source": project.path.name,
    "project_id": project.id,
    "events_module": events_context["events_module"],
    "last_signal": events_context["last_signal"],
    "event_pool_size": project.event_pool_size,
    "mutable_events": [
      event for event in events_context["events"] if event["parameters"]
    ],
    "hsms": [
      {
        "id": hsm.id,
        "module": naming.get_active_object_module(hsm.id),
        "type": naming.get_active_object_type(hsm.id),
        "init_function": naming.get_init_function(hsm.id),
        "instance": naming.get_active_object_instance(hsm.id),
        "queue_storage": naming.get_queue_storage(hsm.id),
        "queue_length_macro": naming.get_queue_length_macro(hsm.id),
        "queue_length": hsm.queue_length,
        "priority": hsm.priority,
      }
      for hsm in project.hsms
    ],
  }


##
# @brief Build the C call of a function or activity.
#
# @param[in] hsm HSM owning the callable.
# @param[in] call Function or activity reference.
# @return C call expression.
##
def build_call(hsm, call):
  if isinstance(call, FunctionRef):
    function = naming.get_user_function(hsm.id, call.id)
  else:
    function = naming.get_activity_function(hsm.id, call.id)
  return f"{function}({naming.ACTIVE_OBJECT_ARGUMENT}, {naming.EVENT_ARGUMENT})"


##
# @brief Build the C statement setting the return value of a state handler.
#
# @param[in] value EDF HSM return macro call.
# @return C statement.
##
def build_state_return(value):
  return f"{naming.STATE_RETURN_VARIABLE} = {value};"


##
# @brief Build the C statements of a transition branch.
#
# @param[in] hsm HSM owning the branch.
# @param[in] branch Transition branch.
# @return C statements.
##
def build_branch_body(hsm, branch):
  lines = [f"{build_call(hsm, action)};" for action in branch.actions]
  if branch.target is None:
    lines.append(build_state_return("EDF_HSM_RET_HANDLED()"))
  else:
    target = naming.get_state_handler(branch.target)
    lines.append(build_state_return(f"EDF_HSM_RET_TRAN({target})"))
  return "\n".join(lines)


##
# @brief Build the switch case of a state handler that runs actions.
#
# @param[in] hsm HSM owning the state.
# @param[in] signal Signal of the case.
# @param[in] actions Calls run by the case.
# @param[in] final_statement Statement after the actions.
# @return Case as a (signal, body) dictionary.
##
def build_action_case(hsm, signal, actions, final_statement):
  lines = [f"{build_call(hsm, action)};" for action in actions]
  lines.append(final_statement)
  return {"signal": signal, "body": "\n".join(lines)}


##
# @brief Build the switch cases of a state handler.
#
# @param[in] hsm HSM owning the state.
# @param[in] state State.
# @param[in] parent_handler Superstate handler expression.
# @return Cases as (signal, body) dictionaries.
##
def build_state_cases(hsm, state, parent_handler):
  cases = []

  if state.on_entry:
    cases.append(
      build_action_case(
        hsm,
        "EDF_HSM_ENTRY_SIGNAL",
        state.on_entry,
        build_state_return("EDF_HSM_RET_HANDLED()"),
      )
    )
  if state.on_exit:
    cases.append(
      build_action_case(
        hsm,
        "EDF_HSM_EXIT_SIGNAL",
        state.on_exit,
        build_state_return("EDF_HSM_RET_HANDLED()"),
      )
    )
  if state.initial is not None:
    target = naming.get_state_handler(state.initial.target)
    cases.append(
      build_action_case(
        hsm,
        "EDF_HSM_INIT_SIGNAL",
        state.initial.actions,
        build_state_return(f"EDF_HSM_RET_TRAN({target})"),
      )
    )

  for transition in state.transitions:
    signal = naming.get_signal(transition.event)
    then_body = build_branch_body(hsm, transition.then_branch)
    if transition.guard is None:
      body = then_body
    else:
      # A false guard without else returns the event to the parent state.
      if transition.else_branch is None:
        else_body = build_state_return(f"EDF_HSM_RET_SUPER({parent_handler})")
      else:
        else_body = build_branch_body(hsm, transition.else_branch)
      body = (
        f"if ({build_call(hsm, transition.guard)})\n{{\n{then_body}\n}}\n"
        f"else\n{{\n{else_body}\n}}"
      )
    cases.append({"signal": signal, "body": body})

  return cases


##
# @brief Build the C statements of an activity node.
#
# @param[in] hsm HSM owning the activity.
# @param[in] activity Activity.
# @param[in] node Action, decision or final node.
# @return C statements.
##
def build_node_body(hsm, activity, node):
  variable = naming.ACTIVITY_NODE_VARIABLE
  if isinstance(node, ActionNode):
    next_node = naming.get_activity_node(activity.id, node.next)
    return f"{build_call(hsm, node.action)};\n{variable} = {next_node};"
  if isinstance(node, DecisionNode):
    true_node = naming.get_activity_node(activity.id, node.if_true)
    false_node = naming.get_activity_node(activity.id, node.if_false)
    return (
      f"if ({build_call(hsm, node.condition)})\n{{\n"
      f"{variable} = {true_node};\n}}\nelse\n{{\n"
      f"{variable} = {false_node};\n}}"
    )
  lines = [f"{naming.ACTIVITY_RUNNING_VARIABLE} = false;"]
  if activity.is_condition:
    result = "true" if node.returns else "false"
    lines.insert(0, f"{naming.ACTIVITY_RESULT_VARIABLE} = {result};")
  return "\n".join(lines)


##
# @brief Build the template context of one HSM.
#
# @param[in] project Validated project.
# @param[in] hsm HSM.
# @return Template context.
##
def build_hsm_context(project, hsm):
  activities_module = naming.get_activities_module(hsm.id)
  functions_module = naming.get_functions_module(hsm.id)

  states = []
  for state, parent in hsm.iter_states():
    parent_handler = (
      TOP_STATE_HANDLER
      if parent is None
      else naming.get_state_handler(parent.id)
    )
    states.append(
      {
        "id": state.id,
        "handler": naming.get_state_handler(state.id),
        "parent": parent_handler,
        "cases": build_state_cases(hsm, state, parent_handler),
      }
    )

  # The active object subscribes only to the events handled by its transitions.
  used_events = {
    transition.event
    for state, _ in hsm.iter_states()
    for transition in state.transitions
  }

  activities = []
  for activity in hsm.activities:
    nodes = activity.get_flow_ordered_nodes()
    activities.append(
      {
        "id": activity.id,
        "function": naming.get_activity_function(hsm.id, activity.id),
        "is_condition": activity.is_condition,
        "return_type": "bool" if activity.is_condition else "void",
        "node_type": naming.get_activity_node_type(activity.id),
        "initial": naming.get_activity_node(activity.id, activity.initial),
        # Only action and decision nodes call callables, receiving the event.
        "uses_event": bool(activity.action_nodes or activity.decision_nodes),
        "nodes": [
          {
            "id": node.id,
            "enumerator": naming.get_activity_node(activity.id, node.id),
            "body": build_node_body(hsm, activity, node),
          }
          for node in nodes
        ],
      }
    )

  # Select the includes of the generated modules.
  state_calls = [call for call, _, _ in hsm.iter_state_callables()]
  activity_calls = [
    call
    for activity in hsm.activities
    for call, _, _ in activity.iter_callables()
  ]

  return {
    "source": hsm.path.name,
    "hsm_id": hsm.id,
    "ao_module": naming.get_active_object_module(hsm.id),
    "events_module": naming.EVENTS_MODULE,
    "activities_module": activities_module if activities else None,
    "functions_module": functions_module if hsm.functions else None,
    "includes": hsm.includes,
    "type": naming.get_active_object_type(hsm.id),
    "init_function": naming.get_init_function(hsm.id),
    "initial_handler": naming.get_initial_handler(),
    "states_use_activities": any(
      isinstance(call, ActivityRef) for call in state_calls
    ),
    "states_use_functions": any(
      isinstance(call, FunctionRef) for call in state_calls
    ),
    "activities_use_functions": any(
      isinstance(call, FunctionRef) for call in activity_calls
    ),
    # Activities ignoring the event mark it unused with EMF.
    "activities_use_emf": any(
      not activity["uses_event"] for activity in activities
    ),
    "initial": {
      "target": naming.get_state_handler(hsm.initial.target),
      "actions": [build_call(hsm, action) for action in hsm.initial.actions],
    },
    "subscriptions": [
      naming.get_signal(event.id)
      for event in project.events
      if event.id in used_events
    ],
    "variables": [
      {
        "name": variable.name,
        "declaration": build_declaration(variable.type, variable.name),
      }
      for variable in hsm.variables
    ],
    "defaults": [
      {"name": variable.name, "value": variable.default_value}
      for variable in hsm.variables
      if variable.default_value is not None
    ],
    "states": states,
    "activities": activities,
    "functions": [
      {
        "id": function.id,
        "name": naming.get_user_function(hsm.id, function.id),
        "role": "condition" if function.is_condition else "action",
        "return_type": "bool" if function.is_condition else "void",
      }
      for function in hsm.functions
    ],
  }


##
# @brief Parse command-line arguments.
#
# @return Parsed arguments.
##
def parse_arguments():
  parser = argparse.ArgumentParser(
    description="Generate EDF C code from an EDF Model project."
  )
  parser.add_argument("-i", required=True, help="Path to the project file.")
  parser.add_argument(
    "-o", help="Path to the output directory, overriding the project output."
  )
  parser.add_argument(
    "-c",
    action="store_true",
    help="Check that the generated files are up to date, without writing them.",
  )
  return parser.parse_args()


##
# @brief Generate the code of the project given on the command line.
#
# @return Process exit code.
##
def main():
  arguments = parse_arguments()
  try:
    project = load_project(arguments.i)
    files = render(project)
  except (ModelError, CodegenError) as error:
    print(f"❌ Error: {error}", file=sys.stderr)
    return 1

  output_path = Path(arguments.o or project.output)
  if not arguments.c:
    write_files(files, output_path)
    return 0

  outdated = get_outdated_files(files, output_path)
  for path in outdated:
    print(f"❌ Error: outdated generated file: {path}", file=sys.stderr)
  return 1 if outdated else 0


# ==============================================================================
# SCRIPT ENTRY POINT
# ==============================================================================

if __name__ == "__main__":
  sys.exit(main())
