const tableHeaders = [
  ["item", "\u00cdtem"],
  ["name_description", "Nombre o descripci\u00f3n"],
  ["technical_description", "Descripci\u00f3n o ficha t\u00e9cnica"],
  ["quantity", "Cant"],
  ["sheet_analysis", "An\u00e1lisis de Ficha"],
  ["source_1_price", "Fuente 1 (Precio)"],
  ["source_2_price", "Fuente 2 (Precio)"],
  ["source_3_price", "Fuente 3 (Precio)"],
  ["optimistic_cost", "Costo Optimista"],
  ["moderate_cost", "Costo Moderado"],
  ["weighted_unit_cost", "COSTO PONDERADO UNIT"],
  ["weighted_total_cost", "COSTO PONDERADO TOTAL"],
  ["reference_ceiling_unit_price", "PRECIO REFERENCIA (TECHO) UNIT"],
  ["viability_margin", "Viabilidad / Margen"],
  ["source_summary_observations", "Resumen de Fuentes y Observaciones"],
];

const configProviderOrder = ["openai", "deepseek", "gemini", "claude"];

const state = {
  config: null,
  projects: [],
  activeConfigProvider: "openai",
};

const els = {
  health: document.getElementById("healthStatus"),
  defaultProviderStatus: document.getElementById("defaultProviderStatus"),
  projectForm: document.getElementById("projectForm"),
  projectName: document.getElementById("projectNameInput"),
  file: document.getElementById("fileInput"),
  provider: document.getElementById("providerSelect"),
  process: document.getElementById("processButton"),
  projectMessage: document.getElementById("projectMessage"),
  configTabs: document.getElementById("configTabs"),
  configApiKey: document.getElementById("configApiKey"),
  configModel: document.getElementById("configModel"),
  configBaseUrl: document.getElementById("configBaseUrl"),
  configWebSearch: document.getElementById("configWebSearch"),
  webSearchRow: document.getElementById("webSearchRow"),
  configSetDefault: document.getElementById("configSetDefault"),
  configNote: document.getElementById("configNote"),
  testConfigButton: document.getElementById("testConfigButton"),
  saveConfigButton: document.getElementById("saveConfigButton"),
  configMessage: document.getElementById("configMessage"),
  refresh: document.getElementById("refreshButton"),
  history: document.getElementById("historyList"),
  title: document.getElementById("resultTitle"),
  meta: document.getElementById("resultMeta"),
  export: document.getElementById("exportButton"),
  warnings: document.getElementById("warnings"),
  table: document.getElementById("resultTable"),
};

const processButtonHtml = els.process.innerHTML;
const saveButtonHtml = els.saveConfigButton.innerHTML;
const testButtonHtml = els.testConfigButton.innerHTML;

async function boot() {
  renderEmptyTable();
  await Promise.all([checkHealth(), loadConfig(), loadProjects()]);
}

async function checkHealth() {
  try {
    const health = await fetchJson("/api/health");
    els.health.textContent = health.ok ? "SQLite local activo" : "Sin conexion";
  } catch {
    els.health.textContent = "Servicio no disponible";
  }
}

async function loadConfig() {
  state.config = await fetchJson("/api/config");
  if (!configProviderOrder.includes(state.activeConfigProvider)) {
    state.activeConfigProvider = configProviderOrder[0];
  }
  renderConfigTabs();
  renderConfigForm();
  renderProjectProviderSelect();
  renderDefaultProviderStatus();
}

async function loadProjects() {
  const payload = await fetchJson("/api/projects");
  state.projects = payload.projects || [];
  renderProjectList(state.projects);
}

els.projectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!els.file.files.length) return;

  setProjectBusy(true);
  showProjectMessage("Procesando proyecto...", "");

  const formData = new FormData();
  formData.append("file", els.file.files[0]);
  formData.append("provider", els.provider.value);
  if (els.projectName.value.trim()) {
    formData.append("project_name", els.projectName.value.trim());
  }

  try {
    const response = await fetch("/api/projects", { method: "POST", body: formData });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || "No fue posible procesar el proyecto.");
    }
    const project = await response.json();
    renderProject(project);
    await loadProjects();
    showProjectMessage("Proyecto generado y guardado.", "success");
  } catch (error) {
    showProjectMessage(error.message, "error");
  } finally {
    setProjectBusy(false);
  }
});

els.refresh.addEventListener("click", loadProjects);

