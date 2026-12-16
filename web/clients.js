"use strict";

// The client list and its form. The helpers come from app.js, which calls startClients.

let clients = null; // null until loaded
let editing = null; // id of the client in the form, null for a new one
let opened = 0; // changes whenever the form is opened or closed, so a late answer leaves it alone
let dirty = false;
let loads = 0; // only the newest list is drawn

function say(text, failed = false) {
  $("client-said").textContent = text;
  $("client-said").classList.toggle("error", failed);
}

const chance = (client) => percent(client.probability, places(client.probability, client.threshold));
const risk = (client) => (client.higher_risk ? "Higher risk" : "Lower risk");

// Opens or closes the reasons under a client. They are worked out again, not stored.
async function toggleReasons(client, button, box) {
  if (button.getAttribute("aria-busy")) return;
  const open = box.hidden;
  button.setAttribute("aria-expanded", open);
  box.hidden = !open;
  box.replaceChildren();
  if (!open) return;
  button.setAttribute("aria-busy", "true");
  try {
    const { response, reply } = await ask(`/api/clients/${client.id}/reasons`);
    if (!response.ok) throw new Error(reply.message);
    box.append(el("h3", {}, "What moved this score"), reasonList(reply.reasons));
    if (Math.abs(reply.probability - client.probability) > 1e-6 || reply.higher_risk !== client.higher_risk) {
      box.prepend(el("p", {}, `This now scores ${chance(reply)}, ${risk(reply).toLowerCase()}, unlike the row above: ` +
        "the model or the saved answers have changed. Reload the page, then edit and save to update it"));
    }
  } catch (error) {
    box.append(el("p", { class: "error" }, error.message));
  } finally {
    button.removeAttribute("aria-busy");
  }
}

function clientRow(client) {
  const why = el("button", { type: "button", class: "plain", "aria-label": `Why ${client.name} got this score`, "aria-expanded": "false" }, "Why");
  const reasons = el("div", { class: "why", "aria-live": "polite", hidden: "" });
  why.addEventListener("click", () => toggleReasons(client, why, reasons));
  const edit = el("button", { type: "button", class: "plain", "data-edit": client.id, "aria-label": `Edit ${client.name}` }, "Edit");
  const remove = el("button", { type: "button", class: "plain danger", "aria-label": `Delete ${client.name}` }, "Delete");
  edit.addEventListener("click", () => openClient(client));
  remove.addEventListener("click", () => removeClient(client, remove));
  const day = new Date(client.scored_at).toLocaleDateString(undefined, { dateStyle: "medium" });
  return el("li", {},
    el("div", {}, el("strong", {}, client.name),
      ...[client.phone, client.email].filter(Boolean).map((text) => el("span", {}, text))),
    el("div", {}, el("strong", { class: client.higher_risk ? "chance high" : "chance" }, `${chance(client)} chance of charge-off`),
      el("span", {}, `${risk(client)}. Scored ${day}`)),
    el("div", { class: "row-actions" }, why, edit, remove),
    reasons);
}

// Kept while the list is the same, so that searching leaves opened reasons open.
const rows = new WeakMap();
const rowFor = (client) => rows.get(client) ?? rows.set(client, clientRow(client)).get(client);

function drawClients() {
  if (!clients) return;
  const typed = $("client-search").value.trim();
  const wanted = typed.toLowerCase();
  const shown = clients.filter((c) => [c.name, c.phone, c.email].some((text) => text.toLowerCase().includes(wanted)));
  $("client-list").replaceChildren(...shown.map(rowFor));
  $("client-empty").textContent = shown.length ? ""
    : clients.length ? `No client matches "${typed}"`
      : "No clients yet. Add one to keep their score here";
}

async function loadClients() {
  const load = ++loads;
  try {
    const { response, reply } = await ask("/api/clients");
    if (load !== loads) return;
    if (!response.ok) throw new Error(reply.message);
    clients = reply.clients;
    drawClients();
  } catch (error) {
    if (load !== loads) return;
    $("client-empty").textContent = `Could not load the clients. ${error.message}`;
  }
}

const discard = () => !dirty || confirm("Discard the changes in the form?");

