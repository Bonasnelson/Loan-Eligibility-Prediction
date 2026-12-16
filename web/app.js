"use strict";

// All text goes in through textContent, so values from files or the server are never read as HTML.
const $ = (id) => document.getElementById(id);
const percent = (share, digits = 0) => `${(share * 100).toFixed(digits)}%`;
const range = ([low, high], format) => `${format(low)} to ${format(high)}`;

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

const calm = matchMedia("(prefers-reduced-motion: reduce)");

// Counts a figure up to its value. A newer count, or stopCount, ends an older one.
const counting = new WeakMap();
const stopCount = (node) => counting.delete(node);
function count(node, to, format) {
  const run = {};
  counting.set(node, run);
  if (calm.matches) {
    node.textContent = format(to);
    return;
  }
  let start;
  const step = (now) => {
    if (counting.get(node) !== run) return;
    start ??= now;
    const t = Math.min(1, (now - start) / 900);
    node.textContent = format(to * (1 - (1 - t) ** 3));
    if (t < 1) requestAnimationFrame(step);
  };
  node.textContent = format(0);
  requestAnimationFrame(step);
}

// A graphic waits until it scrolls into view, then draws once. Text is never hidden.
const arrivals = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting) continue;
    arrivals.unobserve(target);
    target.classList.add("seen");
  }
}, { rootMargin: "0px 0px -10% 0px" });
function reveal(node) {
  node.classList.add("reveal");
  arrivals.observe(node);
}

function svg(tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

const FACTORS = {
  by_credit_score: "Credit score",
  by_term: "Term",
  by_annual_income: "Annual income",
  by_home_ownership: "Home ownership",
  by_loan_amount: "Loan amount",
};

const STEPS = {
  "raw": "Rows in the file",
  "after empty rows": "Empty rows removed",
  "after exact duplicates": "Exact duplicates removed",
  "after merging repeated loan ids": "Repeated loans merged",
  "after placeholder loan amounts": "Placeholder amounts removed",
  "after outliers": "Outliers removed",
};

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

// One tab stop for a set of marks: arrows move along it, and hover, tap or focus shows a mark's words.
function explore(marks, readout) {
  marks.forEach((mark, i) => {
    mark.tabIndex = i ? -1 : 0;
    const show = () => (readout.textContent = mark.getAttribute("aria-label"));
    mark.addEventListener("pointerenter", show);
    mark.addEventListener("focus", () => {
      for (const other of marks) other.tabIndex = other === mark ? 0 : -1;
      show();
    });
    mark.addEventListener("keydown", (event) => {
      const to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: marks.length - 1 }[event.key];
      if (to === undefined || event.altKey || event.ctrlKey || event.metaKey) return; // leave shortcuts such as Back alone
      event.preventDefault();
      marks[Math.min(marks.length - 1, Math.max(0, to))].focus();
    });
  });
}

function showData(eda) {
  const groups = Object.keys(FACTORS).flatMap((key) => eda[key]);
  const largest = Math.max(...groups.map((g) => g.charged_off));
  for (const [key, title] of Object.entries(FACTORS)) {
    const card = el("div", { class: "factor" }, el("h3", {}, title));
    const rows = [];
    for (const [i, group] of eda[key].entries()) {
      const fill = el("div", { class: "fill" });
      fill.style.setProperty("--i", i);
      fill.style.width = percent(group.charged_off / largest, 1);
      const average = el("span", { class: "average" });
      average.style.left = percent(eda.charged_off / largest, 1);
      const label = group.group === "missing" ? "Not recorded" : capital(group.group);
      const words = `${label}: ${percent(group.charged_off)} of ${group.loans.toLocaleString()} loans charged off`;
      rows.push(el("div", { class: "row", role: "img", "aria-label": words },
        el("span", {}, label), el("div", { class: "track" }, fill, average), el("span", {}, percent(group.charged_off))));
    }
    const picked = el("p", { class: "picked muted", "aria-hidden": "true" }, "Point at, tap or tab to a row");
    card.append(...rows, picked);
    explore(rows, picked);
    $("factors").append(card);
    reveal(card);
  }
  $("average-note").textContent = `The dark line on each bar is the average for all loans, ${percent(eda.charged_off, 1)}`;
  for (const [i, [step, rows]] of Object.entries(eda.steps).entries()) {
    const fill = el("div", { class: "fill" });
    fill.style.setProperty("--i", i);
    fill.style.width = percent(rows / eda.steps.raw, 1);
    $("cleaning").tBodies[0].append(el("tr", {}, el("td", {}, STEPS[step] ?? step),
      el("td", {}, rows.toLocaleString()), el("td", {}, el("div", { class: "track" }, fill))));
  }
  reveal($("cleaning"));
}

