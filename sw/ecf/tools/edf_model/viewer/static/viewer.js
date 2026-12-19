/*******************************************************************************
 * @brief Browser logic of the EDF Model viewer.
 *
 * Shows the diagrams in panels and the session state in the sidebar. The page
 * holds no model semantics: the server sends the diagrams and the identifiers
 * to highlight, and the page applies them as CSS classes.
 *
 * @copyright
 * Copyright (c) 2026 FBS93.
 * See the LICENSE file of this project for license details.
 * This notice shall be retained in all copies or substantial portions
 * of the software.
 *
 * @warning
 * This software is provided "as is", without any express or implied warranty.
 * The user assumes all responsibility for its use and any consequences.
 ******************************************************************************/

/* -----------------------------------------------------------------------------
 * State
 * -------------------------------------------------------------------------- */

/** Diagrams by identifier, in project order. */
const diagrams = new Map();

/** Event catalog, with the parameters of each event. */
let events = [];

/** Panel elements by diagram identifier, in opening order. */
const panels = new Map();

/** Last session state received from the server. */
let session = null;

/** Diagram row under the pointer, or null. */
let hoveredRow = null;

/** Diagram scale, or null to fit the diagrams to the panels width. */
let zoom = null;

/** Diagram scale limits and step factor. */
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 4;
const ZOOM_STEP = 1.25;

/** CSS classes set by the highlights, removed before applying new ones. */
const HIGHLIGHT_CLASSES = [
  "active", "current", "frame", "traced", "dimmed", "breakpoint",
  "has-breakpoint", "has-disabled-breakpoint",
];

/* -----------------------------------------------------------------------------
 * Server requests
 * -------------------------------------------------------------------------- */

/**
 * Request the server and show its error, if any.
 *
 * @param {string} path Request path.
 * @param {object} [body] JSON body of a command; a GET request without it.
 * @return {Promise<object|null>} Response data, or null on error.
 */
async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let error = "";
  let data = null;
  try {
    const response = await fetch(path, options);
    data = await response.json();
    if (!response.ok) {
      error = data.error;
      data = null;
    }
  } catch (failure) {
    error = `${path}: ${failure.message}`;
  }
  document.getElementById("error").textContent = error;
  return data;
}

/**
 * Run a session command and show the new state.
 *
 * @param {string} command Command name.
 * @param {object} [args] Command arguments.
 */
async function run(command, args = {}) {
  const state = await request(`/api/${command}`, args);
  if (state !== null) {
    showSession(state);
  }
}

/* -----------------------------------------------------------------------------
 * Helpers
 * -------------------------------------------------------------------------- */

/**
 * Create an element.
 *
 * @param {string} tag Tag name.
 * @param {object} [properties] Element properties.
 * @param {Array<Node|string>} [children] Child nodes or texts.
 * @return {HTMLElement} Element.
 */
function element(tag, properties = {}, children = []) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

/**
 * Parse a value typed by the user: JSON if valid, otherwise the text.
 *
 * @param {string} text Typed text.
 * @return {*} Value.
 */
