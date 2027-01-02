/*******************************************************************************
 * @brief Browser logic of the EDF Model viewer.
 *
 * Shows the diagrams in panels and the program state in the sidebar. The page
 * holds no model semantics: the server sends the diagrams and the rows to
 * highlight.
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

/** Diagram of each HSM, by HSM identifier. */
const diagrams = new Map();

/** Event catalog, with the parameters of each event. */
let events = [];

/** Panel elements by HSM identifier, in opening order. */
const panels = new Map();

/** Last program state received from the server. */
let state = null;

/** Diagram row under the pointer, or null. */
let hoveredRow = null;

/** Diagram scale, or null to fit the diagrams to the panels width. */
let zoom = null;

/** Diagram scale limits and step factor. */
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 4;
const ZOOM_STEP = 1.25;

/* -----------------------------------------------------------------------------
 * Server requests
 * -------------------------------------------------------------------------- */

/** Time to wait after a state update or a failed request, in milliseconds. */
const UPDATE_PERIOD_MS = 50;
const RETRY_PERIOD_MS = 1000;

/**
 * Request the server.
 *
 * @param {string} path Request path.
 * @param {object} [body] JSON body of a command; a GET request without it.
 * @return {Promise<object>} Response data. Rejected with the server error.
 */
async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error);
  }
  return data;
}

/**
 * Run a command and show its error, if any.
 *
 * @param {string} command Command name.
 * @param {object} [args] Command arguments.
 */
async function run(command, args = {}) {
  let error = "";
  try {
    await request(`/api/${command}`, args);
  } catch (failure) {
    error = failure.message;
  }
  document.getElementById("error").textContent = error;
}