function showLadder(groups, threshold) {
  const top = 1.15 * Math.max(...groups.map((g) => Math.max(g.observed, g.predicted)));
  const height = (share) => percent(share / top, 1);
  // The threshold falls somewhere before the first group whose average score reaches it.
  const cut = groups.findIndex((g) => g.predicted >= threshold);
  groups.forEach((group, i) => {
    const column = el("span", { class: "column", "aria-hidden": "true" });
    column.style.height = height(group.observed);
    const expected = el("span", { class: "expected", "aria-hidden": "true" });
    expected.style.bottom = height(group.predicted);
    const value = el("span", { class: "value", "aria-hidden": "true" }, percent(group.observed));
    value.style.bottom = `calc(${height(Math.max(group.observed, group.predicted))} + 4px)`;
    const words = `Group ${i + 1} of ${groups.length}: ${percent(group.observed)} of ` +
      `${group.loans.toLocaleString()} loans charged off, ${percent(group.predicted)} expected`;
    const item = el("li", { "aria-label": words }, column, expected, value);
    if (i >= cut && cut >= 0) item.classList.add("over");
    if (i === cut && cut > 0) item.classList.add("cut");
    item.style.setProperty("--i", i);
    $("ladder").append(item);
  });
  explore([...$("ladder").children], $("picked"));
}

const SIZE = 448;
const PLOT = { left: 56, top: 12, side: 372 };
const x = (share) => PLOT.left + share * PLOT.side;
const y = (share) => PLOT.top + (1 - share) * PLOT.side;
const DASHES = ["", "6 4", "2 3", "10 3 2 3"];