function parseValue(text) {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

/**
 * Create a selector of a boolean value.
 *
 * @param {object} properties Select properties.
 * @return {HTMLElement} Select with the C boolean values.
 */
function booleanSelect(properties) {
  const options = ["false", "true"].map((text) =>
    element("option", { textContent: text }));
  const select = element("select", {}, options);
  return Object.assign(select, properties);
}

/**
 * Get the diagram containing an element identifier.
 *
 * @param {string} id Element identifier.
 * @return {string|undefined} Diagram identifier.
 */
function getDiagramOf(id) {
  let found;
  for (const diagramId of diagrams.keys()) {
    if (id.startsWith(`${diagramId}/`) &&
        (found === undefined || diagramId.length > found.length)) {
      found = diagramId;
    }
  }
  return found;
}

/* -----------------------------------------------------------------------------
 * Diagrams
 * -------------------------------------------------------------------------- */

/** Show the diagram list. */
function showDiagramList() {
  const list = document.getElementById("diagram-list");
  list.replaceChildren(...[...diagrams.values()].map((diagram) => element(
    "button",
    {
      className: `${diagram.kind}${panels.has(diagram.id) ? " open" : ""}`,
      textContent: diagram.title,
      onclick: () => panels.has(diagram.id) ?
        closeDiagram(diagram.id) : openDiagram(diagram.id),
    },
  )));
}

/**
 * Open the panel of a diagram.
 *
 * @param {string} diagramId Diagram identifier.
 */
function openDiagram(diagramId) {
  if (panels.has(diagramId)) {
    return;
  }
  const diagram = diagrams.get(diagramId);
  const body = element("div", { className: "panel-body", innerHTML: diagram.svg });
  body.addEventListener("click", onDiagramClick);
  body.addEventListener("dblclick", onDiagramDoubleClick);
  body.addEventListener("mouseover", onDiagramHover);
  body.addEventListener("mouseleave", onDiagramHover);
  const panel = element("div", { className: "panel" }, [
    element("header", {}, [
      element("span", {
        textContent: diagram.title,
        title: "Click: breakpoint. Double-click an activity call: open it.",
      }),
      element("button", { textContent: "✕", onclick: () => closeDiagram(diagramId) }),
    ]),
    body,
  ]);
  panels.set(diagramId, panel);
  document.getElementById("panels").append(panel);
  showDiagramList();
  showZoom();
  showHighlights();
}

/**
 * Size the diagrams by the zoom.
 *
 * Fitting shares the width between panels in proportion to their diagrams,
 * never above their natural size.
 */
function showZoom() {
  for (const panel of panels.values()) {
    const svg = panel.querySelector("svg");
    const width = svg.viewBox.baseVal.width;
    svg.style.width = zoom === null ? "100%" : `${width * zoom}px`;
    panel.style.flex = zoom === null ? `${width} 1 0` : "0 0 auto";
    panel.style.maxWidth = zoom === null ? `${width + 2}px` : "";
  }
  document.getElementById("zoom-fit").classList.toggle("selected", zoom === null);
}

/**
 * Scale the diagrams from their smallest shown scale.
 *
 * @param {number} factor Scale factor.
 */
function zoomBy(factor) {
  const scales = [...panels.values()].map((panel) => {
    const svg = panel.querySelector("svg");
    return svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
  });
  const scale = (zoom ?? Math.min(1, ...scales)) * factor;
  zoom = Math.min(Math.max(scale, ZOOM_MIN), ZOOM_MAX);
  showZoom();
}

/**
 * Close the panel of a diagram.
 *
 * @param {string} diagramId Diagram identifier.
 */
function closeDiagram(diagramId) {
  panels.get(diagramId).remove();
  panels.delete(diagramId);
  showDiagramList();
}

/**
 * Toggle the breakpoint of the clicked call or row.
 *
 * @param {MouseEvent} event Click event.
 */
function onDiagramClick(event) {
  const target = event.target.closest(".call[id], .row.target");
  if (target !== null) {
    run("toggle_breakpoint", { id: target.id });
  }
}

/**
 * Open the diagram of the double-clicked activity call.
 *
 * @param {MouseEvent} event Double-click event.
 */
function onDiagramDoubleClick(event) {
  const call = event.target.closest("[data-diagram]");
  if (call !== null) {
    openDiagram(call.dataset.diagram);
  }
}

/**
 * Highlight the links of the row under the pointer, outgoing and incoming,
 * with their targets.
 *
 * @param {MouseEvent} event Mouse event.
 */
function onDiagramHover(event) {
  const row = event.target.closest?.(".row") ?? null;
  if (row === hoveredRow) {
    return;
  }
  for (const node of document.querySelectorAll(".hover-link, .hover-target")) {
    node.classList.remove("hover-link", "hover-target");
  }
  hoveredRow = row;
  if (row === null) {
    return;
  }
  const sources = document.querySelectorAll(`[data-target="${row.id}"]`);
  for (const source of [row, ...sources].filter((node) => node.dataset.target)) {
    source.classList.add("hover-link");
    document.getElementById(source.dataset.target)?.classList.add("hover-target");
  }
}

/**
 * Add a CSS class to the diagram elements of some identifiers.
 *
 * @param {Iterable<string>} ids Element identifiers.
 * @param {string} className CSS class.
 */
function addClass(ids, className) {
  for (const id of ids) {
    document.getElementById(id)?.classList.add(className);
  }
}

/**
 * Dim the rows of the open diagrams that are not related, in the diagrams
 * holding related rows. A row is related if it or one of its calls is.
 *
 * @param {Array<string>} ids Related element identifiers.
 * @param {string} [kind] Diagram kind to dim, or all kinds.
 */
function dimUnrelated(ids, kind) {
  const related = new Set(ids);
  const isRelated = (row) => related.has(row.id) ||
    [...row.querySelectorAll("[id]")].some((node) => related.has(node.id));
  for (const [diagramId, panel] of panels) {
    if (kind !== undefined && diagrams.get(diagramId).kind !== kind) {
      continue;
    }
    const rows = [...panel.querySelectorAll(".row")];
    const unrelated = rows.filter((row) => !isRelated(row));
    if (unrelated.length < rows.length) {
      for (const row of unrelated) {
        row.classList.add("dimmed");
      }
    }
  }
}

/** Apply the session highlights, breakpoints and view mode. */
function showHighlights() {
  if (session === null) {
    return;
  }
  for (const className of HIGHLIGHT_CLASSES) {
    for (const node of document.querySelectorAll(`#panels .${className}`)) {
      node.classList.remove(className);
    }
  }

  const highlights = session.highlights;
  addClass(highlights.active, "active");
  addClass(highlights.frames, "frame");
  addClass(highlights.current, "current");
  addClass(highlights.trace, "traced");

  for (const breakpoint of session.breakpoints) {
    const node = document.getElementById(breakpoint.id);
    node?.classList.add("breakpoint");
    node?.closest(".row")?.classList.add(
      breakpoint.enabled ? "has-breakpoint" : "has-disabled-breakpoint");
  }

  const mode = document.getElementById("view-mode").value;
  if (mode === "state") {
    dimUnrelated(highlights.state_focus, "hsm");
  } else if (mode === "trace") {
    dimUnrelated(highlights.trace_focus);
  }
}

/**
 * Open the diagram of an element and center its row in the panel, scrolling
 * only the panels.
 *
 * @param {string} id Element identifier.
 * @return {Element|null} Row of the element, or null if it is not drawn.
 */
function showElement(id) {
  const diagramId = getDiagramOf(id);
  if (diagramId === undefined) {
    return null;
  }
  openDiagram(diagramId);
  const panel = panels.get(diagramId);
  panel.scrollIntoView({ block: "nearest", inline: "nearest" });
  const body = panel.querySelector(".panel-body");
  const row = document.getElementById(id).closest(".row");
  const rowBox = row.getBoundingClientRect();
  const offset = rowBox.top - body.getBoundingClientRect().top;
  body.scrollTop += offset - (body.clientHeight - rowBox.height) / 2;
  return row;
}

/**
 * Show the row of a log or call stack entry and flash it.
 *
 * @param {Array<string>} ids Element identifiers of the entry.
 */
function locate(ids) {
  const row = showElement(ids[0]);
  row?.classList.remove("located");
  void row?.getBoundingClientRect();  // Restart the flash animation.
  row?.classList.add("located");
}

/** Center the current step, if followed. */
function followStep() {
  const current = session.highlights.current[0];
  if (document.getElementById("follow").checked && current !== undefined) {
    showElement(current);
  }
}

/* -----------------------------------------------------------------------------
 * Sidebar
 * -------------------------------------------------------------------------- */

/** Show the parameters of the selected event. */
function showEventParameters() {
  const eventId = document.getElementById("event-select").value;
  const event = events.find((item) => item.id === eventId);
  document.getElementById("event-parameters").replaceChildren(
    ...event.parameters.map((parameter) => element("label", {}, [
      `${parameter.name}: ${parameter.type}`,
      parameter.type === "bool" ?
        booleanSelect({ name: parameter.name }) :
        element("input", { name: parameter.name, required: true }),
    ])),
  );
}

/** Send the selected event with its parameters. */
function sendEvent(submitEvent) {
  submitEvent.preventDefault();
  const parameters = {};
  for (const input of document.querySelectorAll("#event-parameters [name]")) {
    parameters[input.name] = parseValue(input.value);
  }
  run("send_event", {
    event_id: document.getElementById("event-select").value,
    parameters,
  });
}

/** Show the execution log grouped by trace, with the events that started it. */
function showLog() {
  const log = document.getElementById("log");
  const traces = session.traces;
  log.replaceChildren(...traces.map((trace, index) => {
    const end = traces[index + 1]?.start ?? session.log.length;
    const events = trace.events.map((event) => element("span", {}, [
      event.text,
      element("button", {
        textContent: "↻",
        title: "Send again",
        onclick: () => run("send_event",
          { event_id: event.event_id, parameters: event.parameters }),
      }),
    ]));
    return element("section", {
      className: index === traces.length - 1 ? "trace" : "",
    }, [
      element("h3", {}, events.length > 0 ? events : ["start"]),
      element("ol", { start: trace.start + 1 }, session.log.slice(trace.start, end).map(
        (entry) => element("li", { textContent: entry.text, onclick: () => locate(entry.ids) }))),
    ]);
  }));
  log.scrollTop = log.scrollHeight;
}

/** Show the active objects: state, variables and event queue. */
function showHsms() {
  document.getElementById("hsms").replaceChildren(...session.hsms.map((hsm) =>
    element("section", {}, [
      element("h2", { textContent: `${hsm.id}: ${hsm.state ?? "-"}` }),
      ...hsm.variables.map((variable) => {
        const properties = {
          value: String(variable.value),
          onchange: (event) => run("set_variable", {
            hsm_id: hsm.id,
            name: variable.name,
            value: parseValue(event.target.value),
          }),
        };
        return element("label", {
          className: "variable",
          title: variable.type,
        }, [
          element("span", { textContent: variable.name }),
          variable.type === "bool" ?
            booleanSelect(properties) : element("input", properties),
        ]);
      }),
      element("ol", {}, hsm.queue.map((event) =>
        element("li", { textContent: `queued: ${event}` }))),
    ])));
}

/** Show the breakpoints, which can be enabled, removed and reordered. */
function showBreakpoints() {
  document.getElementById("breakpoints").replaceChildren(
    ...session.breakpoints.map((breakpoint, index) => {
      const item = element("li", { draggable: true }, [
        element("input", {
          type: "checkbox",
          checked: breakpoint.enabled,
          onchange: (event) => run("enable_breakpoint", {
            id: breakpoint.id, enabled: event.target.checked,
          }),
        }),
        element("span", { textContent: breakpoint.label }),
        element("button", {
          textContent: "✕",
          onclick: () => run("remove_breakpoint", { id: breakpoint.id }),
        }),
      ]);
      item.addEventListener("dragstart", (event) =>
        event.dataTransfer.setData("text/plain", breakpoint.id));
      item.addEventListener("dragover", (event) => event.preventDefault());
      item.addEventListener("drop", (event) => {
        event.preventDefault();
        run("move_breakpoint", {
          id: event.dataTransfer.getData("text/plain"), index,
        });
      });
      return item;
    }),
  );
}

/**
 * Show a session state.
 *
 * @param {object} state Session state.
 */
function showSession(state) {
  session = state;
  for (const button of document.querySelectorAll("[data-command]")) {
    const command = button.dataset.command;
    button.classList.toggle("pressed",
      command === (state.playing ? "play" : "pause"));
    button.disabled = command.startsWith("step_") && !state.pending;
  }

  document.getElementById("status").textContent =
    `${state.playing ? "Running" : "Paused"}, ` +
    `${state.pending ? "stopped at a step" : "waiting for events"}`;
  document.getElementById("call-stack").replaceChildren(...state.call_stack.map(
    (frame) => element("li", { textContent: frame.text, onclick: () => locate(frame.ids) })));
  showHsms();
  showBreakpoints();
  showLog();

  followStep();
  showHighlights();
}

/* -----------------------------------------------------------------------------
 * Start
 * -------------------------------------------------------------------------- */

/** Load the project and the session and wire the page controls. */
async function start() {
  const project = await request("/api/project");
  for (const diagram of project.diagrams) {
    diagrams.set(diagram.id, diagram);
  }
  events = project.events;
  showSession(await request("/api/session"));

  // Page controls.
  document.getElementById("event-select").replaceChildren(
    ...events.map((event) =>
      element("option", { value: event.id, textContent: event.id })));
  showEventParameters();
  document.getElementById("event-select").onchange = showEventParameters;
  document.getElementById("event-form").onsubmit = sendEvent;
  document.getElementById("view-mode").onchange = showHighlights;
  document.getElementById("toggle-aside").onclick = () =>
    document.body.classList.toggle("aside-hidden");
  document.getElementById("zoom-out").onclick = () => zoomBy(1 / ZOOM_STEP);
  document.getElementById("zoom-in").onclick = () => zoomBy(ZOOM_STEP);
  document.getElementById("zoom-fit").onclick = () => {
    zoom = null;
    showZoom();
  };
  for (const button of document.querySelectorAll("[data-command]")) {
    button.onclick = () => run(button.dataset.command);
  }

  // HSM diagrams open at start, activity diagrams on demand.
  for (const diagram of diagrams.values()) {
    if (diagram.kind === "hsm") {
      openDiagram(diagram.id);
    }
  }
}

start();