els.testConfigButton.addEventListener("click", async () => {
  setConfigBusy("test", true);
  showConfigMessage("Probando conexion...", "");
  try {
    const result = await fetchJson("/api/config/test", {
      method: "POST",
      body: JSON.stringify(buildConfigPayload(false)),
      headers: { "Content-Type": "application/json" },
    });
    showConfigMessage(result.message || "Conexion valida.", "success");
  } catch (error) {
    showConfigMessage(error.message, "error");
  } finally {
    setConfigBusy("test", false);
  }
});

els.saveConfigButton.addEventListener("click", async () => {
  setConfigBusy("save", true);
  showConfigMessage("Guardando configuracion...", "");
  try {
    state.config = await fetchJson("/api/config", {
      method: "POST",
      body: JSON.stringify(buildConfigPayload(true)),
      headers: { "Content-Type": "application/json" },
    });
    renderConfigTabs();
    renderConfigForm();
    renderProjectProviderSelect();
    renderDefaultProviderStatus();
    showConfigMessage("Configuracion guardada.", "success");
  } catch (error) {
    showConfigMessage(error.message, "error");
  } finally {
    setConfigBusy("save", false);
  }
});

function renderConfigTabs() {
  els.configTabs.innerHTML = "";
  for (const providerName of configProviderOrder) {
    const provider = state.config.providers[providerName];
    const button = document.createElement("button");
    button.type = "button";
    button.className = `tab-button ${providerName === state.activeConfigProvider ? "active" : ""}`;
    button.textContent = provider.label;
    button.addEventListener("click", () => {
      state.activeConfigProvider = providerName;
      renderConfigTabs();
      renderConfigForm();
      showConfigMessage("", "");
    });
    els.configTabs.appendChild(button);
  }
}

function renderConfigForm() {
  const provider = state.config.providers[state.activeConfigProvider];
  els.configApiKey.value = "";
  els.configApiKey.placeholder = provider.has_api_key
    ? `Guardada: ${provider.api_key_hint}`
    : "Pega aqui la API key";
  els.configModel.value = provider.model || "";
  els.configBaseUrl.value = provider.base_url || "";
  els.configSetDefault.checked = state.config.default_provider === provider.name;
  els.configNote.textContent = provider.notes || "";

  const webSearchEnabled = !!provider.options.web_search;
  const showWebSearch = provider.name === "openai" || provider.name === "gemini";
  els.webSearchRow.hidden = !showWebSearch;
  els.configWebSearch.checked = webSearchEnabled;

  els.configModel.innerHTML = "";
  for (const model of provider.models || []) {
    const option = document.createElement("option");
    option.value = model.id;
    option.textContent = model.label;
    if ((provider.model || "") === model.id) {
      option.selected = true;
    }
    els.configModel.appendChild(option);
  }
  if (![...els.configModel.options].some((option) => option.value === (provider.model || ""))) {
    const customOption = document.createElement("option");
    customOption.value = provider.model || "";
    customOption.textContent = provider.model || "Modelo actual";
    customOption.selected = true;
    els.configModel.appendChild(customOption);
  }
}

function renderProjectProviderSelect() {
  els.provider.innerHTML = "";
  const providers = Object.values(state.config.providers);
  for (const provider of providers) {
    const option = document.createElement("option");
    option.value = provider.name;
    option.textContent = provider.configured || provider.name === "demo"
      ? `${provider.label} (${provider.model})`
      : `${provider.label} - sin API key`;
    option.disabled = !provider.configured && provider.name !== "demo";
    if (provider.name === state.config.default_provider && !option.disabled) {
      option.selected = true;
    }
    els.provider.appendChild(option);
  }
  if (!els.provider.value) {
    els.provider.value = "demo";
  }
}

function renderDefaultProviderStatus() {
  const provider = state.config.providers[state.config.default_provider];
  if (!provider) return;
  els.defaultProviderStatus.textContent = `Default: ${provider.label}`;
}