function drawRoc(metrics) {
  const chart = svg("svg", { viewBox: `0 0 ${SIZE} ${SIZE}`, // A slider, so that a screen reader hands the arrow keys to the chart and reads what they show.
    role: "slider", tabindex: 0, "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": 0,
    "aria-label": "ROC curves: good loans wrongly flagged. Arrow keys compare the models; the table below gives the same in numbers." });
  for (const tick of [0, 0.25, 0.5, 0.75, 1]) {
    chart.append(
      svg("line", { class: "grid", x1: x(0), x2: x(1), y1: y(tick), y2: y(tick) }),
      svg("line", { class: "grid", x1: x(tick), x2: x(tick), y1: y(0), y2: y(1) }),
      // The horizontal axis already labels the origin.
      svg("text", { x: x(0) - 8, y: y(tick) + 4, "text-anchor": "end" }, tick ? percent(tick) : ""),
      svg("text", { x: x(tick), y: y(0) + 16, "text-anchor": "middle" }, percent(tick)));
  }
  chart.append(
    svg("line", { class: "chance", x1: x(0), y1: y(0), x2: x(1), y2: y(1) }),
    svg("text", { x: x(0.5), y: SIZE - 4, "text-anchor": "middle" }, "Good loans wrongly flagged"),
    svg("text", { transform: `translate(14 ${y(0.5)}) rotate(-90)`, "text-anchor": "middle" }, "Charge-offs caught"));

  const lines = svg("g", { class: "curves" });
  chart.append(lines);
  const curves = metrics.models.map((model, i) => {
    const path = svg("path", {
      class: model.name === metrics.chosen ? "curve chosen" : "curve",
      d: model.roc.map(([px, py], j) => `${j ? "L" : "M"}${x(px)} ${y(py)}`).join(""),
      "stroke-dasharray": DASHES[i % DASHES.length],
    });
    lines.append(path);
    return path;
  });

  // Same double rule as on the applicant's score dial.
  const [fpr, tpr] = metrics.threshold_point;
  const point = svg("g", { class: "threshold-point" });
  chart.append(point);
  for (const offset of [-3, 3]) {
    point.append(svg("line", { class: "mark", x1: x(fpr) + offset, x2: x(fpr) + offset, y1: y(tpr) - 12, y2: y(tpr) + 12 }));
  }
  point.append(svg("text", { class: "mark-label", x: x(fpr) + 10, y: y(tpr) + 18 }, "Threshold"));

  const cross = svg("line", { class: "cross", y1: y(0), y2: y(1), visibility: "hidden" });
  chart.append(cross);
  const dots = metrics.models.map((model) => svg("circle", {
    class: model.name === metrics.chosen ? "dot chosen" : "dot", r: 4, visibility: "hidden" }));
  chart.append(...dots);
  let at = 0;
  const compare = (share) => {
    at = Math.round(Math.min(100, Math.max(0, share)));
    cross.setAttribute("x1", x(at / 100));
    cross.setAttribute("x2", x(at / 100));
    cross.setAttribute("visibility", "visible");
    metrics.models.forEach((m, i) => {
      dots[i].setAttribute("cx", x(at / 100));
      dots[i].setAttribute("cy", y(m.roc[at][1]));
      dots[i].setAttribute("visibility", "visible");
    });
    $("readout").textContent = [`Flagging ${at}% of good loans catches`,
      ...metrics.models.map((m) => `${percent(m.roc[at][1])}  ${m.name}`)].join("\n");
    chart.setAttribute("aria-valuenow", at);
    chart.setAttribute("aria-valuetext", $("readout").textContent);
  };
  const pointed = (event) => {
    const box = chart.getBoundingClientRect();
    compare(100 * ((event.clientX - box.left) * SIZE / box.width - PLOT.left) / PLOT.side);
  };
  chart.addEventListener("pointermove", pointed);
  chart.addEventListener("pointerdown", pointed);
  chart.addEventListener("keydown", (event) => {
    const to = { ArrowRight: at + 5, ArrowUp: at + 5, ArrowLeft: at - 5, ArrowDown: at - 5, Home: 0, End: 100 }[event.key];
    if (to === undefined || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    compare(to);
  });
  $("roc").append(chart);
  reveal($("roc"));

  // The same curves in numbers, for keyboard and screen reader users.
  const table = $("roc-table");
  table.tHead.append(el("tr", {}, el("th", { scope: "col" }, "Good loans flagged"),
    ...metrics.models.map((m) => el("th", { scope: "col" }, m.name))));
  for (let at = 0; at <= 100; at += 10) {
    table.tBodies[0].append(el("tr", {}, el("td", {}, `${at}%`),
      ...metrics.models.map((m) => el("td", {}, percent(m.roc[at][1])))));
  }

  metrics.models.forEach((model, i) => {
    const key = svg("svg", { class: "key", viewBox: "0 0 28 10", "aria-hidden": "true" });
    key.append(svg("line", { class: curves[i].getAttribute("class"), x1: 0, y1: 5, x2: 28, y2: 5, "stroke-dasharray": DASHES[i % DASHES.length] }));
    const chosen = model.name === metrics.chosen;
    const cell = (score, won) => el("td", won ? { class: "won" } : {},
      `${score.cv_auc.toFixed(3)} ±${score.cv_std.toFixed(3)}`);
    const row = el("tr", chosen ? { tabindex: "0", class: "chosen" } : { tabindex: "0" },
      el("td", {}, key, chosen ? `${model.name} (chosen)` : model.name),
      cell(model, chosen && !metrics.chosen_smote),
      cell(model.smote, chosen && metrics.chosen_smote));
    for (const [on, off] of [["mouseenter", "mouseleave"], ["focus", "blur"]]) {
      row.addEventListener(on, () => curves[i].classList.add("active"));
      row.addEventListener(off, () => curves[i].classList.remove("active"));
    }
    $("model-table").tBodies[0].append(row);
  });
}

function showModels(metrics) {
  drawRoc(metrics);
  if (metrics.chosen_smote) {
    $("roc-caption").append(`. The ${metrics.chosen} line is with SMOTE, the others without`);
  }
  const h = metrics.holdout;
  const whole = (v) => percent(v);
  $("holdout-summary").textContent =
    `${metrics.chosen}, trained ${metrics.chosen_smote ? "with" : "without"} SMOTE, scored ${h.roc_auc.toFixed(3)} ` +
    `on ${h.loans.toLocaleString()} loans it never saw (95% interval ${range(h.roc_auc_95, (v) => v.toFixed(3))}). ` +
    `The baseline, ${metrics.baseline.toLowerCase()}, scored ${metrics.baseline_holdout_auc.toFixed(3)}. ` +
    `It catches ${percent(h.recall)} of charge-offs (${range(h.recall_95, whole)}), and ${percent(h.precision)} ` +
    `of the loans it flags are charged off (${range(h.precision_95, whole)}).`;
  const c = h.confusion;
  for (const [label, low, high] of [["Fully paid", c.tn, c.fp], ["Charged off", c.fn, c.tp]]) {
    const cell = (count) => {
      const share = count / (low + high);
      const box = el("td", {}, count.toLocaleString(), el("small", {}, `${percent(share)} of row`));
      box.style.setProperty("--tint", (share * 0.25).toFixed(3));
      return box;
    };
    $("confusion").tBodies[0].append(el("tr", {}, el("th", { scope: "row" }, label), cell(low), cell(high)));
  }
  reveal($("confusion"));
}

// The last group takes every field not named above it, so none can go missing.
const GROUPS = [
  ["The loan", ["Current Loan Amount", "Term", "Purpose"]],
  ["The applicant", ["Annual Income", "Monthly Debt", "Years in current job", "Home Ownership"]],
  ["Credit history", null],
];

function control(field, id) {
  let input;
  if (field.choices) {
    input = el("select", { id }, el("option", { value: "" }, field.optional ? "Not given" : "Choose"),
      ...field.choices.map((choice) => el("option", { value: choice }, capital(choice))));
  } else {
    input = el("input", { id, type: "number", step: "any", min: field.min, max: field.max, inputmode: "decimal" });
  }
  input.name = field.name;
  input.setAttribute("aria-describedby", `${id}-note`);
  const label = field.optional ? `${field.label} (optional)` : field.label;
  return el("div", { class: "field" }, el("label", { for: id }, label), input,
    el("p", { id: `${id}-note`, class: "hint", "data-hint": field.hint ?? "" }, field.hint ?? ""));
}

function buildForm(fields, into = $("fields"), prefix = "field") {
  let left = fields;
  for (const [title, names] of GROUPS) {
    const own = names ? names.map((n) => left.find((f) => f.name === n)).filter(Boolean) : left;
    left = left.filter((f) => !own.includes(f));
    const boxes = own.map((field) => control(field, `${prefix}-${fields.indexOf(field)}`));
    into.append(el("fieldset", {}, el("legend", {}, title), el("div", { class: "fields" }, ...boxes)));
  }
}

function markErrors(errors, form = $("form")) {
  let first;
  for (const input of form.elements) {
    if (!input.name) continue;
    const message = errors[input.name];
    const note = $(`${input.id}-note`);
    input.setAttribute("aria-invalid", message ? "true" : "false");
    note.textContent = message ?? note.dataset.hint;
    note.className = message ? "error" : "hint";
    if (message && !calm.matches) {
      input.animate({ transform: ["none", "translateX(-4px)", "translateX(4px)", "none"] }, 240);
    }
    if (message) first ??= input;
  }
  first?.focus();
}

// A score that would look equal to the threshold gets one more decimal, and so does the threshold.
const places = (probability, threshold) => (percent(probability, 1) === percent(threshold, 1) ? 2 : 1);

let labels = {}; // name of each question, filled in by start()

// What moved a score, for the Score page and a client's "Why".
function reasonList(reasons) {
  if (!reasons) return el("p", { class: "muted" }, "The saved model cannot list reasons for a score");
  const largest = Math.max(...reasons.map((reason) => Math.abs(reason.effect)));
  const items = reasons.map(({ name, value, effect }) => {
    const weight = el("span", { class: effect > 0 ? "weight up" : "weight", "aria-hidden": "true" });
    weight.style.width = percent(Math.abs(effect) / largest);
    return el("li", {},
      el("span", {}, `${labels[name]}: ${value === null ? "not given" : value.toLocaleString()}`),
      el("span", { class: "muted" }, effect > 0 ? "raised the risk" : "lowered the risk"),
      weight);
  });
  return el("div", {}, el("ul", { class: "reasons" }, ...items), el("p", { class: "muted" },
    "This shows what moved the model's score, not what causes a loan to fail. Do not give it to an applicant as a reason"));
}

function showResult(reply) {
  const digits = places(reply.probability, reply.threshold);
  const close = digits === 2;
  count($("probability"), reply.probability, (share) => percent(share, digits));
  $("probability-said").textContent = percent(reply.probability, digits);
  $("verdict").textContent = (reply.higher_risk
    ? "Higher risk: at or above the threshold"
    : "Lower risk: below the threshold") + (close ? ` of ${percent(reply.threshold, 2)}` : "");
  $("arc").style.strokeDasharray = `${reply.probability * 100} 100`;
  $("result").classList.toggle("high", reply.higher_risk);
  $("reasons").replaceChildren(el("h3", {}, "What moved this score"), reasonList(reply.reasons));
  $("result").classList.add("scored");
  // On a narrow screen the result sits below the form, out of view.
  if (matchMedia("(max-width: 860px)").matches) $("result").scrollIntoView({ block: "nearest" });
}

async function ask(url, options) {
  const response = await fetch(url, options).catch(() => {
    throw new Error("The server did not answer. Check that app.py is still running");
  });
  const reply = await response.json().catch(() => {
    throw new Error(`The server failed with status ${response.status}. Look at the window running app.py`);
  });
  return { response, reply };
}

// A changed form no longer matches the score on screen.
let edits = 0;
function clearResult() {
  edits++;
  stopCount($("probability"));
  $("probability").textContent = "–";
  $("probability-said").textContent = "";
  $("result").classList.remove("scored", "high");
  $("verdict").textContent = "Fill in the form to score an applicant";
  $("arc").style.strokeDasharray = "";
  $("reasons").replaceChildren();
}

function read(form) {
  const values = {};
  for (const input of form.elements) {
    if (!input.name) continue;
    // A number box reports "" for text such as "1e", so send it as bad input, not as blank.
    if (input.validity.badInput) values[input.name] = "not a number";
    else values[input.name] = input.value === "" ? null : input.type === "number" ? Number(input.value) : input.value;
  }
  return values;
}

async function score(event) {
  event.preventDefault();
  const values = read($("form"));
  const button = $("form").querySelector("button");
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  $("form-error").textContent = "";
  clearResult();
  const sent = edits;
  try {
    const { response, reply } = await ask("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    if (edits !== sent) return; // the form changed while waiting, so this answer is for old values
    markErrors(reply.errors ?? {});
    if (response.ok) showResult(reply);
    else $("form-error").textContent = reply.message;
  } catch (error) {
    $("form-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

function showOverview(metrics, eda) {
  const h = metrics.holdout;
  for (const [label, value, format, detail] of [
    ["Loans used", eda.steps["after outliers"], (v) => Math.round(v).toLocaleString()],
    ["Charged off", eda.charged_off, (v) => percent(v, 1)],
    ["ROC AUC on held-back loans", h.roc_auc, (v) => v.toFixed(3),
      `95% interval ${range(h.roc_auc_95, (v) => v.toFixed(3))}, ${h.loans.toLocaleString()}\u00a0loans`],
    ["Threshold", metrics.threshold, (v) => percent(v, 1)],
  ]) {
    const number = el("dd", {});
    const figure = el("div", {}, el("dt", {}, label), number);
    count(number, value, format);
    if (detail) figure.append(el("dd", { class: "detail" }, detail));
    $("figures").append(figure);
  }
  showLadder(metrics.calibration, metrics.threshold);
}

function startScore({ threshold }, fields) {
  buildForm(fields);
  $("threshold-mark").setAttribute("transform", `rotate(${threshold * 180} 120 120)`);
  $("zone").style.strokeDasharray = `0 ${threshold * 100} ${100 - threshold * 100} 100`;
  $("threshold-note").textContent =
    `The double line marks the threshold, ${percent(threshold, 1)}. It was set on training loans.`;
  $("form").addEventListener("submit", score);
  $("form").addEventListener("input", clearResult);
}

async function start() {
  try {
    const { response, reply: report } = await ask("/api/report");
    if (!response.ok) throw new Error(report.message);
    const { metrics, eda, fields } = report;
    labels = Object.fromEntries(fields.map((field) => [field.name, field.label]));
    // Each page holds only its own part of the report.
    if ($("figures")) showOverview(metrics, eda);
    if ($("factors")) showData(eda);
    if ($("roc")) showModels(metrics);
    if ($("form")) startScore(metrics, fields);
    if ($("client-form")) startClients(fields);
    if ($("file-form")) startFile(fields);
    $("status").hidden = true;
    $("content").hidden = false;
  } catch (error) {
    $("status").removeAttribute("aria-busy");
    $("status").textContent = `Could not load the report. ${error.message}`;
  }
}

// Remembered, so a paused background stays paused on the next page.
function setStill(still) {
  document.documentElement.classList.toggle("still", still);
  $("pause").setAttribute("aria-pressed", still);
}
// Storage throws when the browser blocks site data: the button then works for this page only.
try {
  setStill(localStorage.getItem("still") === "true");
} catch {}
$("pause").addEventListener("click", () => {
  const still = !document.documentElement.classList.contains("still");
  setStill(still);
  try {
    localStorage.setItem("still", still);
  } catch {}
});

start();
