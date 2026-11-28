import "./sql_activity.js";

async function mountSection(id, templatePath) {
  const response = await fetch(new URL(templatePath, import.meta.url));
  if (!response.ok) {
    throw new Error(`Could not load ${templatePath} (HTTP ${response.status})`);
  }
  const template = document.createElement("template");
  template.innerHTML = await response.text();
  document.getElementById(id).replaceChildren(template.content);
}

try {
  await mountSection(
    "surveyCharts",
    "../sections/survey_charts.html?v=survey-stories-2",
  );
  await import("./dashboard.js");
} catch (error) {
  const status = document.getElementById("dashboardStatus");
  status.textContent =
    "The survey charts could not load. Refresh the page to try again.";
  status.classList.add("status-error");
  console.error(error);
}

async function loadPanel(
  id,
  templatePath,
  modulePath,
  errorText,
  errorClass = "status status-error",
) {
  try {
    await mountSection(id, templatePath);
    await import(modulePath);
  } catch (error) {
    const message = document.createElement("p");
    message.className = errorClass;
    message.textContent = errorText;
    document.getElementById(id).replaceChildren(message);
    console.error(error);
  }
}

await loadPanel(
  "medicationWorkflow",
  "../sections/medication_workflow.html",
  "./database_operations.js",
  "The medication workflow could not load. Refresh the page to try again.",
  "status status-error operation-status",
);
await loadPanel(
  "dataValidation",
  "../sections/data_validation.html?v=validation-2",
  "./data_validation.js",
  "Database validation could not load. Refresh the page to try again.",
);
