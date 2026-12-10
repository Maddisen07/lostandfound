const LOCATION_PRESETS = {
  "MG Road Metro": [12.9756, 77.6066],
  "Indiranagar 100ft Road": [12.9784, 77.6408],
  "Cubbon Park": [12.9763, 77.5929],
  "Koramangala 4th Block": [12.9352, 77.6245],
  "Kempegowda Airport": [13.1986, 77.7066],
  "Custom Coordinates": null,
  "Unknown Location": [null, null],
};

let appState = null;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function makePill(text, variant = "") {
  return el("span", `pill ${variant}`.trim(), text);
}

function showFlash(message, kind = "success", targetId = "flash-banner") {
  const box = document.getElementById(targetId);
  if (!box) return;
  box.className = `flash-banner ${kind}`;
  box.textContent = message;
  box.hidden = false;
}

function clearFlash(targetId = "flash-banner") {
  const box = document.getElementById(targetId);
  if (box) box.hidden = true;
}

function fmtAgo(ts) {
  if (!ts) return "just now";
  const mins = Math.max(0, Math.floor((Date.now() / 1000 - ts) / 60));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

/* ---------- Tabs (roving / keyboard + focusgroup friendly) ---------- */
const tabButtons = [...document.querySelectorAll('[role="tab"]')];
const tabPanels = [...document.querySelectorAll('[role="tabpanel"]')];

function selectTab(tabBtn) {
  for (const btn of tabButtons) {
    const selected = btn === tabBtn;
    btn.setAttribute("aria-selected", String(selected));
    btn.toggleAttribute("focusgroupstart", selected);
    btn.tabIndex = selected ? 0 : -1;
  }
  for (const panel of tabPanels) {
    const active = panel.getAttribute("aria-labelledby") === tabBtn.id;
    panel.hidden = !active;
    if (active) panel.setAttribute("tabindex", "0");
    else panel.removeAttribute("tabindex");
  }
  tabBtn.scrollIntoView({ block: "nearest", inline: "nearest" });
}

for (const btn of tabButtons) {
  btn.addEventListener("click", () => selectTab(btn));
  btn.addEventListener("keydown", (e) => {
    const idx = tabButtons.indexOf(btn);
    let next = null;
    if (e.key === "ArrowRight") next = tabButtons[(idx + 1) % tabButtons.length];
    else if (e.key === "ArrowLeft") next = tabButtons[(idx - 1 + tabButtons.length) % tabButtons.length];
    else if (e.key === "Home") next = tabButtons[0];
    else if (e.key === "End") next = tabButtons[tabButtons.length - 1];
    if (next) {
      e.preventDefault();
      selectTab(next);
      next.focus();
    }
  });
}

/* ---------- Validate-after-interaction ARIA sync ---------- */
function setupValidationAria(root = document) {
  const announcer = el("div", "visually-hidden");
  announcer.setAttribute("aria-live", "polite");
  document.body.append(announcer);
  let timer;
  let announcedEl;

  const linkError = (input, shown) => {
    const errId = input.dataset.error;
    if (!errId) return;
    const ids = (input.getAttribute("aria-describedby") || "").split(/\s+/).filter((id) => id && id !== errId);
    if (shown) ids.push(errId);
    if (ids.length) input.setAttribute("aria-describedby", ids.join(" "));
    else input.removeAttribute("aria-describedby");
  };

  const sync = (input, announce = false) => {
    if (!input.matches?.("input, select, textarea")) return;
    const supportsUserInvalid = CSS.supports("selector(:user-invalid)");
    const invalid = supportsUserInvalid ? input.matches(":user-invalid") : !input.validity.valid && input.dataset.interacted === "1";
    if (!supportsUserInvalid && input.dataset.interacted === "1") {
      input.classList.toggle("user-invalid-fallback", !input.validity.valid);
      input.classList.toggle("user-valid-fallback", input.validity.valid);
    }
    input.setAttribute("aria-invalid", invalid ? "true" : "false");
    linkError(input, invalid);
    if (invalid && announce) {
      const errNode = document.getElementById(input.dataset.error);
      if (errNode) {
        clearTimeout(timer);
        announcedEl = input;
        timer = setTimeout(() => { announcer.textContent = errNode.textContent.trim(); }, 350);
      }
    } else if (!invalid && announcedEl === input) {
      clearTimeout(timer);
      announcer.textContent = "";
    }
  };

  root.querySelectorAll("input, select, textarea").forEach((node) => node.setAttribute("aria-invalid", "false"));
  root.addEventListener("blur", (e) => { e.target.dataset && (e.target.dataset.interacted = "1"); sync(e.target, true); }, true);
  root.addEventListener("input", (e) => { if (e.target.hasAttribute?.("aria-invalid")) sync(e.target); });
  root.addEventListener("change", (e) => { e.target.dataset && (e.target.dataset.interacted = "1"); sync(e.target, true); }, true);
  root.addEventListener("invalid", (e) => { e.target.dataset && (e.target.dataset.interacted = "1"); sync(e.target); }, true);
}

/* ---------- Rendering ---------- */
function renderConfigAndKpis(data) {
  const cfg = data.config;
  const statusList = document.getElementById("status-list");
  statusList.replaceChildren(
    (() => {
      const r = el("div", "status-row");
      r.append(el("span", "", "Gemini API"), el("span", cfg.api_key_ready ? "dot-ok" : "dot-err", cfg.api_key_ready ? "Connected" : "Missing Key"));
      return r;
    })(),
    (() => {
      const r = el("div", "status-row");
      r.append(el("span", "", "Model"), el("code", "", cfg.model));
      return r;
    })(),
    (() => {
      const r = el("div", "status-row");
      r.append(el("span", "", "Embeddings"), el("code", "", cfg.embed_model));
      return r;
    })(),
    (() => {
      const r = el("div", "status-row");
      r.append(el("span", "", "Email SMTP"), el("span", "muted", cfg.smtp_ready ? "Configured" : "In-app mode"));
      return r;
    })(),
  );

  const s = data.stats;
  document.getElementById("kpi-open").textContent = String(s.open_items);
  document.getElementById("kpi-total").textContent = `${s.total_items} total`;
  document.getElementById("kpi-pending").textContent = String(s.pending_matches);
  document.getElementById("kpi-matches").textContent = `${s.total_matches} matches`;
  document.getElementById("kpi-verified").textContent = String(s.verified_matches);
  document.getElementById("kpi-rate").textContent = `${Math.round(s.recovery_rate)}%`;
  document.getElementById("kpi-recovered").textContent = `${s.recovered_items} recovered`;

  const badge = document.getElementById("verify-badge");
  badge.textContent = String(s.pending_matches);
  badge.hidden = s.pending_matches === 0;
}

function renderGeoMap(items) {
  const container = document.getElementById("geo-map");
  const pts = items.filter((i) => i.lat !== null && i.lon !== null);
  const w = 780;
  const h = 230;
  const svgNS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "230");

  // Grid lines
  for (let gx = 60; gx < w; gx += 120) {
    const line = document.createElementNS(svgNS, "line");
    line.setAttribute("x1", gx); line.setAttribute("y1", 0);
    line.setAttribute("x2", gx); line.setAttribute("y2", h);
    line.setAttribute("stroke", "rgba(148,163,184,0.10)");
    svg.append(line);
  }
  for (let gy = 45; gy < h; gy += 45) {
    const line = document.createElementNS(svgNS, "line");
    line.setAttribute("x1", 0); line.setAttribute("y1", gy);
    line.setAttribute("x2", w); line.setAttribute("y2", gy);
    line.setAttribute("stroke", "rgba(148,163,184,0.10)");
    svg.append(line);
  }

  if (pts.length === 0) {
    const txt = document.createElementNS(svgNS, "text");
    txt.setAttribute("x", w / 2); txt.setAttribute("y", h / 2);
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("fill", "#94a3b8");
    txt.setAttribute("font-size", "14");
    txt.textContent = "No geolocated reports yet — load the demo scenario or report an item.";
    svg.append(txt);
    container.replaceChildren(svg);
    return;
  }

  const lats = pts.map((p) => p.lat);
  const lons = pts.map((p) => p.lon);
  const minLat = Math.min(...lats) - 0.008;
  const maxLat = Math.max(...lats) + 0.008;
  const minLon = Math.min(...lons) - 0.012;
  const maxLon = Math.max(...lons) + 0.012;

  pts.forEach((p, idx) => {
    const x = 50 + ((p.lon - minLon) / (maxLon - minLon || 1)) * (w - 100);
    const y = h - 35 - ((p.lat - minLat) / (maxLat - minLat || 1)) * (h - 70);
    const color = p.status === "recovered" ? "#818cf8" : (p.kind === "lost" ? "#f59e0b" : "#10b981");

    const halo = document.createElementNS(svgNS, "circle");
    halo.setAttribute("cx", x); halo.setAttribute("cy", y); halo.setAttribute("r", 15);
    halo.setAttribute("fill", color); halo.setAttribute("opacity", "0.2");

    const dot = document.createElementNS(svgNS, "circle");
    dot.setAttribute("cx", x); dot.setAttribute("cy", y); dot.setAttribute("r", 7);
    dot.setAttribute("fill", color); dot.setAttribute("stroke", "#0b1120"); dot.setAttribute("stroke-width", "2");

    const titleEl = document.createElementNS(svgNS, "title");
    titleEl.textContent = `#${p.id} ${p.title} (${p.location_name || "Custom"})`;
    dot.append(titleEl);

    const label = document.createElementNS(svgNS, "text");
    label.setAttribute("x", x + 11);
    label.setAttribute("y", y + (idx % 2 === 0 ? -6 : 14));
    label.setAttribute("fill", "#e2e8f0");
    label.setAttribute("font-size", "11");
    label.textContent = `#${p.id} ${p.title.slice(0, 22)}`;

    svg.append(halo, dot, label);
  });

  container.replaceChildren(svg);
}

