"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  let csrfToken = null;
  let currentMailEnabled = false;

  async function api(path, options = {}) {
    if (!csrfToken) {
      const res = await fetch("/api/auth/csrf", { credentials: "same-origin" });
      if (res.ok) csrfToken = (await res.json()).csrf_token;
    }
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (csrfToken) headers["X-CSRFToken"] = csrfToken;
    const response = await fetch(path, { credentials: "same-origin", ...options, headers });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  function message(msg, isError = false) {
    const el = $("actionStatus");
    if (!el) return;
    el.textContent = msg;
    el.style.color = isError ? "var(--red, #b91c1c)" : "var(--forest, #134e40)";
  }

  function esc(str) {
    if (str == null) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function loadOverview() {
    try {
      const data = await api("/api/admin/notifications/overview");
      const m = data.metrics || {};

      if ($("mTotalUsers")) $("mTotalUsers").textContent = m.total_registered_users ?? 0;
      if ($("mStudentsFoot")) $("mStudentsFoot").textContent = `Students: ${m.total_registered_students ?? 0}`;
      if ($("mValidEmails")) $("mValidEmails").textContent = m.users_with_valid_emails ?? 0;
      if ($("mActiveAccounts")) $("mActiveAccounts").textContent = m.users_with_verified_emails ?? 0;
      if ($("mEnabledUsers")) $("mEnabledUsers").textContent = m.users_enabled_notifications ?? 0;
      if ($("mOptedOut")) $("mOptedOut").textContent = m.users_opted_out ?? 0;

      if ($("mPending")) $("mPending").textContent = m.pending ?? 0;
      if ($("mProcessing")) $("mProcessing").textContent = m.processing ?? 0;
      if ($("mSent")) $("mSent").textContent = m.sent ?? 0;
      if ($("mRetryScheduled")) $("mRetryScheduled").textContent = m.retry_scheduled ?? 0;
      if ($("mFailed")) $("mFailed").textContent = m.failed ?? 0;
      if ($("mDups")) $("mDups").textContent = m.duplicates_prevented ?? 0;

      currentMailEnabled = Boolean(data.mail_enabled);
      if ($("mMailEnabled")) {
        $("mMailEnabled").textContent = currentMailEnabled ? "LIVE (Active)" : "PAUSED (Dry-Run)";
        $("mMailEnabled").style.color = currentMailEnabled ? "#059669" : "#d97706";
      }

      const prov = data.provider_status || {};
      if ($("mProviderFoot")) {
        $("mProviderFoot").textContent = `Provider: ${prov.provider || "mock"} · ${prov.available ? "Authenticated" : "Not connected"}`;
      }

      if (data.categories) {
        if ($("catSaved")) $("catSaved").checked = data.categories.saved_scholarships ?? true;
        if ($("catReminders")) $("catReminders").checked = data.categories.deadline_reminders ?? true;
        if ($("catStatus")) $("catStatus").checked = data.categories.status_updates ?? true;
        if ($("catMatches")) $("catMatches").checked = data.categories.new_matches ?? true;
        if ($("catDeadlineChanges")) $("catDeadlineChanges").checked = data.categories.deadline_changes ?? true;
      }
    } catch (err) {
      message("Could not load notification metrics: " + err.message, true);
    }
  }

  async function loadPendingJobs() {
    const root = $("pendingJobsList");
    if (!root) return;
    try {
      const data = await api("/api/admin/notifications/pending-jobs");
      const jobs = data.jobs || [];
      if ($("pendingJobsCount")) $("pendingJobsCount").textContent = jobs.length;
      if (!jobs.length) {
        root.innerHTML = "<p class='note'>Queue is clear. Zero pending or retry-scheduled emails.</p>";
        return;
      }
      root.innerHTML = `
        <table style="width:100%;font-size:12px;border-collapse:collapse;">
          <thead>
            <tr style="text-align:left;border-bottom:1px solid #dbe5dc;color:#134e40;">
              <th style="padding:6px;">ID</th>
              <th style="padding:6px;">Type</th>
              <th style="padding:6px;">Recipient</th>
              <th style="padding:6px;">Status</th>
              <th style="padding:6px;">Attempts</th>
              <th style="padding:6px;">Next Retry / Lock</th>
              <th style="padding:6px;">Last Reason</th>
            </tr>
          </thead>
          <tbody>
            ${jobs.map(j => `
              <tr style="border-bottom:1px solid #f0f0f0;">
                <td style="padding:6px;"><code>#${j.id}</code></td>
                <td style="padding:6px;">${esc(j.type)}</td>
                <td style="padding:6px;"><code>${esc(j.recipient)}</code></td>
                <td style="padding:6px;"><span style="font-weight:600;color:${j.status === 'retry_scheduled' ? '#d97706' : '#2563eb'};">${esc(j.status)}</span></td>
                <td style="padding:6px;">${j.attempts}</td>
                <td style="padding:6px;">${esc(j.next_retry_at ? j.next_retry_at.slice(11,19) : j.locked_at ? 'Locked ' + j.locked_at.slice(11,19) : 'Immediate')}</td>
                <td style="padding:6px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(j.last_error || 'None')}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;
    } catch (err) {
      root.innerHTML = `<p class="error-state">Error loading queue: ${esc(err.message)}</p>`;
    }
  }

  async function loadAuditLog() {
    const root = $("auditLogList");
    if (!root) return;
    try {
      const data = await api("/api/admin/notifications/audits");
      const audits = data.audits || [];
      if (!audits.length) {
        root.innerHTML = "<p class='note'>No administrative actions logged yet.</p>";
        return;
      }
      root.innerHTML = audits.map(a => `
        <div style="padding:6px 0;border-bottom:1px solid #f0f0f0;font-size:12px;">
          <span style="font-weight:600;color:#134e40;">[${esc(a.action)}]</span>
          <span style="color:#627668;">by <code>${esc(a.actor_id)}</code> from IP <code>${esc(a.ip_address)}</code> at ${esc(a.created_at ? a.created_at.replace('T', ' ').slice(0, 19) : '')}</span>
          <div style="font-family:monospace;font-size:11px;color:#444;margin-top:2px;">${esc(JSON.stringify(a.details))}</div>
        </div>
      `).join('');
    } catch (err) {
      root.innerHTML = `<p class="error-state">Error loading audit trail: ${esc(err.message)}</p>`;
    }
  }

  async function runDiagnostic() {
    message("Running SMTP diagnostic check…");
    const panel = $("diagnosticPanel");
    const content = $("diagContent");
    if (panel) panel.style.display = "block";
    if (content) content.innerHTML = "<p class='note'>Connecting and verifying SMTP server authentication…</p>";

    try {
      const data = await api("/api/admin/notifications/diagnostic", { method: "POST", body: "{}" });
      const d = data.diagnostic || {};
      const isOk = d.available === true;
      if (content) {
        content.innerHTML = `
          <div style="padding:10px 14px;border-radius:6px;background:${isOk ? '#ecfdf5' : '#fef2f2'};border:1px solid ${isOk ? '#a7f3d0' : '#fecaca'};margin-bottom:10px;">
            <strong style="color:${isOk ? '#065f46' : '#991b1b'};font-size:14px;">
              ${isOk ? '✓ SMTP Configuration Verified & Connected' : '✗ SMTP Connection Check Failed'}
            </strong>
            <p style="margin:4px 0 0;font-size:13px;color:#374151;">${esc(data.message || d.message)}</p>
          </div>
          <table style="width:100%;font-size:12px;border-collapse:collapse;">
            <tr><td style="padding:3px 0;width:160px;color:#666;">Provider Type:</td><td><strong>${esc(d.provider)}</strong></td></tr>
            <tr><td style="padding:3px 0;color:#666;">SMTP Host:</td><td><code>${esc(d.host || '[None]')}</code>:${esc(d.port || '')}</td></tr>
            <tr><td style="padding:3px 0;color:#666;">Global Sending (MAIL_ENABLED):</td><td><strong>${data.mail_enabled ? 'True (Live)' : 'False (Paused)'}</strong></td></tr>
            <tr><td style="padding:3px 0;color:#666;">Security / Privacy:</td><td>Credentials sanitized. Passwords are never returned over API or UI.</td></tr>
          </table>
          <p style="margin-top:10px;font-size:11px;color:#627668;font-style:italic;">${esc(data.smtp_acceptance_note)}</p>
        `;
      }
      message(isOk ? "SMTP diagnostic succeeded." : "SMTP diagnostic reported an issue.", !isOk);
      await loadAuditLog();
    } catch (err) {
      if (content) content.innerHTML = `<p class="error-state">Diagnostic failed: ${esc(err.message)}</p>`;
      message("Diagnostic error: " + err.message, true);
    }
  }

  async function sendAdminTestEmail() {
    if (!confirm("Send a test email to your registered administrator email address?")) return;
    message("Sending test email to administrator…");
    try {
      const res = await api("/api/admin/notifications/send-admin-test", { method: "POST", body: "{}" });
      if (res.success) {
        message(`Admin test email sent successfully to ${res.recipient} (Provider: ${res.provider}, MsgID: ${res.message_id || 'mock'}).`);
      } else {
        message(`Test email dispatch reported failure: ${res.error}`, true);
      }
      await refreshAll();
    } catch (err) {
      message("Failed to send test email: " + err.message, true);
    }
  }

  async function loadRecipientsAudit() {
    const sumRoot = $("recipientsAuditSummary");
    const listRoot = $("recipientsList");
    if (!sumRoot) return;
    try {
      const data = await api("/api/admin/notifications/eligible-recipients");
      const cats = data.category_eligibility || {};
      sumRoot.innerHTML = `
        <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:12px;">
          <div style="background:#f1f6f1;border:1px solid #dbe5dc;padding:10px 14px;border-radius:6px;">
            <strong>Total Registered Students:</strong> ${data.total_registered_students}
          </div>
          <div style="background:#e8f4ec;border:1px solid #c2e0cd;padding:10px 14px;border-radius:6px;color:#0d6e49;">
            <strong>Eligible Valid Students:</strong> ${data.eligible_students_count}
          </div>
          <div style="background:#fdf2f2;border:1px solid #fbd5d5;padding:10px 14px;border-radius:6px;color:#9b1c1c;">
            <strong>Excluded / Test Accounts:</strong> ${data.excluded_students_count}
          </div>
        </div>
        <div style="font-size:13px;color:#2e4436;background:#fbfdfa;border:1px solid #dbe5dc;padding:10px 14px;border-radius:6px;">
          <strong>Per-Category Recipient Opt-In Breakdown:</strong><br>
          • Saved Scholarship Confirmations: <strong>${cats.saved_scholarships ?? 0} students</strong><br>
          • Deadline Reminders: <strong>${cats.deadline_reminders ?? 0} students</strong><br>
          • Application Status Updates: <strong>${cats.status_updates ?? 0} students</strong><br>
          • New Matching Scholarship Alerts: <strong>${cats.new_matches ?? 0} students</strong><br>
          • Deadline Change Alerts: <strong>${cats.deadline_changes ?? 0} students</strong>
        </div>
      `;

      const eligible = data.eligible_students || [];
      const excluded = data.excluded_students || [];
      listRoot.innerHTML = `
        <details style="margin-top:12px;">
          <summary style="cursor:pointer;font-weight:600;color:#134e40;">View Audited Student Accounts (${eligible.length} eligible, ${excluded.length} excluded)</summary>
          <div style="margin-top:10px;font-size:12px;">
            <h4 style="margin:8px 0 4px;color:#0d6e49;">Eligible Real Student Accounts:</h4>
            ${eligible.length ? eligible.map(s => `<div style="padding:4px 0;border-bottom:1px solid #f0f0f0;">• Masked: <code>${esc(s.masked_email)}</code> | Saved Alerts: ${s.saved_scholarships_enabled ? '✓' : '✗'} | Reminders: ${s.deadline_reminders_enabled ? '✓' : '✗'} | Status: ${s.status_updates_enabled ? '✓' : '✗'}</div>`).join('') : '<p class="note">None</p>'}
            <h4 style="margin:12px 0 4px;color:#b91c1c;">Excluded Synthetic / Inactive Accounts:</h4>
            ${excluded.length ? excluded.map(s => `<div style="padding:4px 0;color:#666;">• <code>${esc(s.masked_email || s.email)}</code> — Reason: ${esc(s.reason)}</div>`).join('') : '<p class="note">None</p>'}
          </div>
        </details>
      `;
    } catch (err) {
      if (sumRoot) sumRoot.innerHTML = `<p class="error-state">Could not load student audit: ${esc(err.message)}</p>`;
    }
  }

  async function saveCategories() {
    message("Saving category switches…");
    try {
      const payload = {
        saved_scholarships: $("catSaved")?.checked ?? true,
        deadline_reminders: $("catReminders")?.checked ?? true,
        status_updates: $("catStatus")?.checked ?? true,
        new_matches: $("catMatches")?.checked ?? true,
        deadline_changes: $("catDeadlineChanges")?.checked ?? true,
      };
      const res = await api("/api/admin/notifications/categories", { method: "POST", body: JSON.stringify(payload) });
      message(res.message);
      await loadRecipientsAudit();
      await loadAuditLog();
    } catch (err) {
      message("Failed to save category switches: " + err.message, true);
    }
  }

  async function loadUpcoming() {
    const root = $("upcomingRemindersList");
    root.innerHTML = "<p class='note'>Loading upcoming reminders…</p>";
    try {
      const data = await api("/api/admin/notifications/scheduled-preview");
      const items = data.upcoming_reminders || [];
      if (!items.length) {
        root.innerHTML = "<p class='note'>No upcoming deadlines in the next 30 days.</p>";
        return;
      }
      root.innerHTML = items.map((item) => `
        <article class="source-row" style="margin-bottom:10px;">
          <div>
            <strong>${esc(item.name)} — ${esc(item.provider)}</strong>
            <small>Deadline: <strong>${esc(item.deadline)}</strong> (${item.days_remaining} day(s) remaining)</small>
            <small>Students tracking: <strong>${item.tracked_applications}</strong> · Saved: <strong>${item.saved_by_students}</strong></small>
            ${item.active_stage ? `<small style="color:#059669;font-weight:bold;">Active Trigger Stage Today: ${esc(item.active_stage)}</small>` : ""}
          </div>
        </article>
      `).join("");
    } catch (err) {
      root.innerHTML = `<p class="error-state">Error: ${esc(err.message)}</p>`;
    }
  }

  async function loadLogs() {
    const root = $("deliveryLogsList");
    root.innerHTML = "<p class='note'>Loading delivery activity logs…</p>";
    try {
      const data = await api("/api/admin/notifications/logs?limit=30");
      const logs = data.logs || [];
      if (!logs.length) {
        root.innerHTML = "<p class='note'>No delivery activity recorded yet.</p>";
        return;
      }
      root.innerHTML = logs.map((l) => `
        <article class="source-row" style="margin-bottom:8px;padding:10px;">
          <div style="font-size:12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span style="font-weight:600;">${esc(l.recipient)}</span>
              <span style="font-size:11px;padding:2px 6px;border-radius:4px;font-weight:bold;background:${l.status==='delivered'||l.status==='accepted'?'#d1fae5':l.status==='dry_run'?'#fef3c7':l.status==='retry_scheduled'?'#fef3c7':'#fee2e2'};color:${l.status==='delivered'||l.status==='accepted'?'#065f46':l.status==='dry_run'||l.status==='retry_scheduled'?'#92400e':'#991b1b'};">
                ${esc(l.status.toUpperCase())}
              </span>
            </div>
            <div style="color:var(--muted);margin-top:2px;">
              Provider: ${esc(l.provider)} · Time: ${esc(l.created_at ? l.created_at.slice(0,19).replace('T',' ') : '')}
            </div>
            <div style="font-size:11px;color:#555;margin-top:2px;">
              ${esc(l.response_summary || 'No details')}
            </div>
          </div>
        </article>
      `).join("");
    } catch (err) {
      root.innerHTML = `<p class="error-state">Error: ${esc(err.message)}</p>`;
    }
  }

  async function refreshAll() {
    message("Refreshing monitor…");
    await Promise.all([
      loadOverview(),
      loadPendingJobs(),
      loadUpcoming(),
      loadLogs(),
      loadRecipientsAudit(),
      loadAuditLog(),
    ]);
    message("Monitor up to date.");
  }

  if ($("saveCategoriesBtn")) $("saveCategoriesBtn").addEventListener("click", saveCategories);
  if ($("refreshRecipientsBtn")) $("refreshRecipientsBtn").addEventListener("click", loadRecipientsAudit);
  if ($("diagBtn")) $("diagBtn").addEventListener("click", runDiagnostic);
  if ($("closeDiagBtn")) $("closeDiagBtn").addEventListener("click", () => {
    if ($("diagnosticPanel")) $("diagnosticPanel").style.display = "none";
  });
  if ($("testMailBtn")) $("testMailBtn").addEventListener("click", sendAdminTestEmail);
  $("refreshBtn").addEventListener("click", refreshAll);

  $("previewBtn").addEventListener("click", async () => {
    message("Running dry-run preview check…");
    try {
      const res = await api("/api/admin/notifications/preview-run", { method: "POST", body: "{}" });
      message(`Dry-run preview complete: ${res.scanned_profiles} students scanned, ${res.generated_emails} eligible reminders calculated, ${res.duplicates_prevented} duplicate reminders prevented.`);
      await refreshAll();
    } catch (err) {
      message("Dry-run preview failed: " + err.message, true);
    }
  });

  $("toggleMailBtn").addEventListener("click", async () => {
    const nextState = !currentMailEnabled;
    if (nextState && !confirm("Enable LIVE email sending? Scheduled and status notifications will be dispatched through the configured provider.")) return;
    try {
      const res = await api("/api/admin/notifications/toggle", { method: "POST", body: JSON.stringify({ enabled: nextState }) });
      message(res.message);
      await refreshAll();
    } catch (err) {
      message("Failed to toggle live sending: " + err.message, true);
    }
  });

  $("retryBtn").addEventListener("click", async () => {
    message("Retrying eligible failed notifications…");
    try {
      const res = await api("/api/admin/notifications/retry-failed", { method: "POST", body: "{}" });
      message(res.message);
      await refreshAll();
    } catch (err) {
      message("Retry failed: " + err.message, true);
    }
  });

  refreshAll();
})();