"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const form = $("scholarshipForm");
  let csrf = null;
  let editingId = null;
  let rows = [];
  const listFields = new Set(["education_levels", "eligible_courses", "eligible_years", "eligible_states", "eligible_categories", "required_documents"]);
  const numberFields = new Set(["award_amount_value", "minimum_percentage", "minimum_cgpa", "cgpa_scale", "maximum_income"]);

  function message(text, error = false) {
    const node = $("status");
    node.textContent = text || "";
    node.dataset.state = error ? "error" : "info";
    node.setAttribute("role", error ? "alert" : "status");
  }

  async function api(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
    if (options.method && !["GET", "HEAD"].includes(options.method.toUpperCase())) {
      if (!csrf) csrf = (await fetch("/api/auth/csrf", { credentials: "same-origin" }).then((r) => r.json())).csrf_token;
      headers.set("X-CSRFToken", csrf);
    }
    const response = await fetch(path, { credentials: "same-origin", ...options, headers });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
  }

  function text(tag, value, className) {
    const node = document.createElement(tag);
    node.textContent = value == null ? "" : String(value);
    if (className) node.className = className;
    return node;
  }

  async function load() {
    const params = new URLSearchParams();
    if ($("searchInput").value.trim()) params.set("q", $("searchInput").value.trim());
    if ($("activeFilter").value !== "all") params.set("active", $("activeFilter").value);
    if ($("statusFilter") && $("statusFilter").value !== "all") params.set("status", $("statusFilter").value);
    try {
      const data = await api(`/api/admin/managed-scholarships?${params}`);
      rows = data.items;
      const counts=data.counts||{};
      $("catalogueCounts").textContent=`Total: ${counts.total??"—"} · Verified / Active: ${counts.verified_active??"—"} · Needs Review: ${counts.needs_review??"—"} · Rejected: ${counts.rejected??"—"} · Inactive or expired: ${counts.inactive_or_expired??"—"} · Demo: ${counts.demo??"—"}. Inactive and expired totals overlap statuses.`;
      renderRows();
      message(`${rows.length} stored record(s) loaded.`);
      return true;
    } catch (error) {
      rows = [];
      renderRows();
      message(`Could not load scholarships: ${error.message}`, true);
      return false;
    }
  }

  function renderRows() {
    const root = $("scholarshipRows");
    root.replaceChildren();
    if (!rows.length) {
      root.append(text("p", "No records match this search."));
      return;
    }
    for (const item of rows) {
      const card = document.createElement("article");
      card.className = "source-row";
      const details = document.createElement("div");
      details.append(text("strong", `${item.name} — ${item.provider}`));
      details.append(text("small", `#${item.id} · ${item.active ? "ACTIVE" : "INACTIVE"} · ${item.record_status} · Updated ${item.retrieved_at || "unknown"}`));
      const links = item.official_links || {};
      const destinations = ["details_url", "application_url"].map((key) => `${key}: ${links[key]?.available ? links[key].url : (item[key] ? "unverified" : "not published")}`).join(" · ");
      details.append(text("small", destinations));
      if (item.activation_reasons?.length) {
        const reasons = document.createElement("ul");
        reasons.setAttribute("aria-label", "Activation reasons");
        for (const reason of item.activation_reasons) reasons.append(text("li", reason));
        details.append(reasons);
      }
      const actions = document.createElement("div");
      actions.className = "model-actions";
      const edit = document.createElement("button");
      edit.className = "button button-outline";
      edit.type = "button";
      edit.textContent = "Edit";
      edit.addEventListener("click", () => editRecord(item.id));
      actions.append(edit);
      const toggle = document.createElement("button");
      toggle.className = "button button-outline";
      toggle.type = "button";
      toggle.textContent = item.active ? "Deactivate" : "Activate";
      toggle.disabled = !item.active && (item.record_status !== "verified" || !item.verification_evidence || (item.activation_reasons || []).length > 0);
      toggle.title = toggle.disabled ? (item.activation_reasons || []).join(" ") || "Edit and verify the record before activating it." : "";
      toggle.addEventListener("click", async () => {
        try {
          await api(`/api/admin/managed-scholarships/${item.id}/active`, { method: "PATCH", body: JSON.stringify({ active: !item.active }) });
          await load();
        } catch (error) { message(error.message, true); }
      });
      actions.append(toggle);
      const remove = document.createElement("button");
      remove.className = "button button-outline danger";
      remove.type = "button";
      remove.textContent = "Permanently Delete";
      remove.addEventListener("click", async () => {
        if (!window.confirm(`PERMANENT DELETION WARNING:\n\nAre you sure you want to permanently delete "${item.name}" (#${item.id}) from the database?\n\nThis operation is irreversible. The scholarship record and dependent items will be permanently erased. Unrelated student accounts will be preserved.`)) return;
        try {
          const result = await api(`/api/admin/managed-scholarships/${item.id}`, { method: "DELETE" });
          if (result.deleted !== true) throw new Error("The server did not confirm deletion.");
          const refreshed = await load();
          if (refreshed) message(`Scholarship #${item.id} was permanently deleted from the database.`);
          else message(`Scholarship #${item.id} was permanently deleted, but the list could not refresh. Use Refresh to reload.`, true);
        } catch (error) { message(`Could not delete scholarship #${item.id}: ${error.message}`, true); }
      });
      actions.append(remove);
      card.append(details, actions);
      root.append(card);
    }
  }

  async function editRecord(id) {
    try {
      const { item } = await api(`/api/admin/managed-scholarships/${id}`);
      editingId = id;
      $("formTitle").textContent = `Edit scholarship #${id}`;
      for (const control of form.elements) {
        if (!control.name) continue;
        const key = control.name;
        if (["source_checked", "education_eligibility_checked", "reuse_rights_confirmed", "evidence_url", "verification_note"].includes(key)) continue;
        if (control.type === "checkbox") control.checked = Boolean(item[key]);
        else control.value = listFields.has(key) && Array.isArray(item[key]) ? item[key].join("; ") : (item[key] ?? "");
      }
      form.elements.source_checked.checked = false;
      form.elements.education_eligibility_checked.checked = false;
      form.elements.reuse_rights_confirmed.checked = false;
      form.elements.evidence_url.value = "";
      form.elements.verification_note.value = "";
      window.scrollTo({ top: 0, behavior: "smooth" });
      message(`Editing #${id}. Changes withdraw prior verification unless you recheck the source and reuse rights before saving.`);
    } catch (error) { message(error.message, true); }
  }

  function payload() {
    const result = {};
    for (const control of form.elements) {
      if (!control.name) continue;
      if (control.type === "checkbox") result[control.name] = control.checked;
      else if (numberFields.has(control.name)) result[control.name] = control.value === "" ? null : Number(control.value);
      else if (listFields.has(control.name)) result[control.name] = control.value.split(";").map((v) => v.trim()).filter(Boolean);
      else result[control.name] = control.value.trim();
    }
    return result;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const body = payload();
    try {
      const result = await api(editingId ? `/api/admin/managed-scholarships/${editingId}` : "/api/admin/managed-scholarships", {
        method: editingId ? "PUT" : "POST", body: JSON.stringify(body),
      });
      const id = result.item.id;
      form.reset();
      form.elements.active.checked = false;
      editingId = null;
      $("formTitle").textContent = "Add scholarship";
      await load();
      message(`Scholarship #${id} saved${result.item.active ? " and published to the active database catalogue" : " as inactive"}. A verified database backup was created.`);
    } catch (error) { message(error.message, true); }
  });

  $("clearButton").addEventListener("click", () => {
    form.reset(); editingId = null; $("formTitle").textContent = "Add scholarship";
    form.elements.active.checked = false;
    message("Form cleared.");
  });
  $("refreshButton").addEventListener("click", load);
  $("activeFilter").addEventListener("change", load);
  if ($("statusFilter")) $("statusFilter").addEventListener("change", load);
  let searchTimer;
  $("searchInput").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(load, 180); });

  $("importForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const importForm = event.currentTarget;
    const file = importForm.elements.file.files[0];
    if (!file) return;
    const data = new FormData(); data.set("file", file);
    try {
      const result = await api("/api/admin/managed-scholarships/import", { method: "POST", body: data });
      const root = $("importResult"); root.replaceChildren();
      root.append(text("p", `Imported ${result.imported}; duplicates ${result.duplicates}; rejected ${result.rejected}.`));
      for (const item of result.errors) root.append(text("p", `Row ${item.row} (${item.code}): ${item.error}`, "notice"));
      root.append(text("p", `Verified backup: ${result.backup}`));
      importForm.reset();
      await load();
    } catch (error) { $("importResult").replaceChildren(text("p", error.message, "error-state")); }
  });

  load();
})();