function renderBoard(data) {
  const kindF = document.getElementById("filter-kind").value;
  const statusF = document.getElementById("filter-status").value;
  const q = document.getElementById("filter-query").value.trim().toLowerCase();

  const filtered = data.items.filter((it) => {
    if (kindF !== "all" && it.kind !== kindF) return false;
    if (statusF !== "all" && it.status !== statusF) return false;
    if (q) {
      const hay = `${it.title} ${it.description || ""} ${it.location_name || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  renderGeoMap(filtered);

  const grid = document.getElementById("items-grid");
  if (filtered.length === 0) {
    const empty = el("div", "card", "No reports match these filters. Click ✨ Load Demo Scenario in the Control Center to populate demo items.");
    grid.replaceChildren(empty);
    return;
  }

  const cards = filtered.map((it) => {
    const card = el("article", "item-card");
    const pills = el("div", "pill-row");
    pills.append(
      makePill(it.kind.toUpperCase(), it.kind === "lost" ? "pill-amber" : "pill-green"),
      makePill(it.status.toUpperCase(), it.status === "recovered" ? "" : ""),
    );
    const title = el("h3", "", `#${it.id} · ${it.title}`);
    const loc = it.location_name || (it.lat !== null ? `${it.lat.toFixed(4)}, ${it.lon.toFixed(4)}` : "Unknown location");
    const meta = el("div", "item-meta", `📍 ${loc} · 🕒 ${fmtAgo(it.event_ts)} · 👤 ${it.contact_masked}`);
    card.append(pills, title, meta);

    if (it.shielded) {
      card.append(el("div", "shield-note", "🛡️ Details & photo shielded by Verifier Agent until true ownership is proved."));
    } else {
      card.append(el("p", "muted", it.description || it.ai_description || "No description provided."));
      if (it.image_url) {
        const img = el("img", "item-photo");
        img.src = it.image_url;
        img.alt = it.title;
        card.append(img);
      }
    }
    return card;
  });
  grid.replaceChildren(...cards);
}

function renderVerify(data) {
  const pendingWrap = document.getElementById("pending-matches");
  const resolvedWrap = document.getElementById("resolved-matches");

  const pending = data.matches.filter((m) => m.verdict === "pending");
  if (pending.length === 0) {
    pendingWrap.replaceChildren(el("div", "card muted", "No pending matches awaiting ownership verification."));
  } else {
    const nodes = pending.map((m) => {
      const card = el("article", "match-card");
      card.append(el("h3", "", `Match #${m.id}: ${m.lost_title} ↔ ${m.found_title} · Score ${Math.round(m.score * 100)}%`));

      const track = el("div", "score-bar-track");
      const fill = el("div", "score-bar-fill");
      fill.style.width = `${Math.min(100, Math.max(0, m.score * 100))}%`;
      track.append(fill);

      const bd = m.breakdown || {};
      const distTxt = bd.distance_km !== null && bd.distance_km !== undefined ? ` · ${bd.distance_km.toFixed(1)} km` : "";
      const pills = el("div", "pill-row");
      pills.append(
        makePill(`Semantic ${Math.round((bd.semantic || 0) * 100)}%`),
        makePill(`Time ${Math.round((bd.time || 0) * 100)}%`, "pill-green"),
        makePill(`Location ${Math.round((bd.location || 0) * 100)}%${distTxt}`, "pill-amber"),
        makePill(`Attempts ${m.attempts}/${m.max_attempts}`),
      );
      card.append(track, pills);

      if (m.last_reason) {
        card.append(el("p", "hint-text", `Previous verifier feedback: ${m.last_reason}`));
      }

      const form = el("form", "verify-form");
      const inputs = m.questions.map((q, idx) => {
        const field = el("div", "field");
        const inputId = `q-${m.id}-${idx}`;
        const label = el("label", "", q);
        label.setAttribute("for", inputId);
        const input = el("input");
        input.id = inputId;
        input.type = "text";
        input.placeholder = "Your answer...";
        field.append(label, input);
        form.append(field);
        return input;
      });

      const submitBtn = el("button", "btn btn-primary", "🛡️ Verify Ownership");
      submitBtn.type = "submit";
      form.append(submitBtn);

      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        submitBtn.disabled = true;
        submitBtn.textContent = "Judging answers with Gemini…";
        try {
          const res = await apiJson(`/api/matches/${m.id}/verify`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ answers: inputs.map((i) => i.value) }),
          });
          const kind = res.verdict === "verified" ? "success" : (res.verdict === "unsure" ? "warning" : "error");
          let msg = `Match #${m.id} — ${res.verdict.toUpperCase()} (${Math.round(res.confidence * 100)}% confidence, attempt ${res.attempts}/${m.max_attempts}): ${res.reason}`;
          if (res.verdict === "verified") {
            msg += ` · Owner: ${res.owner_contact} | Finder: ${res.finder_contact}`;
          }
          showFlash(msg, kind, "verify-result");
          await refreshState();
        } catch (err) {
          showFlash(err.message, "error", "verify-result");
        } finally {
          submitBtn.disabled = false;
          submitBtn.textContent = "🛡️ Verify Ownership";
        }
      });

      card.append(form);
      return card;
    });
    pendingWrap.replaceChildren(...nodes);
  }

  const resolved = data.matches.filter((m) => m.verdict !== "pending");
  if (resolved.length === 0) {
    resolvedWrap.replaceChildren();
  } else {
    const heading = el("h2", "", "Past Verification Decisions");
    const list = resolved.map((m) => {
      const row = el("div", "notification-item");
      const pills = el("div", "pill-row");
      pills.append(
        makePill(m.verdict.toUpperCase(), m.verdict === "verified" ? "pill-green" : "pill-red"),
        makePill(`Match #${m.id}`),
      );
      row.append(pills, el("strong", "", ` ${m.lost_title} ↔ ${m.found_title}`), el("p", "muted", m.last_reason || "—"));
      return row;
    });
    resolvedWrap.replaceChildren(heading, ...list);
  }
}