function renderProjectList(projects) {
  els.history.innerHTML = "";
  if (!projects.length) {
    const empty = document.createElement("div");
    empty.className = "message";
    empty.textContent = "Todavia no hay proyectos guardados.";
    els.history.appendChild(empty);
    return;
  }

  for (const project of projects) {
    const button = document.createElement("button");
    button.className = "history-item";
    button.type = "button";
    button.addEventListener("click", () => openProject(project.id));

    const name = document.createElement("strong");
    name.textContent = project.name;

    const status = document.createElement("span");
    status.className = `status ${project.status === "failed" ? "failed" : ""}`;
    status.textContent = project.status;

    const meta = document.createElement("span");
    meta.textContent = `${project.provider} · ${project.provider_model || ""} · ${project.row_count || 0} filas`;

    const secondary = document.createElement("span");
    secondary.className = "secondary-line";
    secondary.textContent = `${project.filename} · ${formatDate(project.created_at)}`;

    button.append(name, status, meta, secondary);
    els.history.appendChild(button);
  }
}

async function openProject(projectId) {
  try {
    const project = await fetchJson(`/api/projects/${projectId}`);
    renderProject(project);
  } catch (error) {
    showProjectMessage(error.message, "error");
  }
}

function renderProject(project) {
  els.title.textContent = project.name || project.filename || "Tabla del proyecto";
  els.meta.textContent = `${project.provider} · ${project.provider_model || ""} · ${project.rows.length} filas · ${formatDate(project.created_at)}`;
  els.export.href = `/api/projects/${project.id}/export.xlsx`;
  els.export.classList.remove("disabled");
  els.export.setAttribute("aria-disabled", "false");
  renderWarnings(project.extraction_warnings || []);
  renderTable(project.rows || []);
}

function renderWarnings(warnings) {
  if (!warnings.length) {
    els.warnings.hidden = true;
    els.warnings.textContent = "";
    return;
  }
  els.warnings.hidden = false;
  els.warnings.textContent = warnings.join(" ");
}

function renderEmptyTable() {
  renderTable([]);
}

function renderTable(rows) {
  const thead = els.table.querySelector("thead");
  const tbody = els.table.querySelector("tbody");
  thead.innerHTML = "";
  tbody.innerHTML = "";

  const headRow = document.createElement("tr");
  for (const [, label] of tableHeaders) {
    const th = document.createElement("th");
    th.textContent = label;
    headRow.appendChild(th);
  }
  thead.appendChild(headRow);

  if (!rows.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = tableHeaders.length;
    cell.textContent = "Carga un archivo y procesa un proyecto para ver la matriz.";
    row.appendChild(cell);
    tbody.appendChild(row);
    return;
  }

  for (const item of rows) {
    const row = document.createElement("tr");
    for (const [key] of tableHeaders) {
      const td = document.createElement("td");
      td.textContent = item[key] || "";
      row.appendChild(td);
    }
    tbody.appendChild(row);
  }
}

function buildConfigPayload(includeSaveDefault) {
  const provider = state.activeConfigProvider;
  const payload = {
    provider,
    model: els.configModel.value.trim(),
    base_url: els.configBaseUrl.value.trim(),
    options: {},
  };

  const apiKey = els.configApiKey.value.trim();
  if (apiKey) {
    payload.api_key = apiKey;
  }
  if (provider === "openai" || provider === "gemini") {
    payload.options.web_search = els.configWebSearch.checked;
  }
  if (!Object.keys(payload.options).length) {
    delete payload.options;
  }
  if (includeSaveDefault) {
    payload.set_as_default = els.configSetDefault.checked;
  }
  return payload;
}

function setProjectBusy(isBusy) {
  els.process.disabled = isBusy;
  if (isBusy) {
    els.process.textContent = "Procesando...";
  } else {
    els.process.innerHTML = processButtonHtml;
  }
}

function setConfigBusy(kind, isBusy) {
  if (kind === "save") {
    els.saveConfigButton.disabled = isBusy;
    els.saveConfigButton.innerHTML = isBusy ? "Guardando..." : saveButtonHtml;
    return;
  }
  els.testConfigButton.disabled = isBusy;
  els.testConfigButton.innerHTML = isBusy ? "Probando..." : testButtonHtml;
}

function showProjectMessage(text, kind) {
  renderMessage(els.projectMessage, text, kind);
}

function showConfigMessage(text, kind) {
  renderMessage(els.configMessage, text, kind);
}

function renderMessage(target, text, kind) {
  target.hidden = !text;
  target.textContent = text;
  target.className = `message ${kind || ""}`;
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    if (typeof payload === "string") {
      throw new Error(payload || `Error ${response.status}`);
    }
    throw new Error(payload.detail || `Error ${response.status}`);
  }
  return payload;
}

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("es-CO", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(date);
}

boot();
