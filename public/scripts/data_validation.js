import { requestAPI } from "./api.js";

const form = document.getElementById("validationForm");
const exercise = document.getElementById("validationExercise");
const run = document.getElementById("validationRun");
const status = document.getElementById("validationStatus");
const results = document.getElementById("validationResults");
const source = document.getElementById("validationSource");
const outputs = document.getElementById("validationOutputs");
const numberFormat = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 6,
});

function setStatus(area, message, isError = false) {
  area.textContent = message;
  area.hidden = !message;
  area.classList.toggle("status-error", isError);
}

function element(tag, value) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  return node;
}

function formatValue(value) {
  if (value === null) return "NULL";
  if (typeof value === "number") return numberFormat.format(value);
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return Array.isArray(value) ? JSON.stringify(value) : String(value);
}

function resultDetails(output) {
  const details = element("details");
  details.className = "validation-output";
  const description = output.columns.length
    ? output.columns.map((column) => column.replaceAll("_", " ")).join(", ")
    : "PostgreSQL messages";
  const label =
    output.label ?? `Statement ${output.statement} · ${description}`;
  details.append(element("summary", label));
  if (output.sql) details.append(element("pre", output.sql));
  for (const notice of output.notices) details.append(element("pre", notice));
  if (!output.columns.length) return details;
  if (!output.rows.length) {
    details.append(element("p", "No rows returned."));
    return details;
  }

  const scroll = element("div");
  scroll.className = "validation-table-scroll";
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", label);
  const table = element("table");
  table.className = "validation-table";
  const header = table.createTHead().insertRow();
  for (const column of output.columns) {
    const heading = element("th", column.replaceAll("_", " "));
    heading.scope = "col";
    header.append(heading);
  }

  const body = table.createTBody();
  for (const row of output.rows) {
    const line = body.insertRow();
    for (const value of row) line.insertCell().textContent = formatValue(value);
  }
  scroll.append(table);
  details.append(scroll);
  if (output.truncated)
    details.append(
      element("p", `Showing the first ${output.rows.length} rows`),
    );
  return details;
}

exercise.addEventListener("change", () => {
  results.hidden = true;
  setStatus(status, "");
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (run.disabled) return;
  const label = exercise.selectedOptions[0].textContent;
  run.disabled = true;
  exercise.disabled = true;
  results.hidden = true;
  setStatus(status, "Running validation in PostgreSQL…");
  try {
    const data = await requestAPI(
      `validation/${exercise.value}`,
      `Validation · ${label}`,
      { method: "POST" },
    );
    source.textContent = data.source ?? `database/validation/${data.file}`;
    outputs.replaceChildren(...data.outputs.map(resultDetails));
    const firstResult = outputs.querySelector("details");
    if (firstResult) firstResult.open = true;
    results.hidden = false;
    setStatus(
      status,
      data.summary ?? `${data.statements_executed} statements executed`,
    );
  } catch (error) {
    setStatus(status, error.message, true);
  } finally {
    exercise.disabled = false;
    run.disabled = false;
  }
});

run.disabled = false;

const crudActions = document.getElementById("participantCrudActions");
const crudStatus = document.getElementById("participantCrudStatus");
const crudResults = document.getElementById("participantCrudResults");
const crudSource = document.getElementById("participantCrudSource");
const crudOutputs = document.getElementById("participantCrudOutputs");
const crudButtons = [...crudActions.querySelectorAll("button[data-crud-step]")];
const proofs = new Map();

for (const button of crudButtons) {
  button.disabled = false;
  button.addEventListener("click", async () => {
    if (button.disabled) return;
    const step = button.dataset.crudStep;
    for (const control of crudButtons) control.disabled = true;
    setStatus(crudStatus, "Running step in PostgreSQL…");
    try {
      const data = await requestAPI(
        `validation/participant-${step}`,
        `Participant CRUD · ${button.textContent}`,
        { method: "POST" },
      );
      const proof = data.outputs.map((output) => {
        const details = resultDetails(output);
        details.open = true;
        return details;
      });
      if (step === "insert") proofs.clear();
      proofs.set(step, proof);
      crudSource.textContent = data.source;
      crudOutputs.replaceChildren(
        ...crudButtons.flatMap((control) => proofs.get(control.dataset.crudStep) ?? []),
      );
      crudResults.hidden = false;
      setStatus(crudStatus, data.summary ?? "Step completed in PostgreSQL.");
    } catch (error) {
      setStatus(crudStatus, error.message, true);
    } finally {
      for (const control of crudButtons) control.disabled = false;
    }
  });
}