function renderHandoversAndAlerts(data) {
  const handoversEl = document.getElementById("handovers-list");
  const verified = data.matches.filter((m) => m.verdict === "verified");
  if (verified.length === 0) {
    handoversEl.replaceChildren(el("div", "card muted", "No verified handovers yet. Prove ownership in Verify Ownership to unlock contact exchange."));
  } else {
    handoversEl.replaceChildren(...verified.map((m) => {
      const card = el("article", "handover-card");
      const pills = el("div", "pill-row");
      pills.append(makePill("VERIFIED HANDOVER", "pill-green"), makePill(`Match #${m.id}`));
      const title = el("h3", "", `${m.lost_title} ↔ ${m.found_title}`);
      const contacts = el("p", "", `Owner: ${m.owner_contact || "N/A"}  |  Finder: ${m.finder_contact || "N/A"}`);
      const reason = el("p", "muted", `Confidence ${Math.round((m.last_confidence ?? m.score) * 100)}% — ${m.last_reason || "Ownership confirmed."}`);
      card.append(pills, title, contacts, reason);
      return card;
    }));
  }

  const notesEl = document.getElementById("notifications-list");
  if (data.notifications.length === 0) {
    notesEl.replaceChildren(el("div", "card muted", "No notifications dispatched yet."));
  } else {
    notesEl.replaceChildren(...data.notifications.map((n) => {
      const box = el("div", "notification-item");
      const head = el("div", "pill-row");
      head.append(makePill(n.channel), el("strong", "", `To ${n.to_contact}`), el("span", "muted", fmtAgo(n.ts)));
      box.append(head, el("p", "muted", n.message));
      return box;
    }));
  }
}

