"use strict";

// All text is added with textContent, so game or model text is never run as HTML.
const $ = (id) => document.getElementById(id);
const MAX_DEBUG_TURNS = 30;
const TROUBLE = "The storyteller lost their train of thought. Try again.";

let world = null;
let state = null;
let busy = false;
let story = []; // [{kind, text}], kept in the browser so a reload keeps the history

const returning = localStorage.getItem("session");
const sessionId = returning || "web-" + Math.random().toString(36).slice(2, 12);
localStorage.setItem("session", sessionId);

// ----- server -------------------------------------------------------------

async function api(path, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const response = await fetch(path, options);
  if (!response.ok) {
    const error = new Error("request failed");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

const query = (path) => `${path}?session_id=${encodeURIComponent(sessionId)}`;

// ----- drawing ------------------------------------------------------------

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, onClick) {
  const node = element("button", text);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function show(node) {
  $("story").append(node);
  $("story").scrollTop = $("story").scrollHeight;
}

function say(text, kind = "narration") {
  story.push({ kind, text });
  localStorage.setItem("story", JSON.stringify(story));
  show(element("p", text, kind));
}

function redraw() {
  $("story").replaceChildren();
  for (const line of story) show(element("p", line.text, line.kind));
}

const nameOf = (id) => world.names[id] || id;

function drawState() {
  $("room").textContent = nameOf(state.room);
  $("inventory-count").textContent = `${state.inventory.length} / ${world.inventory_limit}`;
  const items = state.inventory.map((id) => element("li", nameOf(id)));
  $("inventory").replaceChildren(...(items.length ? items : [element("li", "Nothing yet", "empty")]));
  $("health").textContent = `${state.health} / ${world.max_health}`;
  $("coins").textContent = state.coins;
  $("status").textContent = { playing: "Playing", won: "Won", lost: "Lost" }[state.status];
}

function showEnding() {
  if (state.status === "playing") return;
  const box = element("div", undefined, "ending");
  const items = state.inventory.map(nameOf).join(", ") || "nothing";
  box.append(
    element("strong", state.status === "won" ? "You won!" : "Game over"),
    element("div", `Final health ${state.health}, ${state.coins} coins, carrying ${items}.`),
    button("Start a new game", newGame),
  );
  show(box);
}

function showIntro() {
  say(world.intro);
  const box = element("div", undefined, "examples");
  box.append(element("div", "Type anything you like, or try one of these:", "note"));
  for (const example of world.examples) box.append(button(example, () => send(example)));
  show(box);
}

function showProblem(message, retryLabel, retry) {
  document.querySelectorAll(".problem").forEach((node) => node.remove());
  const box = element("div", message, "problem");
  box.setAttribute("role", "alert");
  box.append(element("br"), button(retryLabel, () => { box.remove(); retry(); }));
  show(box);
}

// While a request runs, the controls are disabled and a timer is shown.
async function whileBusy(label, work) {
  if (busy) return;
  busy = true;
  const started = Date.now();
  const tick = () => {
    $("thinking").textContent = `${label}... ${Math.floor((Date.now() - started) / 1000)}s`;
  };
  tick();
  $("thinking").hidden = false;
  const timer = setInterval(tick, 500);
  setEnabled(false);
  try {
    await work();
  } finally {
    clearInterval(timer);
    $("thinking").hidden = true;
    busy = false;
    setEnabled(true);
  }
}

function setEnabled(enabled) {
  const playing = state !== null && state.status === "playing";
  $("command").disabled = !enabled || !playing;
  $("send").disabled = !enabled || !playing;
  for (const id of ["new-game", "save-game", "load-game"]) $(id).disabled = !enabled;
  document.querySelectorAll("#story button").forEach((node) => { node.disabled = !enabled; });
  if (!enabled) return;
  if (playing) $("command").focus();
  else if (state) $("new-game").focus();
}

// ----- actions ------------------------------------------------------------

function send(text) {
  if (!text.trim() || state?.status !== "playing") return;
  whileBusy("The storyteller is thinking", async () => {
    document.querySelectorAll(".problem, .examples").forEach((node) => node.remove());
    const echo = element("p", text, "command");
    show(echo);
    let reply;
    try {
      reply = await api("/api/turn", { session_id: sessionId, input: text });
    } catch (error) {
      echo.remove();
      $("command").value = text;
      if (error.status === 404) showProblem("This game could not be found.", "Start a new game", newGame);
      else showProblem(TROUBLE, "Retry", () => send(text));
      return;
    }
    $("command").value = "";
    story.push({ kind: "command", text });
    const failed = reply.actions.some((action) => !action.valid);
    const kind = reply.needs_clarification ? "question" : failed ? "rejected" : "narration";
    say(reply.narration, kind);
    state = reply.state;
    drawState();
    showEnding();
    await addDebug(text, reply);
  });
}

function newGame() {
  whileBusy("Starting a new game", async () => {
    try {
      state = (await api("/api/new", { session_id: sessionId })).state;
      const { scene } = await api(query("/api/state"));
      story = [];
      redraw();
      $("debug-turns").replaceChildren();
      drawState();
      if (returning) say(`New game started at ${new Date().toLocaleTimeString()}.`, "note");
      showIntro();
      const examples = $("story").lastElementChild;
      say(scene);
      show(examples); // keep the clickable examples at the bottom
    } catch {
      showProblem("A new game could not be started.", "Retry", newGame);
    }
  });
}

function saveGame() {
  whileBusy("Saving", async () => {
    try {
      await api("/api/save", { session_id: sessionId });
      say("Game saved.", "note");
      localStorage.setItem("savedStory", JSON.stringify(story));
    } catch {
      showProblem("The game could not be saved.", "Retry", saveGame);
    }
  });
}

function loadGame() {
  whileBusy("Loading", async () => {
    try {
      state = (await api("/api/load", { session_id: sessionId })).state;
      const { scene } = await api(query("/api/state"));
      story = JSON.parse(localStorage.getItem("savedStory") || "[]");
      redraw();
      say("Saved game loaded.", "note");
      say(scene);
      drawState();
      showEnding();
    } catch (error) {
      if (error.status === 404) say("There is no saved game yet.", "note");
      else showProblem("The game could not be loaded.", "Retry", loadGame);
    }
  });
}

// ----- debug panel --------------------------------------------------------

function block(title, value, open = false) {
  const details = element("details");
  details.open = open;
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  details.append(element("summary", title), element("pre", text));
  return details;
}

async function addDebug(text, reply) {
  let turn = null;
  try {
    turn = (await api(query("/api/debug"))).turn;
  } catch {
    // The debug panel is optional; the game carries on without it.
  }
  const entry = element("div", undefined, "entry");
  entry.append(element("h3", `> ${text}`));

  if (reply.needs_clarification) entry.append(element("div", "Asked for clarification."));
  else if (!reply.actions.length) entry.append(element("div", "No actions."));
  for (const action of reply.actions) {
    const verdict = action.valid ? "accepted" : `rejected: ${action.reason}`;
    entry.append(element("div",
      `${action.type} ${JSON.stringify(action.args)} - ${verdict}`, action.valid ? "ok" : "no"));
  }

  if (turn) {
    const t = turn.timings;
    const model = (t.parse_s || 0) + (t.narrate_s || 0);
    entry.append(element("div",
      `model ${model.toFixed(2)}s (parse ${(t.parse_s || 0).toFixed(2)}s, ` +
      `narrate ${(t.narrate_s || 0).toFixed(2)}s), engine ${((t.engine_s || 0) * 1000).toFixed(1)}ms`));
    const parser = turn.parser || {};
    entry.append(block("Raw parser output",
      parser.output ? parser.output.join("\n\n--- retry ---\n\n") : "(no model call: handled by code)", true));
    entry.append(block("Parsed actions", turn.parsed_actions));
    if (parser.errors) entry.append(block("Parser errors", parser.errors, true));
    if (parser.input) entry.append(block("Parser input", parser.input));
    const narrator = turn.narrator || {};
    if (narrator.output) entry.append(block("Raw narrator output", narrator.output));
    if (narrator.rejected) entry.append(block("Story replaced because", narrator.rejected, true));
    if (narrator.input) entry.append(block("Narrator input", narrator.input));
  }

  $("debug-turns").prepend(entry);
  while ($("debug-turns").childElementCount > MAX_DEBUG_TURNS) {
    $("debug-turns").lastElementChild.remove();
  }
}

// ----- start --------------------------------------------------------------

$("command-form").addEventListener("submit", (event) => {
  event.preventDefault();
  send($("command").value);
});
$("new-game").addEventListener("click", newGame);
$("save-game").addEventListener("click", saveGame);
$("load-game").addEventListener("click", loadGame);
$("debug-toggle").addEventListener("click", () => {
  const opening = $("debug").hidden;
  $("debug").hidden = !opening;
  $("layout").classList.toggle("with-debug", opening);
  $("debug-toggle").setAttribute("aria-expanded", String(opening));
  $("debug-toggle").textContent = opening ? "Hide debug" : "Show debug";
});

async function start() {
  try {
    world = await api("/api/world");
  } catch {
    showProblem("The game server could not be reached.", "Retry", start);
    return;
  }
  document.title = world.title;
  $("title").textContent = world.title;
  if (!returning) {
    newGame();
    return;
  }
  try {
    state = (await api(query("/api/state"))).state;
  } catch (error) {
    if (error.status === 404) newGame();
    else showProblem(TROUBLE, "Retry", start);
    return;
  }
  // Continue the game that was already in progress.
  story = JSON.parse(localStorage.getItem("story") || "[]");
  if (!story.length) {
    newGame();
    return;
  }
  redraw();
  drawState();
  showEnding();
  setEnabled(true);
}

setEnabled(false);
start();