function closeClient() {
  opened++;
  editing = null;
  dirty = false;
  $("client-form").hidden = true;
}

// Opens the form for a saved client, or empty for a new one.
function openClient(client) {
  if (!discard()) return;
  closeClient();
  editing = client?.id ?? null;
  const form = $("client-form");
  form.reset();
  markErrors({}, form);
  const values = client ? { ...client.answers, name: client.name, phone: client.phone, email: client.email } : {};
  const gone = {};
  for (const input of form.elements) {
    if (!input.name) continue;
    input.value = values[input.name] ?? "";
    // After retraining, a saved answer may no longer be offered. Say so before it is saved as blank.
    if (input.tagName === "SELECT" && values[input.name] && !input.value) {
      gone[input.name] = `Choose again: "${values[input.name]}" is no longer offered`;
    }
  }
  $("client-form-title").textContent = client ? `Edit ${client.name}` : "New client";
  $("client-error").textContent = "";
  say("");
  form.hidden = false;
  markErrors(gone, form);
  $("client-name").focus();
}

async function saveClient(event) {
  event.preventDefault();
  const form = $("client-form");
  const { name, phone, email, ...answers } = read(form);
  const button = form.querySelector("[type=submit]");
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  $("client-error").textContent = "";
  const sent = opened;
  dirty = false; // anything typed from here on is not part of this save
  try {
    const { response, reply } = await ask(editing === null ? "/api/clients" : `/api/clients/${editing}`, {
      method: editing === null ? "POST" : "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, phone, email, answers }),
    });
    const same = opened === sent;
    if (!response.ok) {
      if (!same) return say(`Could not save ${name}: ${reply.message}`, true);
      dirty = true;
      markErrors(reply.errors ?? {}, form);
      $("client-error").textContent = reply.message;
      // Deleted in another tab: keep what was typed, so that saving again adds them back.
      if (response.status === 404) {
        editing = null;
        $("client-form-title").textContent = "New client";
        $("client-error").textContent = `${reply.message}. Save again to add them back`;
        await loadClients();
      }
      return;
    }
    const changed = same && dirty;
    if (changed) {
      editing = reply.id;
      $("client-form-title").textContent = `Edit ${reply.name}`;
      $("client-error").textContent = "You changed the form while it was saving. Save again to keep those changes";
    } else if (same) closeClient();
    const after = opened;
    $("client-search").value = "";
    await loadClients();
    say(`Saved ${reply.name}. ${chance(reply)} chance of charge-off, ${risk(reply).toLowerCase()}`);
    if (same && !changed && opened === after) document.querySelector(`[data-edit="${reply.id}"]`)?.focus();
  } catch (error) {
    if (opened !== sent) return say(`Could not save ${name}: ${error.message}`, true);
    dirty = true;
    $("client-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

async function removeClient(client, button) {
  if (!confirm(`Delete ${client.name}? This cannot be undone.`)) return;
  button.disabled = true;
  try {
    const { response, reply } = await ask(`/api/clients/${client.id}`, { method: "DELETE" });
    // 404: already deleted, in another tab for instance.
    if (!response.ok && response.status !== 404) throw new Error(reply.message);
    if (editing === client.id) closeClient();
    await loadClients();
    say(`Deleted ${client.name}`);
    if ($("client-form").hidden) $("client-add").focus();
  } catch (error) {
    button.disabled = false;
    say(error.message, true);
  }
}

function startClients(fields) {
  const form = $("client-form");
  buildForm(fields, $("client-fields"), "client-field");
  form.addEventListener("submit", saveClient);
  form.addEventListener("input", () => (dirty = true));
  // Another page is a full load, so leaving would lose what was typed.
  addEventListener("beforeunload", (event) => dirty && event.preventDefault());
  $("client-add").addEventListener("click", () => openClient(null));
  $("client-cancel").addEventListener("click", () => {
    const back = editing;
    closeClient();
    (back === null ? $("client-add") : document.querySelector(`[data-edit="${back}"]`) ?? $("client-add")).focus();
  });
  $("client-search").addEventListener("input", drawClients);
  loadClients();
}