function renderInspector(data, threshold) {
  document.getElementById("inspector-threshold").textContent = threshold.toFixed(2);
  const tbody = document.getElementById("inspector-tbody");
  if (data.pairs.length === 0) {
    const tr = el("tr");
    const td = el("td", "muted", "Need at least one open lost report and one open found report.");
    td.colSpan = 8;
    tr.append(td);
    tbody.replaceChildren(tr);
    return;
  }

  tbody.replaceChildren(...data.pairs.map((p) => {
    const tr = el("tr");
    const lostTh = el("th", "", `#${p.lost_id} ${p.lost_title}`);
    const foundTd = el("td", "", `#${p.found_id} ${p.found_title}`);
    const semTd = el("td", "", p.semantic.toFixed(3));
    const timeTd = el("td", "", p.time.toFixed(3));
    const locTd = el("td", "", p.location.toFixed(3));
    const distTd = el("td", "", p.distance_km !== null ? `${p.distance_km.toFixed(2)} km` : "—");
    const totTd = el("td", "", p.score.toFixed(3));
    const statusTd = el("td");
    const statusLabel = p.already_matched ? "Matched" : (p.score >= threshold ? "Qualifies" : "Below threshold");
    statusTd.append(makePill(statusLabel, p.already_matched || p.score >= threshold ? "pill-green" : ""));
    tr.append(lostTh, foundTd, semTd, timeTd, locTd, distTd, totTd, statusTd);
    return tr;
  }));
}

