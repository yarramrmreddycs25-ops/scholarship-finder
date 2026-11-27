/**
 * ScholarPath - Scholarship Gap Analyzer Frontend
 *
 * Enhanced user-friendly interface:
 * - Interactive clickable stat cards for quick category switching
 * - In-tab real-time search & sorting
 * - Clear, student-friendly diagnostic summaries and criteria audits
 * - Visual Action Checklist with live completion progress bar
 * - Dynamic explanation banners for each category
 */
(() => {
  "use strict";

  let analysisCache = null;
  let activeTab = "roadmap";
  let csrfToken = null;
  let isLoading = false;
  let searchTerm = "";
  let sortOrder = "default";

  function escapeHtml(str) {
    if (str === null || str === undefined) return "—";
    const div = document.createElement("div");
    div.textContent = String(str);
    return div.innerHTML;
  }

  function showMessage(msg, isError = false) {
    const el = document.getElementById("gapMessage");
    if (!el) return;
    el.hidden = !msg;
    el.innerHTML = msg || "";
    el.dataset.state = isError ? "error" : "info";
    el.setAttribute("role", isError ? "alert" : "status");
  }

  async function api(url, options = {}) {
    const headers = { ...(options.headers || {}) };
    const method = (options.method || "GET").toUpperCase();

    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      if (!csrfToken) {
        const tokenRes = await fetch("/api/auth/csrf", {
          credentials: "same-origin",
          cache: "no-store",
        });
        if (tokenRes.ok) {
          const tData = await tokenRes.json();
          csrfToken = tData.csrf_token;
        }
      }
      if (csrfToken) {
        headers["X-CSRFToken"] = csrfToken;
      }
      headers["Content-Type"] = "application/json";
    }

    const res = await fetch(url, {
      ...options,
      headers,
      credentials: "same-origin",
      cache: "no-store",
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const err = new Error(errData.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return await res.json();
  }

  async function fetchOverview(forceFresh = false) {
    if (isLoading) return;
    isLoading = true;
    showMessage("Loading your personalized gap analysis…");

    const refreshBtn = document.getElementById("refreshGapBtn");
    if (refreshBtn) refreshBtn.disabled = true;

    try {
      const endpoint = "/api/gap-analyzer/analyze";
      const options = forceFresh ? { method: "POST" } : { method: "GET" };
      const data = await api(endpoint, options);

      analysisCache = data;
      renderAll(data);
      showMessage("");
    } catch (err) {
      if (err.status === 401) {
        showMessage(
          'Please <a href="/auth?next=%23gap-analyzer" style="font-weight:700;text-decoration:underline;">sign in</a> to your student account to access your personalized Gap Analyzer.',
          true
        );
        const aiText = document.getElementById("gapAiSummaryText");
        if (aiText) {
          aiText.innerHTML =
            'Private workspace locked. <a href="/auth?next=%23gap-analyzer">Sign in</a> to view your real eligibility criteria, missing profile fields, and personalized roadmap.';
        }
      } else {
        showMessage(err.message || "Failed to load gap analysis", true);
      }
    } finally {
      isLoading = false;
      if (refreshBtn) refreshBtn.disabled = false;
    }
  }

  async function toggleTask(actionKey, completed) {
    try {
      const updated = await api("/api/gap-analyzer/roadmap/toggle", {
        method: "POST",
        body: JSON.stringify({ action_key: actionKey, completed }),
      });

      if (analysisCache && analysisCache.roadmap) {
        const task = analysisCache.roadmap.find((t) => t.action_key === actionKey);
        if (task) {
          task.completed = updated.completed;
        }
        renderRoadmap(analysisCache.roadmap);
      }
    } catch (err) {
      alert("Error updating task: " + err.message);
    }
  }

  async function clearHistory() {
    if (!confirm("Are you sure you want to clear your saved gap analysis snapshots? Your student profile and active applications will NOT be touched.")) return;
    try {
      await api("/api/gap-analyzer/history", { method: "DELETE" });
      alert("Gap analysis snapshot history cleared.");
    } catch (err) {
      alert("Error clearing history: " + err.message);
    }
  }

  function renderAll(data) {
    if (!data) return;

    // AI narrative summary
    const aiText = document.getElementById("gapAiSummaryText");
    if (aiText) aiText.textContent = data.ai_summary || "Gap analysis completed.";

    // Profile completeness
    const pScore = data.profile_completeness ? data.profile_completeness.completeness_score : 0;
    const scoreEl = document.getElementById("gapProfileScore");
    const barEl = document.getElementById("gapProfileProgressBar");
    const footEl = document.getElementById("gapProfileFieldsFoot");
    if (scoreEl) scoreEl.textContent = `${pScore}%`;
    if (barEl) barEl.style.width = `${pScore}%`;
    if (footEl && data.profile_completeness) {
      const comp = data.profile_completeness.completed_core_fields || 0;
      const total = data.profile_completeness.total_core_fields || 0;
      const missing = data.profile_completeness.missing_fields || [];
      if (missing.length > 0) {
        footEl.textContent = `${comp} of ${total} core fields filled (Missing: ${missing.slice(0, 2).join(", ")})`;
      } else {
        footEl.textContent = "All core mandatory profile fields verified";
      }
    }

    // Counts
    const counts = data.counts || {};
    const eligEl = document.getElementById("gapEligibleCount");
    const potEl = document.getElementById("gapPotentialCount");
    const remEl = document.getElementById("gapRemediableCount");
    if (eligEl) eligEl.textContent = counts.eligible ?? 0;
    if (potEl) potEl.textContent = counts.potentially_eligible ?? 0;
    if (remEl) remEl.textContent = counts.remediable ?? 0;

    // Opportunity expansion projections
    const exp = data.opportunity_expansion || {};
    const expProf = document.getElementById("gapExpandProfile");
    const expM5 = document.getElementById("gapExpandMarks5");
    const expM5Val = document.getElementById("gapExpandMarks5Val");
    const expM5Tgt = document.getElementById("gapExpandMarks5Target");
    const expM10 = document.getElementById("gapExpandMarks10");
    const expM10Val = document.getElementById("gapExpandMarks10Val");
    const expM10Tgt = document.getElementById("gapExpandMarks10Target");

    if (expProf) expProf.textContent = `+${exp.profile_completion_potential ?? 0}`;
    if (expM5) expM5.textContent = `+${exp.marks_plus_5_percent ?? 0}`;
    if (expM5Val) expM5Val.textContent = exp.marks_plus_5_value > 0 ? `(${exp.marks_plus_5_value_formatted})` : "";
    if (expM5Tgt && exp.marks_plus_5_target) {
      const tgt5 = typeof exp.marks_plus_5_target === "number" ? exp.marks_plus_5_target.toFixed(1) : exp.marks_plus_5_target;
      const curMarks = typeof exp.current_marks === "number" ? exp.current_marks.toFixed(1) : (exp.current_marks || 0);
      expM5Tgt.textContent = `Target ${tgt5}% (+5 pts from ${curMarks}%)`;
    }

    if (expM10) expM10.textContent = `+${exp.marks_plus_10_percent ?? 0}`;
    if (expM10Val) expM10Val.textContent = exp.marks_plus_10_value > 0 ? `(${exp.marks_plus_10_value_formatted})` : "";
    if (expM10Tgt && exp.marks_plus_10_target) {
      const tgt10 = typeof exp.marks_plus_10_target === "number" ? exp.marks_plus_10_target.toFixed(1) : exp.marks_plus_10_target;
      const curMarks = typeof exp.current_marks === "number" ? exp.current_marks.toFixed(1) : (exp.current_marks || 0);
      expM10Tgt.textContent = `Target ${tgt10}% (+10 pts from ${curMarks}%)`;
    }

    // Normalize categories so potential and potentially_eligible both work
    if (data.categories) {
      if (!data.categories.potential && data.categories.potentially_eligible) {
        data.categories.potential = data.categories.potentially_eligible;
      }
      if (!data.categories.potentially_eligible && data.categories.potential) {
        data.categories.potentially_eligible = data.categories.potential;
      }
    }

    // Tab counts
    const roadmapTasks = data.roadmap || [];
    const cat = data.categories || {};
    const tRoadmap = document.getElementById("tabCountRoadmap");
    const tElig = document.getElementById("tabCountEligible");
    const tPot = document.getElementById("tabCountPotential");
    const tRem = document.getElementById("tabCountRemediable");
    const tInel = document.getElementById("tabCountIneligible");

    if (tRoadmap) tRoadmap.textContent = roadmapTasks.length;
    if (tElig) tElig.textContent = (cat.eligible || []).length;
    if (tPot) tPot.textContent = (cat.potentially_eligible || []).length;
    if (tRem) tRem.textContent = (cat.remediable || []).length;
    if (tInel) tInel.textContent = (cat.ineligible || []).length;

    renderActiveTab();
  }

  function renderActiveTab() {
    const roadmapTab = document.getElementById("gapTabRoadmap");
    const scholsTab = document.getElementById("gapTabScholarships");
    const contextBanner = document.getElementById("gapTabContextBanner");

    const descriptions = {
      roadmap: "📋 <strong>Personalized Action Checklist:</strong> Complete these specific steps to resolve documentation gaps, achieve target grades, and unlock more scholarship money.",
      eligible: "✅ <strong>100% Verified Matches:</strong> You satisfy all published criteria for these scholarships. Review the deadlines and prepare your application now!",
      potential: "🔍 <strong>Potentially Eligible:</strong> You have <strong>0 failing criteria</strong>. Confirm the 1 or 2 missing details (e.g. specialized certificates, specific course branches, or provider portal checks) to verify eligibility.",
      remediable: "🎯 <strong>Remediable Gaps:</strong> You are close to qualifying! These scholarships are within reach with a targeted improvement in your semester percentage or CGPA.",
      ineligible: "🔒 <strong>Not Eligible:</strong> These opportunities have fixed mandatory constraints (such as specific domicile state, gender restrictions, or strict low-income limits) that do not match your current profile."
    };

    if (contextBanner) {
      contextBanner.innerHTML = descriptions[activeTab] || "";
    }

    if (activeTab === "roadmap") {
      if (roadmapTab) roadmapTab.hidden = false;
      if (scholsTab) scholsTab.hidden = true;
      if (analysisCache) renderRoadmap(analysisCache.roadmap || []);
    } else {
      if (roadmapTab) roadmapTab.hidden = true;
      if (scholsTab) scholsTab.hidden = false;
      if (analysisCache && analysisCache.categories) {
        const catKey = activeTab === "potential" ? "potentially_eligible" : activeTab;
        const items = analysisCache.categories[catKey] || analysisCache.categories[activeTab] || [];
        renderScholarshipCards(items, activeTab);
      }
    }
  }

  function renderRoadmap(tasks) {
    const container = document.getElementById("gapRoadmapList");
    if (!container) return;

    const completedCount = tasks.filter((t) => t.completed).length;
    const totalCount = tasks.length;
    const pct = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

    const badge = document.getElementById("gapRoadmapProgressBadge");
    const bar = document.getElementById("gapRoadmapProgressBar");
    if (badge) badge.textContent = `${completedCount} of ${totalCount} tasks completed (${pct}%)`;
    if (bar) bar.style.width = `${pct}%`;

    if (!tasks || tasks.length === 0) {
      container.innerHTML = `
        <div class="empty" style="text-align:center;padding:30px 20px;background:#fff;border:1px solid var(--line);border-radius:12px;">
          <span style="font-size:36px;display:block;margin-bottom:8px;">🎉</span>
          <h3 style="margin-bottom:6px;">No Improvement Actions Required</h3>
          <p style="color:var(--muted);max-width:440px;margin:0 auto;">Your student profile is comprehensive and all verified scholarships have been evaluated.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = tasks
      .map((t) => {
        const priorityClass =
          t.priority === "High"
            ? "badge-gap"
            : t.priority === "Medium"
              ? "badge-unknown"
              : "badge";
        const priorityIcon =
          t.priority === "High" ? "🔥" : t.priority === "Medium" ? "⚡" : "💡";

        const isDone = Boolean(t.completed);

        const affectedBadges = (t.related_scholarships || t.scholarships_affected || [])
          .slice(0, 3)
          .map((s) => `<span class="badge" style="background:#f1f5f0;font-size:11px;color:#2c4333;">${escapeHtml(s)}</span>`)
          .join(" ");

        return `
          <div class="gap-roadmap-item" style="display:flex;gap:16px;align-items:flex-start;background:${isDone ? "#f9fcf9" : "#fff"
          };border:1px solid ${isDone ? "#bbf7d0" : "var(--line)"
          };border-radius:12px;padding:18px;box-shadow:var(--shadow);transition:all 0.2s ease;">
            <input type="checkbox" data-action="${escapeHtml(t.action_key)}" ${isDone ? "checked" : ""
          } style="margin-top:4px;cursor:pointer;width:20px;height:20px;accent-color:var(--forest);" title="Mark task completed or undo"/>
            <div style="flex:1;min-width:0;">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                <strong style="font-size:15px;${isDone ? "text-decoration:line-through;color:var(--muted);" : "color:var(--ink);"}">${escapeHtml(
            t.title
          )}</strong>
                <span class="badge ${priorityClass}">${priorityIcon} ${escapeHtml(t.priority)} Priority</span>
                <span class="badge" style="background:var(--mint);color:var(--forest);font-weight:600;">${escapeHtml(t.category)}</span>
                <span class="badge" style="background:#f3f4f6;color:#4b5563;">⏱️ ${escapeHtml(t.estimated_effort || "Quick action")}</span>
                ${t.immediately_achievable
            ? '<span class="badge" style="background:#e0f2fe;color:#0369a1;font-weight:600;">⚡ Immediate Action</span>'
            : ""
          }
              </div>
              <p style="margin:4px 0 8px;font-size:13px;color:#2c3e34;line-height:1.5;">${escapeHtml(t.why_it_matters)}</p>
              <div style="background:#f9fbf9;border:1px solid #e5ebe6;border-radius:8px;padding:10px 14px;margin:8px 0;font-size:13px;color:var(--forest);">
                <strong>👉 What to do:</strong> ${escapeHtml(t.required_action)}
              </div>
              <div style="font-size:12px;color:#15803d;font-weight:600;margin-top:6px;">
                ✨ <strong>Expected Impact:</strong> ${escapeHtml(t.expected_eligibility_impact || "Improves scholarship qualification")}
              </div>
              ${affectedBadges
            ? `<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:8px;"><small style="color:var(--muted);">Related Opportunities:</small> ${affectedBadges}</div>`
            : ""
          }
            </div>
          </div>
        `;
      })
      .join("");

    container.querySelectorAll("input[type=checkbox]").forEach((chk) => {
      chk.addEventListener("change", (e) => {
        const actionKey = e.target.dataset.action;
        toggleTask(actionKey, e.target.checked);
      });
    });
  }

  function renderScholarshipCards(items, categoryKey) {
    const container = document.getElementById("gapScholarshipCards");
    if (!container) return;

    if (!items || items.length === 0) {
      const emptyTitles = {
        eligible: "No Fully Verified Eligible Scholarships",
        potential: "No Potentially Eligible Scholarships",
        potentially_eligible: "No Potentially Eligible Scholarships",
        remediable: "No Scholarships with Remediable Gaps",
        ineligible: "No Ineligible Scholarships",
      };
      container.innerHTML = `
        <div class="empty" style="text-align:center;padding:36px 20px;background:#fff;border:1px solid var(--line);border-radius:12px;grid-column:1/-1;">
          <span style="font-size:36px;display:block;margin-bottom:8px;">🔎</span>
          <h3 style="margin-bottom:6px;">${emptyTitles[categoryKey] || "No Scholarships in this Category"}</h3>
          <p style="color:var(--muted);max-width:440px;margin:0 auto;">Update your student profile in My profile or review other categories.</p>
        </div>
      `;
      const countEl = document.getElementById("gapSearchResultsCount");
      if (countEl) countEl.textContent = "0 opportunities";
      return;
    }

    // Apply Search Filter
    let filtered = items.slice();
    if (searchTerm) {
      const term = searchTerm.toLowerCase().trim();
      filtered = filtered.filter((item) => {
        const title = (item.title || "").toLowerCase();
        const provider = (item.provider || "").toLowerCase();
        const course = (item.course_requirement || "").toLowerCase();
        const loc = (item.location_requirement || "").toLowerCase();
        return (
          title.includes(term) ||
          provider.includes(term) ||
          course.includes(term) ||
          loc.includes(term)
        );
      });
    }

    // Apply Sorting
    if (sortOrder === "amount-high") {
      filtered.sort((a, b) => (b.award_amount_value || 0) - (a.award_amount_value || 0));
    } else if (sortOrder === "deadline-soon") {
      filtered.sort((a, b) => {
        if (!a.deadline) return 1;
        if (!b.deadline) return -1;
        return a.deadline.localeCompare(b.deadline);
      });
    } else if (sortOrder === "name-asc") {
      filtered.sort((a, b) => (a.title || "").localeCompare(b.title || ""));
    }

    // Update count indicator
    const countEl = document.getElementById("gapSearchResultsCount");
    if (countEl) {
      if (searchTerm) {
        countEl.textContent = `Showing ${filtered.length} of ${items.length}`;
      } else {
        countEl.textContent = `${filtered.length} opportunities`;
      }
    }

    if (filtered.length === 0) {
      container.innerHTML = `
        <div class="empty" style="text-align:center;padding:36px 20px;background:#fff;border:1px solid var(--line);border-radius:12px;grid-column:1/-1;">
          <span style="font-size:36px;display:block;margin-bottom:8px;">🔍</span>
          <h3 style="margin-bottom:6px;">No Matches Found</h3>
          <p style="color:var(--muted);max-width:440px;margin:0 auto;">No scholarships match "${escapeHtml(searchTerm)}". Try another keyword or clear the search input.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = filtered
      .map((item) => {
        const catBadge =
          item.category === "eligible"
            ? '<span class="badge badge-match" style="font-size:12px;padding:4px 8px;">✅ Fully Eligible</span>'
            : item.category === "potentially_eligible"
              ? '<span class="badge badge-potential" style="font-size:12px;padding:4px 8px;">🔍 Potentially Eligible</span>'
              : item.category === "remediable"
                ? '<span class="badge badge-remediable" style="font-size:12px;padding:4px 8px;">🎯 Remediable Gap</span>'
                : '<span class="badge badge-gap" style="font-size:12px;padding:4px 8px;">🔒 Not Eligible</span>';

        const criteriaRows = (item.criteria || [])
          .map((c) => {
            const statusBadge =
              c.met === true
                ? '<span class="badge badge-match">MATCH</span>'
                : c.met === false
                  ? '<span class="badge badge-gap">GAP</span>'
                  : '<span class="badge badge-unknown">UNKNOWN</span>';

            const sVal =
              c.student_value !== null && c.student_value !== undefined
                ? escapeHtml(c.student_value)
                : '<em style="color:var(--muted);">Not Provided</em>';
            const rVal =
              c.required_value !== null && c.required_value !== undefined
                ? escapeHtml(JSON.stringify(c.required_value).replace(/[\\[\\]"]/g, ""))
                : '<em style="color:var(--muted);">Unrestricted</em>';

            return `
              <tr style="border-bottom:1px solid #f1f4f1;">
                <td style="padding:8px 10px;font-weight:600;font-size:12px;color:#2c4033;">${escapeHtml(c.criterion)}</td>
                <td style="padding:8px 10px;font-size:12px;color:#1e293b;">${sVal}</td>
                <td style="padding:8px 10px;font-size:12px;color:#1e293b;">${rVal}</td>
                <td style="padding:8px 10px;text-align:center;">${statusBadge}</td>
              </tr>
            `;
          })
          .join("");

        return `
          <article class="scholarship-card gap-card-highlight" style="display:flex;flex-direction:column;border-radius:12px;background:#fff;padding:20px;box-shadow:var(--shadow);">
            <!-- Card Header -->
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:12px;">
              <div style="flex:1;">
                <h3 style="font-size:17px;font-weight:700;margin:0 0 4px;color:var(--ink);line-height:1.35;">${escapeHtml(item.title)}</h3>
                <p class="meta" style="font-size:12px;color:var(--muted);margin:0;">🏢 ${escapeHtml(item.provider)}</p>
              </div>
              <div style="flex-shrink:0;">${catBadge}</div>
            </div>

            <!-- Award Tag -->
            <div style="display:inline-flex;align-items:center;gap:6px;background:#f0fdf4;border:1px solid #bbf7d0;color:#166534;font-size:13px;font-weight:700;padding:6px 10px;border-radius:8px;margin-bottom:12px;">
              <span>💰</span>
              <span>${escapeHtml(item.amount)}</span>
            </div>

            <!-- Key Criteria Grid -->
            <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;font-size:11px;background:#f9faf8;border:1px solid #e7ebe4;border-radius:8px;padding:10px 12px;margin-bottom:12px;">
              <div><strong style="color:#41594a;">🎓 Course:</strong> ${escapeHtml(item.course_requirement || "All Courses")}</div>
              <div><strong style="color:#41594a;">📍 Domicile:</strong> ${escapeHtml(item.location_requirement || "All India")}</div>
              <div><strong style="color:#41594a;">📊 Academics:</strong> ${escapeHtml(item.academic_requirement || "Not Specified")}</div>
              <div><strong style="color:#41594a;">💵 Income:</strong> ${escapeHtml(item.income_requirement || "Unrestricted")}</div>
            </div>

            <!-- Verdict & Advice Section -->
            ${item.why_you_qualify && item.matched_count > 0
            ? `<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;padding:10px 12px;font-size:12px;color:#166534;margin-bottom:8px;line-height:1.5;">
                     <strong>✓ Why you qualify:</strong> ${escapeHtml(item.why_you_qualify)}
                   </div>`
            : ""
          }

            ${item.category !== "eligible"
            ? `<div style="background:#fff7ed;border:1px solid #ffedd5;border-radius:8px;padding:10px 12px;font-size:12px;color:#9a3412;margin-bottom:8px;line-height:1.5;">
                     <strong>⚠️ What is missing:</strong> ${escapeHtml(item.why_you_do_not_qualify)}
                   </div>`
            : ""
          }

            <div style="background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;padding:10px 12px;font-size:12px;color:#0369a1;margin-bottom:12px;line-height:1.5;">
              <strong>💡 Action to qualify:</strong> ${escapeHtml(item.how_to_improve_eligibility)}
            </div>

            <!-- Expandable Criteria Breakdown -->
            <details style="margin-bottom:14px;border:1px solid var(--line);border-radius:8px;padding:8px 12px;background:#fff;">
              <summary style="font-size:12px;font-weight:700;color:var(--forest);cursor:pointer;">
                🔍 View Detailed Criteria Audit (${item.matched_count} Match, ${item.gap_count} Gap, ${item.unknown_count} Unknown)
              </summary>
              <div style="overflow-x:auto;margin-top:10px;">
                <table style="width:100%;border-collapse:collapse;font-size:12px;text-align:left;">
                  <thead>
                    <tr style="border-bottom:1px solid var(--line);color:var(--muted);background:#f9faf8;">
                      <th style="padding:6px 10px;">Criterion</th>
                      <th style="padding:6px 10px;">Your Profile</th>
                      <th style="padding:6px 10px;">Requirement</th>
                      <th style="padding:6px 10px;text-align:center;">Verdict</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${criteriaRows}
                  </tbody>
                </table>
              </div>
            </details>

            <!-- Card Actions -->
            <div class="card-actions" style="margin-top:auto;display:flex;justify-content:space-between;align-items:center;gap:10px;padding-top:12px;border-top:1px solid #f1f4f1;">
              <span style="font-size:11px;color:var(--muted);display:flex;align-items:center;gap:4px;">
                <span>⏳</span>
                <span>Deadline: <strong>${escapeHtml(item.deadline || "Not Specified")}</strong></span>
              </span>
              <div style="display:flex;gap:6px;align-items:center;">
                ${item.deadline ? `<button data-action="calendar" data-id="${item.scholarship_id}" data-name="${escapeHtml(item.title)}" data-deadline="${escapeHtml(item.deadline)}" data-amount="${escapeHtml(item.amount)}" class="button button-outline" style="font-size:12px;padding:6px 10px;font-weight:700;" title="Add deadline reminder to Calendar">📅 Calendar</button>` : ''}
                <a href="/scholarships/${encodeURIComponent(item.scholarship_id)}" class="button button-outline" style="font-size:12px;padding:6px 12px;font-weight:700;">View Details &amp; Apply ↗</a>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function checkAndLoad() {
    const isGapView =
      location.hash === "#gap-analyzer" ||
      location.hash === "#gapAnalyzer" ||
      document.querySelector('[data-view="gap-analyzer"]:not([hidden])');
    if (isGapView && !analysisCache) {
      fetchOverview();
    }
  }

  // Bind UI Events
  function init() {
    const refreshBtn = document.getElementById("refreshGapBtn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => fetchOverview(true));
    }

    const clearBtn = document.getElementById("clearGapHistoryBtn");
    if (clearBtn) {
      clearBtn.addEventListener("click", clearHistory);
    }

    // Tab buttons
    document.querySelectorAll("[data-gap-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-gap-tab]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        activeTab = btn.dataset.gapTab;
        renderActiveTab();
      });
    });

    // Clickable stat cards for fast category switching
    document.querySelectorAll("[data-switch-tab]").forEach((card) => {
      card.addEventListener("click", () => {
        const targetTab = card.dataset.switchTab;
        const tabBtn = document.querySelector(`[data-gap-tab="${targetTab}"]`);
        if (tabBtn) {
          tabBtn.click();
          const tabsBar = document.querySelector(".filter-tabs");
          if (tabsBar) tabsBar.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    });

    // In-tab search input
    const searchInput = document.getElementById("gapSearchInput");
    if (searchInput) {
      searchInput.addEventListener("input", (e) => {
        searchTerm = e.target.value;
        if (analysisCache && analysisCache.categories) {
          const catKey = activeTab === "potential" ? "potentially_eligible" : activeTab;
          const items = analysisCache.categories[catKey] || analysisCache.categories[activeTab] || [];
          renderScholarshipCards(items, activeTab);
        }
      });
    }

    // In-tab sort dropdown
    const sortSelect = document.getElementById("gapSortSelect");
    if (sortSelect) {
      sortSelect.addEventListener("change", (e) => {
        sortOrder = e.target.value;
        if (analysisCache && analysisCache.categories) {
          const catKey = activeTab === "potential" ? "potentially_eligible" : activeTab;
          const items = analysisCache.categories[catKey] || analysisCache.categories[activeTab] || [];
          renderScholarshipCards(items, activeTab);
        }
      });
    }

    // Custom view and authentication listeners
    document.addEventListener("scholar:view", (event) => {
      if (event.detail && event.detail.view === "gap-analyzer") {
        fetchOverview();
      }
    });

    document.addEventListener("scholar:auth", (event) => {
      if (event.detail && event.detail.user) {
        csrfToken = event.detail.csrf_token || csrfToken;
        checkAndLoad();
      }
    });

    window.addEventListener("hashchange", checkAndLoad);
    checkAndLoad();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
