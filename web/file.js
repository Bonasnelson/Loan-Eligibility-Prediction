"use strict";

// Uses $, el, ask from app.js, which runs after this file.
const FILE_LIMIT = 5_000_000;
let choice = 0; // goes up when the file changes, so a late answer for an old file is dropped

function clearFile() {
  choice++;
  $("file-result").hidden = true;
  $("file-error").textContent = "";
  $("file-said").textContent = "";
  $("refused").querySelector("tbody").replaceChildren();
  URL.revokeObjectURL($("download").href);
  $("download").removeAttribute("href");
}

function showScores(reply) {
  const skipped = reply.rows - reply.scored;
  $("file-said").textContent = `${reply.scored.toLocaleString()} of ${reply.rows.toLocaleString()} rows scored, ` +
    `${reply.higher_risk.toLocaleString()} of them higher risk` +
    (skipped ? `. ${skipped.toLocaleString()} not scored` : "");
  $("download").href = URL.createObjectURL(new Blob([reply.csv], { type: "text/csv" }));
  $("refused").hidden = !skipped;
  $("refused-title").textContent = skipped > reply.problems.length
    ? `First ${reply.problems.length} rows not scored. The download lists all` : "Rows not scored";
  $("refused").querySelector("tbody").append(...reply.problems.map((problem) =>
    el("tr", {}, el("td", {}, String(problem.row)), el("td", {}, problem.reason))));
  $("file-result").hidden = false;
}

async function scoreFile(event) {
  event.preventDefault();
  clearFile();
  const sent = choice;
  const file = $("file").files[0];
  if (!file || file.size > FILE_LIMIT) {
    $("file-error").textContent = file ? "The file is larger than 5 MB" : "Choose a CSV file";
    $("file").focus();
    return;
  }
  const button = $("file-form").querySelector("button");
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    // Read first: a file saved again since it was chosen cannot be read, and that is not the server's fault.
    const body = await file.arrayBuffer().catch(() => {
      throw new Error("The file changed or cannot be read. Choose it again");
    });
    const { response, reply } = await ask("/api/score-file",
      { method: "POST", headers: { "Content-Type": "text/csv" }, body });
    if (choice !== sent) return;
    if (response.ok) showScores(reply);
    else $("file-error").textContent = reply.message;
  } catch (error) {
    if (choice === sent) $("file-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

function startFile(fields) {
  $("columns").append(...fields.map((field) => el("li", {}, field.name)));
  $("file-form").addEventListener("submit", scoreFile);
  $("file").addEventListener("change", clearFile);
}