async function refreshState() {
  const threshold = parseFloat(document.getElementById("threshold-slider").value);
  const data = await apiJson(`/api/state?threshold=${encodeURIComponent(threshold)}`);
  appState = data;
  renderConfigAndKpis(data);
  renderBoard(data);
  renderVerify(data);
  renderHandoversAndAlerts(data);
  renderInspector(data, threshold);
}

/* ---------- Event Listeners ---------- */
document.getElementById("threshold-slider").addEventListener("input", (e) => {
  const val = parseFloat(e.target.value);
  document.getElementById("threshold-value").textContent = val.toFixed(2);
  if (appState) renderInspector(appState, val);
});

document.getElementById("location-preset").addEventListener("change", (e) => {
  document.getElementById("custom-coords").hidden = e.target.value !== "Custom Coordinates";
});

document.getElementById("item-photo").addEventListener("change", (e) => {
  const preview = document.getElementById("photo-preview");
  const file = e.target.files?.[0];
  if (!file) {
    preview.hidden = true;
    return;
  }
  preview.src = URL.createObjectURL(file);
  preview.hidden = false;
});

["filter-kind", "filter-status", "filter-query"].forEach((id) => {
  document.getElementById(id).addEventListener("input", () => {
    if (appState) renderBoard(appState);
  });
});