/** Show the program state each time it changes. */
async function followState() {
  for (;;) {
    let period = UPDATE_PERIOD_MS;
    try {
      state = await request(`/api/state?version=${state?.version ?? ""}`);
      showState();
    } catch (failure) {
      document.getElementById("status").textContent = "viewer not reachable";
      period = RETRY_PERIOD_MS;
    }
    await new Promise((resolve) => setTimeout(resolve, period));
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

/* -----------------------------------------------------------------------------
 * Diagrams
 * -------------------------------------------------------------------------- */

/** Show the diagram list. */
function showDiagramList() {
  const list = document.getElementById("diagram-list");
  list.replaceChildren(...[...diagrams.keys()].map((hsmId) => element(
    "button",
    {
      className: panels.has(hsmId) ? "open" : "",
      textContent: hsmId,
      onclick: () => panels.has(hsmId) ? closeDiagram(hsmId) : openDiagram(hsmId),
    },
  )));
}

/**
 * Open the panel of a diagram.
 *
 * @param {string} hsmId HSM identifier.
 */
function openDiagram(hsmId) {
  if (panels.has(hsmId)) {
    return;
  }
  const body = element("div", {
    className: "panel-body",
    innerHTML: diagrams.get(hsmId).svg,
  });
  body.addEventListener("mouseover", onDiagramHover);
  body.addEventListener("mouseleave", onDiagramHover);
  const panel = element("div", { className: "panel" }, [
    element("header", {}, [
      element("span", { textContent: hsmId }),
      element("button", { textContent: "✕", onclick: () => closeDiagram(hsmId) }),
    ]),
    body,
  ]);
  panels.set(hsmId, panel);
  document.getElementById("panels").append(panel);
  showDiagramList();
  showZoom();
  showActiveStates();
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
 * @param {string} hsmId HSM identifier.
 */
function closeDiagram(hsmId) {
  panels.get(hsmId).remove();
  panels.delete(hsmId);
  showDiagramList();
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

/** Highlight the active states of the open diagrams. */
function showActiveStates() {
  for (const row of document.querySelectorAll(".row.active")) {
    row.classList.remove("active");
  }
  for (const id of state?.active ?? []) {
    document.getElementById(id)?.classList.add("active");
  }
}

/**
 * Center a row in its panel and flash it.
 *
 * @param {string} hsmId HSM identifier.
 * @param {string} rowId Row identifier.
 */
function locate(hsmId, rowId) {
  openDiagram(hsmId);
  const panel = panels.get(hsmId);
  panel.scrollIntoView({ block: "nearest", inline: "nearest" });
  const body = panel.querySelector(".panel-body");
  const row = document.getElementById(rowId);
  const rowBox = row.getBoundingClientRect();
  const offset = rowBox.top - body.getBoundingClientRect().top;
  body.scrollTop += offset - (body.clientHeight - rowBox.height) / 2;
  row.classList.remove("located");
  void row.getBoundingClientRect();  // Restart the flash animation.
  row.classList.add("located");
}

/* -----------------------------------------------------------------------------
 * Sidebar
 * -------------------------------------------------------------------------- */

/**
 * Create the input of an event parameter.
 *
 * @param {object} parameter Event parameter.
 * @return {HTMLElement} Select of a boolean, or text input of any other type.
 */
function parameterInput(parameter) {
  if (parameter.type === "bool") {
    return element("select", { name: parameter.name }, ["false", "true"].map(
      (text) => element("option", { textContent: text })));
  }
  return element("input", { name: parameter.name, required: true });
}

/** Show the parameters of the selected event. */
function showEventParameters() {
  const eventId = document.getElementById("event-select").value;
  const event = events.find((item) => item.id === eventId);
  document.getElementById("event-parameters").replaceChildren(
    ...event.parameters.map((parameter) => element("label", {}, [
      `${parameter.name}: ${parameter.type}`,
      parameterInput(parameter),
    ])),
  );
}

/**
 * Send the selected event with its parameters.
 *
 * @param {SubmitEvent} submitEvent Submit event of the form.
 */
function sendEvent(submitEvent) {
  submitEvent.preventDefault();
  const parameters = {};
  for (const input of document.querySelectorAll("#event-parameters [name]")) {
    parameters[input.name] = input.value;
  }
  run("send_event", {
    event_id: document.getElementById("event-select").value,
    parameters,
  });
}

/** Show the last events, from oldest to newest. */
function showLog() {
  const log = document.getElementById("log");
  // Keep the position unless the newest entry is shown.
  const isAtEnd =
    log.scrollHeight - log.scrollTop - log.clientHeight <= log.clientHeight / 4;
  log.replaceChildren(...state.log.map((entry) => element("li", {
    className: entry.is_injected ? "injected" : "",
    title: entry.is_injected ? "Injected" : "Internal",
    onclick: () => entry.row && locate(entry.hsm_id, entry.row),
  }, [
    element("strong", { textContent: entry.event }),
    element("span", { textContent: entry.transition }),
  ])));
  if (isAtEnd) {
    log.scrollTop = log.scrollHeight;
  }
}

/** Show the program state. */
function showState() {
  document.getElementById("status").textContent =
    state.error ? `${state.status}: ${state.error}` : state.status;
  document.getElementById("states").replaceChildren(
    ...Object.entries(state.states).map(([hsmId, stateId]) =>
      element("li", { textContent: `${hsmId}: ${stateId ?? "-"}` })));
  document.getElementById("output").textContent = state.output;
  showLog();
  showActiveStates();
}

/* -----------------------------------------------------------------------------
 * Start
 * -------------------------------------------------------------------------- */

/** Load the project, wire the page controls and follow the program. */
async function start() {
  const project = await request("/api/project");
  for (const diagram of project.diagrams) {
    diagrams.set(diagram.id, diagram);
    openDiagram(diagram.id);
  }

  events = project.events;
  document.getElementById("event-select").replaceChildren(
    ...events.map((event) =>
      element("option", { value: event.id, textContent: event.id })));
  showEventParameters();
  document.getElementById("event-select").onchange = showEventParameters;
  document.getElementById("event-form").onsubmit = sendEvent;

  document.getElementById("restart").onclick = () => run("restart");
  document.getElementById("toggle-aside").onclick = () =>
    document.body.classList.toggle("aside-hidden");
  document.getElementById("zoom-out").onclick = () => zoomBy(1 / ZOOM_STEP);
  document.getElementById("zoom-in").onclick = () => zoomBy(ZOOM_STEP);
  document.getElementById("zoom-fit").onclick = () => {
    zoom = null;
    showZoom();
  };

  followState();
}

start();
