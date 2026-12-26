(() => {
  "use strict";

  const API_BASE = "/api/v1";
  const PAGE_SIZE = 25;
  const state = {
    apiKey: "",
    rows: [],
    offset: 0,
    total: 0,
    hasMore: false,
    filters: { q: "", status: "", severity: "", zone_id: "" },
    busy: false
  };

  const byId = (id) => document.getElementById(id);
  const elements = {
    accessPanel: byId("access-panel"),
    accessForm: byId("access-form"),
    apiKey: byId("api-key"),
    workspace: byId("workspace"),
    notice: byId("notice"),
    connection: byId("connection-indicator"),
    connectionLabel: byId("connection-label"),
    refresh: byId("refresh-button"),
    disconnect: byId("disconnect-button"),
    filterForm: byId("filter-form"),
    rows: byId("incident-rows"),
    empty: byId("empty-state"),
    loadMore: byId("load-more"),
    incidentForm: byId("incident-form"),
    submitIncident: byId("submit-incident"),
    exportButton: byId("export-button")
  };

  function showNotice(message, kind) {
    elements.notice.textContent = message;
    elements.notice.className = kind === "error" ? "notice error" : "notice";
    elements.notice.hidden = false;
  }

  function clearNotice() {
    elements.notice.textContent = "";
    elements.notice.hidden = true;
    elements.notice.className = "notice";
  }

  function setConnected(connected) {
    elements.accessPanel.hidden = connected;
    elements.workspace.hidden = !connected;
    elements.refresh.disabled = !connected;
    elements.disconnect.hidden = !connected;
    elements.connection.classList.toggle("connected", connected);
    elements.connectionLabel.textContent = connected ? "Connected to API" : "Not connected";
  }

  function currentQuery(includePaging) {
    const params = new URLSearchParams();
    Object.entries(state.filters).forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    if (includePaging) {
      params.set("limit", String(PAGE_SIZE));
      params.set("offset", String(state.offset));
    }
    return params.toString();
  }

  async function request(path, options) {
    const settings = options || {};
    const headers = new Headers(settings.headers || {});
    if (state.apiKey) headers.set("X-API-Key", state.apiKey);
    if (settings.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const response = await fetch(path, {
      method: settings.method || "GET",
      headers,
      body: settings.body,
      cache: "no-store",
      credentials: "same-origin"
    });
    if (!response.ok) {
      let message = "Request failed with HTTP " + response.status;
      try {
        const payload = await response.json();
        if (typeof payload.detail === "string") message = payload.detail;
      } catch (_) {
        // Keep the concise HTTP error when the body is not JSON.
      }
      if (response.status === 401) message = "API key rejected. Check the key and reconnect.";
      if (response.status === 503) message = "The API is not ready or production access is not configured.";
      throw new Error(message);
    }
    return response;
  }

  async function requestJson(path, options) {
    const response = await request(path, options);
    return response.json();
  }

  function setMetric(id, value) {
    byId(id).textContent = Number(value || 0).toLocaleString();
  }

  function renderOverview(overview, features) {
    setMetric("metric-total", overview.total_incidents);
    setMetric("metric-active", overview.active_incidents);
    setMetric("metric-resolved", overview.resolved_incidents);
    setMetric("metric-mapped", features.length);
    const zoneList = byId("zone-list");
    zoneList.replaceChildren();
    const zones = Array.isArray(overview.by_zone) ? overview.by_zone : [];
    if (!zones.length) {
      const item = document.createElement("li");
      item.className = "table-placeholder";
      item.textContent = "No zone identifiers are recorded.";
      zoneList.append(item);
    } else {
      zones.slice(0, 8).forEach((zone) => {
        const item = document.createElement("li");
        const name = document.createElement("span");
        const count = document.createElement("strong");
        name.className = "zone-name";
        count.className = "zone-count";
        name.textContent = zone.zone_id;
        count.textContent = Number(zone.incident_count).toLocaleString();
        item.append(name, count);
        zoneList.append(item);
      });
    }
    byId("last-updated").textContent = "Updated " + new Date().toLocaleTimeString();
  }

  function renderMap(features) {
    const svg = byId("incident-map");
    svg.replaceChildren();
    byId("map-count").textContent = features.length.toLocaleString() + " mapped records";
    if (!features.length) {
      const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", "450");
      label.setAttribute("y", "165");
      label.setAttribute("text-anchor", "middle");
      label.setAttribute("class", "map-empty-label");
      label.textContent = "No incidents contain coordinates";
      svg.append(label);
      return;
    }

    const coordinates = features.map((feature) => feature.geometry.coordinates);
    const longitudes = coordinates.map((pair) => Number(pair[0]));
    const latitudes = coordinates.map((pair) => Number(pair[1]));
    const minLon = Math.min.apply(null, longitudes);
    const maxLon = Math.max.apply(null, longitudes);
    const minLat = Math.min.apply(null, latitudes);
    const maxLat = Math.max.apply(null, latitudes);
    const lonRange = maxLon - minLon || 0.01;
    const latRange = maxLat - minLat || 0.01;
    const left = 48;
    const right = 852;
    const top = 32;
    const bottom = 286;

    for (let index = 1; index < 5; index += 1) {
      const x = left + ((right - left) * index) / 5;
      const y = top + ((bottom - top) * index) / 5;
      const vertical = document.createElementNS("http://www.w3.org/2000/svg", "line");
      vertical.setAttribute("x1", String(x));
      vertical.setAttribute("x2", String(x));
      vertical.setAttribute("y1", String(top));
      vertical.setAttribute("y2", String(bottom));
      vertical.setAttribute("class", "map-axis");
      const horizontal = document.createElementNS("http://www.w3.org/2000/svg", "line");
      horizontal.setAttribute("x1", String(left));
      horizontal.setAttribute("x2", String(right));
      horizontal.setAttribute("y1", String(y));
      horizontal.setAttribute("y2", String(y));
      horizontal.setAttribute("class", "map-axis");
      svg.append(vertical, horizontal);
    }

    features.forEach((feature, index) => {
      const pair = feature.geometry.coordinates;
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      const x = left + ((Number(pair[0]) - minLon) / lonRange) * (right - left);
      const y = bottom - ((Number(pair[1]) - minLat) / latRange) * (bottom - top);
      const severity = Number(feature.properties.severity || 1);
      circle.setAttribute("cx", String(x));
      circle.setAttribute("cy", String(y));
      circle.setAttribute("r", String(Math.min(10, 4 + severity)));
      circle.setAttribute("class", "map-point" + (severity >= 4 ? " severity-high" : severity === 3 ? " severity-medium" : ""));
      circle.setAttribute("tabindex", "0");
      circle.setAttribute("role", "img");
      circle.setAttribute("aria-label", String(feature.properties.title || "Incident") + ", severity " + severity);
      const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
      title.textContent = String(feature.properties.title || "Incident") + " · " + String(feature.properties.zone_id || "No zone");
      circle.append(title);
      svg.append(circle);
    });
  }

  function appendCell(row, value, className) {
    const cell = document.createElement("td");
    if (className) cell.className = className;
    cell.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
    row.append(cell);
    return cell;
  }

  function statusLabel(value) {
    return String(value).replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  function addAction(cell, incident, nextStatus, label, warning) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "action-button" + (warning ? " warning" : "");
    button.textContent = label;
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await requestJson(API_BASE + "/incidents/" + encodeURIComponent(incident.id) + "/status", {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus })
        });
        showNotice("Incident status updated to " + statusLabel(nextStatus) + ".", "success");
        await loadDashboard(true);
      } catch (error) {
        showNotice(error.message, "error");
        button.disabled = false;
      }
    });
    cell.append(button);
  }

  async function showHistory(incident) {
    const dialog = byId("history-dialog");
    const list = byId("history-list");
    byId("history-title").textContent = incident.title;
    byId("history-subtitle").textContent = "Incident ID: " + incident.id;
    list.replaceChildren();
    const loading = document.createElement("li");
    loading.textContent = "Loading event history...";
    list.append(loading);
    dialog.showModal();

    try {
      const events = await requestJson(
        API_BASE + "/incidents/" + encodeURIComponent(incident.id) + "/events?limit=100&offset=0"
      );
      list.replaceChildren();
      if (!events.length) {
        const empty = document.createElement("li");
        empty.textContent = "No event records are available.";
        list.append(empty);
        return;
      }
      events.forEach((event) => {
        const item = document.createElement("li");
        const title = document.createElement("strong");
        const detail = document.createElement("span");
        const time = document.createElement("time");
        title.className = "history-event-title";
        detail.className = "history-event-detail";
        time.className = "history-event-time";
        title.textContent = event.event_type === "created" ? "Incident created" : "Status changed";
        detail.textContent = event.event_type === "created"
          ? "Initial status: " + statusLabel(event.to_status)
          : "From " + statusLabel(event.from_status) + " to " + statusLabel(event.to_status);
        time.dateTime = event.occurred_at;
        time.textContent = new Date(event.occurred_at).toLocaleString();
        item.append(title, detail, time);
        list.append(item);
      });
    } catch (error) {
      list.replaceChildren();
      const failure = document.createElement("li");
      failure.textContent = error.message;
      list.append(failure);
      showNotice(error.message, "error");
    }
  }

  function renderRows() {
    elements.rows.replaceChildren();
    elements.empty.hidden = state.rows.length > 0;
    if (!state.rows.length) {
      const placeholder = document.createElement("tr");
      const cell = appendCell(placeholder, "No matching incidents.", "table-placeholder");
      cell.colSpan = 7;
      elements.rows.append(placeholder);
    } else {
      state.rows.forEach((incident) => {
        const row = document.createElement("tr");
        const incidentCell = document.createElement("td");
        const name = document.createElement("span");
        const description = document.createElement("span");
        name.className = "incident-name";
        description.className = "incident-description";
        name.textContent = incident.title;
        description.textContent = incident.description || "No description supplied";
        incidentCell.append(name, description);
        row.append(incidentCell);
        appendCell(row, statusLabel(incident.category));
        const severityCell = appendCell(row, "Level " + incident.severity);
        const severityPill = document.createElement("span");
        severityPill.className = "severity-pill severity-" + incident.severity;
        severityPill.textContent = "L" + incident.severity;
        severityCell.replaceChildren(severityPill);
        appendCell(row, incident.zone_id);
        const statusCell = appendCell(row, statusLabel(incident.status));
        const statusPill = document.createElement("span");
        statusPill.className = "status-pill status-" + incident.status;
        statusPill.textContent = statusLabel(incident.status);
        statusCell.replaceChildren(statusPill);
        const reported = incident.reported_at ? new Date(incident.reported_at).toLocaleString() : "—";
        appendCell(row, reported);
        const actionCell = document.createElement("td");
        actionCell.className = "action-cell";
        const historyButton = document.createElement("button");
        historyButton.type = "button";
        historyButton.className = "action-button";
        historyButton.textContent = "History";
        historyButton.addEventListener("click", () => showHistory(incident));
        actionCell.append(historyButton);
        if (incident.status === "open") {
          addAction(actionCell, incident, "acknowledged", "Acknowledge");
          addAction(actionCell, incident, "false_alarm", "False alarm", true);
        } else if (incident.status === "acknowledged") {
          addAction(actionCell, incident, "dispatched", "Dispatch");
          addAction(actionCell, incident, "resolved", "Resolve");
          addAction(actionCell, incident, "false_alarm", "False alarm", true);
        } else if (incident.status === "dispatched") {
          addAction(actionCell, incident, "resolved", "Resolve");
          addAction(actionCell, incident, "false_alarm", "False alarm", true);
        } else {
          const terminal = document.createElement("span");
          terminal.textContent = "Terminal status";
          actionCell.append(terminal);
        }
        row.append(actionCell);
        elements.rows.append(row);
      });
    }
    byId("result-count").textContent = state.total.toLocaleString() + " matching incident(s)";
    byId("page-summary").textContent = state.rows.length.toLocaleString() + " of " + state.total.toLocaleString() + " loaded";
    elements.loadMore.hidden = !state.hasMore;
    elements.loadMore.disabled = state.busy;
  }

  async function loadIncidents(reset) {
    if (reset) {
      state.offset = 0;
      state.rows = [];
    }
    const query = currentQuery(false);
    const params = new URLSearchParams(query);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(state.offset));
    const response = await request(API_BASE + "/incidents?" + params.toString());
    const items = await response.json();
    state.rows = reset ? items : state.rows.concat(items);
    state.offset += items.length;
    state.total = Number(response.headers.get("X-Total-Count") || state.rows.length);
    state.hasMore = response.headers.get("X-Has-More") === "true";
    renderRows();
  }

  async function loadDashboard(resetList) {
    if (state.busy) return;
    state.busy = true;
    elements.refresh.disabled = true;
    elements.loadMore.disabled = true;
    try {
      const results = await Promise.all([
        requestJson(API_BASE + "/overview"),
        requestJson(API_BASE + "/twin/snapshot")
      ]);
      renderOverview(results[0], results[1].features || []);
      renderMap(results[1].features || []);
      await loadIncidents(Boolean(resetList));
      clearNotice();
    } finally {
      state.busy = false;
      elements.refresh.disabled = false;
      elements.loadMore.disabled = false;
    }
  }

  async function connect() {
    state.apiKey = elements.apiKey.value.trim();
    setConnected(true);
    try {
      await loadDashboard(true);
      if (state.apiKey) sessionStorage.setItem("pulse.apiKey", state.apiKey);
      else sessionStorage.removeItem("pulse.apiKey");
      showNotice("Connected. Incident records are ready.", "success");
    } catch (error) {
      state.apiKey = "";
      sessionStorage.removeItem("pulse.apiKey");
      setConnected(false);
      showNotice(error.message, "error");
    }
  }

  function disconnect() {
    state.apiKey = "";
    elements.apiKey.value = "";
    sessionStorage.removeItem("pulse.apiKey");
    const historyDialog = byId("history-dialog");
    if (historyDialog.open) historyDialog.close();
    setConnected(false);
    state.rows = [];
    state.offset = 0;
    state.total = 0;
    elements.rows.replaceChildren();
    showNotice("Disconnected. The API key was cleared from this browser tab.", "success");
  }

  function readFilters() {
    state.filters = {
      q: byId("filter-search").value.trim(),
      status: byId("filter-status").value,
      severity: byId("filter-severity").value,
      zone_id: byId("filter-zone").value.trim()
    };
  }

  async function downloadCsv() {
    try {
      const query = currentQuery(false);
      const response = await request(API_BASE + "/incidents/export.csv" + (query ? "?" + query : ""));
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = "pulse-incidents.csv";
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(objectUrl);
      showNotice("CSV export prepared for the current filters.", "success");
    } catch (error) {
      showNotice(error.message, "error");
    }
  }

  async function createIncident(event) {
    event.preventDefault();
    const form = elements.incidentForm;
    const data = new FormData(form);
    const latitudeText = String(data.get("latitude") || "").trim();
    const longitudeText = String(data.get("longitude") || "").trim();
    if ((latitudeText === "") !== (longitudeText === "")) {
      showNotice("Provide both latitude and longitude, or leave both empty.", "error");
      return;
    }
    const payload = {
      title: String(data.get("title") || "").trim(),
      category: String(data.get("category")),
      severity: Number(data.get("severity")),
      zone_id: String(data.get("zone_id") || "").trim() || null,
      description: String(data.get("description") || "").trim()
    };
    if (latitudeText !== "") {
      payload.latitude = Number(latitudeText);
      payload.longitude = Number(longitudeText);
    }
    elements.submitIncident.disabled = true;
    try {
      const created = await requestJson(API_BASE + "/incidents", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      form.reset();
      byId("incident-severity").value = "3";
      showNotice("Incident " + created.id + " created successfully.", "success");
      await loadDashboard(true);
    } catch (error) {
      showNotice(error.message, "error");
    } finally {
      elements.submitIncident.disabled = false;
    }
  }

  elements.accessForm.addEventListener("submit", (event) => {
    event.preventDefault();
    connect();
  });
  elements.disconnect.addEventListener("click", disconnect);
  elements.refresh.addEventListener("click", () => loadDashboard(true).catch((error) => showNotice(error.message, "error")));
  elements.filterForm.addEventListener("submit", (event) => {
    event.preventDefault();
    readFilters();
    loadDashboard(true).catch((error) => showNotice(error.message, "error"));
  });
  byId("clear-filters").addEventListener("click", () => {
    elements.filterForm.reset();
    readFilters();
    loadDashboard(true).catch((error) => showNotice(error.message, "error"));
  });
  elements.loadMore.addEventListener("click", () => loadDashboard(false).catch((error) => showNotice(error.message, "error")));
  elements.incidentForm.addEventListener("submit", createIncident);
  elements.exportButton.addEventListener("click", downloadCsv);
  byId("close-history").addEventListener("click", () => byId("history-dialog").close());

  const savedKey = sessionStorage.getItem("pulse.apiKey");
  if (savedKey) {
    elements.apiKey.value = savedKey;
    connect();
  }
})();