document.getElementById("report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.currentTarget;
  if (!form.checkValidity()) {
    form.querySelector(":invalid")?.focus();
    return;
  }

  const submitBtn = document.getElementById("submit-report-btn");
  const traceBox = document.getElementById("agent-trace");
  submitBtn.disabled = true;
  submitBtn.textContent = "Running AI Agents…";
  traceBox.replaceChildren(el("div", "trace-step", "⏳ Running Vision, Embedding, and Matcher agents…"));

  const fd = new FormData();
  fd.append("kind", form.querySelector('input[name="kind"]:checked').value);
  fd.append("title", document.getElementById("item-title").value.trim());
  fd.append("description", document.getElementById("item-desc").value.trim());
  fd.append("hours_ago", document.getElementById("time-offset").value);
  fd.append("contact", document.getElementById("contact-input").value.trim());
  fd.append("threshold", document.getElementById("threshold-slider").value);

  const preset = document.getElementById("location-preset").value;
  if (preset === "Custom Coordinates") {
    fd.append("location_name", "Custom Coordinates");
    fd.append("lat", document.getElementById("lat-input").value);
    fd.append("lon", document.getElementById("lon-input").value);
  } else {
    const [lat, lon] = LOCATION_PRESETS[preset];
    if (preset !== "Unknown Location") fd.append("location_name", preset);
    if (lat !== null) fd.append("lat", String(lat));
    if (lon !== null) fd.append("lon", String(lon));
  }

  const file = document.getElementById("item-photo").files?.[0];
  if (file) fd.append("photo", file);

  try {
    const res = await apiJson("/api/items", { method: "POST", body: fd });
    const t = res.trace;
    const steps = [
      el("div", "trace-step", t.vision_used ? `👁️ Vision Agent: ${t.ai_description}` : "📝 Text Mode: skipped Vision Agent."),
      el("div", "trace-step", `🧬 Embedding Engine: generated ${t.embedding_dim}-dim semantic vector.`),
      el("div", "trace-step", t.created_matches.length
        ? `🛡️ Verifier & Notifier: created match(es) ${JSON.stringify(t.created_matches)} and queued alert!`
        : "🎯 Matcher Agent: indexed report #"+res.item_id+" — monitoring for future matches."),
    ];
    traceBox.replaceChildren(...steps);
    showFlash(
      t.created_matches.length
        ? `Saved report #${res.item_id} and found ${t.created_matches.length} match(es)! Check Verify Ownership.`
        : `Saved report #${res.item_id}. Monitoring for future matches.`,
      "success",
    );
    await refreshState();
  } catch (err) {
    traceBox.replaceChildren(el("div", "trace-step", `❌ Error: ${err.message}`));
    showFlash(err.message, "error");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "🚀 Run AI Detective Pipeline";
  }
});

async function runDemoLoad(btn) {
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Seeding with Gemini…";
  clearFlash();
  try {
    const res = await apiJson("/api/demo/load", { method: "POST" });
    showFlash(`Loaded ${res.items.length} demo reports and created match(es): ${JSON.stringify(res.matches)}.`, "success");
    await refreshState();
  } catch (err) {
    showFlash(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
}

document.getElementById("load-demo-btn").addEventListener("click", (e) => runDemoLoad(e.currentTarget));
document.getElementById("hero-demo-btn").addEventListener("click", (e) => runDemoLoad(e.currentTarget));

document.getElementById("clear-demo-btn").addEventListener("click", async () => {
  await apiJson("/api/demo/clear", { method: "POST" });
  showFlash("Cleared all items, matches, and notifications.", "warning");
  await refreshState();
});

document.getElementById("rescan-btn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const threshold = parseFloat(document.getElementById("threshold-slider").value);
    const res = await apiJson("/api/rescan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ threshold }),
    });
    showFlash(
      res.created.length ? `Re-scan created ${res.created.length} new match(es): ${JSON.stringify(res.created)}` : "No new qualifying matches at current threshold.",
      res.created.length ? "success" : "warning",
    );
    await refreshState();
  } catch (err) {
    showFlash(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

setupValidationAria(document);
refreshState().catch((err) => showFlash(err.message, "error"));
