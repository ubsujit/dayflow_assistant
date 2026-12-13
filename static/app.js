const state = {
  category: "all",
  activeTab: "assistant",
  tasks: [],
  events: [],
  reminders: [],
  geminiKey: localStorage.getItem("dayflow_gemini_key") || "",
  accessKey: sessionStorage.getItem("dayflow_access_key") || "",
  authRequired: false,
  focusSeconds: 25 * 60,
  focusDuration: 25 * 60,
  focusTimer: null,
  firedReminders: new Set(),
  orbThinking: false,
  orbEnergy: 0,
};

const todayISO = () => {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
};

function showToast(msg) {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function showAuthModal(showError = false) {
  const modal = document.getElementById("auth-modal");
  const err = document.getElementById("auth-error-msg");
  modal.classList.remove("hidden");
  err.classList.toggle("hidden", !showError);
  document.getElementById("access-key-input").focus();
}

function hideAuthModal() {
  document.getElementById("auth-modal").classList.add("hidden");
  document.getElementById("auth-error-msg").classList.add("hidden");
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.geminiKey) headers["X-Gemini-Api-Key"] = state.geminiKey;
  if (state.accessKey) headers["Authorization"] = `Bearer ${state.accessKey}`;
  const res = await fetch(path, { ...options, headers });
  if (res.status === 401 && path !== "/api/auth/verify") {
    state.accessKey = "";
    sessionStorage.removeItem("dayflow_access_key");
    showAuthModal(false);
    throw new Error("Authentication required");
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

// ---------- Sculpted 3D Glass Core + Gyroscopic Rings (Retina Canvas) ----------
function init3DCore() {
  const canvas = document.getElementById("ai-orb-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  const cx = w / 2;
  const cy = h / 2;

  let t = 0;
  let mx = 0;
  let my = 0;
  window.addEventListener("mousemove", (e) => {
    mx = (e.clientX / window.innerWidth - 0.5) * 2;
    my = (e.clientY / window.innerHeight - 0.5) * 2;
  });

  const rings = [
    { rx: 138, ry: 44, tilt: 0.42, speed: 0.9, color: "#ea4b35" },
    { rx: 152, ry: 52, tilt: -0.58, speed: -0.7, color: "#0284c7" },
    { rx: 126, ry: 40, tilt: 1.25, speed: 1.15, color: "#7c3aed" },
  ];

  function drawRing(ring, phase, backHalf) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(ring.tilt + mx * 0.12);
    ctx.beginPath();
    const start = backHalf ? Math.PI : 0;
    const end = backHalf ? Math.PI * 2 : Math.PI;
    ctx.ellipse(0, 0, ring.rx, ring.ry, 0, start, end);
    ctx.strokeStyle = ring.color;
    ctx.globalAlpha = backHalf ? 0.16 : 0.48;
    ctx.lineWidth = backHalf ? 1.5 : 2.2;
    ctx.stroke();

    // Orbiting satellite node on front/back
    const ang = phase * ring.speed;
    const isBack = Math.sin(ang) < 0;
    if (isBack === backHalf) {
      const px = Math.cos(ang) * ring.rx;
      const py = Math.sin(ang) * ring.ry;
      ctx.globalAlpha = backHalf ? 0.35 : 0.95;
      ctx.fillStyle = ring.color;
      ctx.beginPath();
      ctx.arc(px, py, backHalf ? 3.5 : 5.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  function render() {
    ctx.clearRect(0, 0, w, h);
    const speed = state.orbThinking ? 0.055 : 0.016;
    t += speed;
    if (state.orbEnergy > 0) state.orbEnergy = Math.max(0, state.orbEnergy - 0.025);

    const breathe = Math.sin(t * 1.8) * 4 + state.orbEnergy * 10;
    const R = 84 + breathe;

    // 1. Back halves of 3D gyroscopic rings
    rings.forEach((r) => drawRing(r, t, true));

    // 2. Sculpted 3D Iridescent Glass Sphere
    const lx = cx - 28 + mx * 16;
    const ly = cy - 30 + my * 16;

    // Outer ambient shadow
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R + 8, 0, Math.PI * 2);
    const halo = ctx.createRadialGradient(cx, cy, R * 0.6, cx, cy, R + 28);
    halo.addColorStop(0, "rgba(234, 75, 53, 0.22)");
    halo.addColorStop(0.55, "rgba(124, 58, 237, 0.12)");
    halo.addColorStop(1, "rgba(255, 255, 255, 0)");
    ctx.fillStyle = halo;
    ctx.fill();
    ctx.restore();

    // Main volumetric glass gradient
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.clip();

    const baseGrad = ctx.createRadialGradient(lx, ly, R * 0.1, cx, cy, R * 1.15);
    if (state.category === "office") {
      baseGrad.addColorStop(0, "#ffffff");
      baseGrad.addColorStop(0.35, "#bae6fd");
      baseGrad.addColorStop(0.72, "#0284c7");
      baseGrad.addColorStop(1, "#1e3a8a");
    } else if (state.category === "personal") {
      baseGrad.addColorStop(0, "#ffffff");
      baseGrad.addColorStop(0.35, "#ddd6fe");
      baseGrad.addColorStop(0.72, "#7c3aed");
      baseGrad.addColorStop(1, "#3b0764");
    } else {
      baseGrad.addColorStop(0, "#ffffff");
      baseGrad.addColorStop(0.32, "#fed7aa");
      baseGrad.addColorStop(0.66, "#ea4b35");
      baseGrad.addColorStop(1, "#6d28d9");
    }
    ctx.fillStyle = baseGrad;
    ctx.fillRect(cx - R, cy - R, R * 2, R * 2);

    // Moving liquid aurora ribbon inside the sphere
    for (let i = 0; i < 2; i++) {
      const rx = cx + Math.cos(t * (1.2 + i * 0.4) + i * 2) * 32;
      const ry = cy + Math.sin(t * (1.1 + i * 0.5) + i) * 28;
      const blob = ctx.createRadialGradient(rx, ry, 4, rx, ry, R * 0.72);
      blob.addColorStop(0, i === 0 ? "rgba(255,255,255,0.65)" : "rgba(56,189,248,0.45)");
      blob.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = blob;
      ctx.beginPath();
      ctx.arc(rx, ry, R * 0.72, 0, Math.PI * 2);
      ctx.fill();
    }

    // Crisp specular glass highlight (VisionOS lens sheen)
    ctx.beginPath();
    ctx.ellipse(cx - R * 0.28, cy - R * 0.34, R * 0.42, R * 0.22, -0.55, 0, Math.PI * 2);
    const spec = ctx.createLinearGradient(cx - R * 0.6, cy - R * 0.6, cx, cy);
    spec.addColorStop(0, "rgba(255, 255, 255, 0.92)");
    spec.addColorStop(1, "rgba(255, 255, 255, 0.05)");
    ctx.fillStyle = spec;
    ctx.fill();

    // Rim reflection
    ctx.strokeStyle = "rgba(255, 255, 255, 0.65)";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(cx, cy, R - 1.5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // 3. Front halves of 3D gyroscopic rings
    rings.forEach((r) => drawRing(r, t, false));

    requestAnimationFrame(render);
  }
  requestAnimationFrame(render);
}

// ---------- n8n-Style Dynamic Bezier Flow Connectors ----------
function drawFlowWires() {
  const stage = document.getElementById("spatial-stage");
  const svg = document.getElementById("flow-svg");
  const core = document.getElementById("ai-orb-canvas");
  if (!stage || !svg || !core || window.innerWidth <= 1040) return;

  const sRect = stage.getBoundingClientRect();
  const cRect = core.getBoundingClientRect();
  const coreCenter = {
    x: cRect.left - sRect.left + cRect.width / 2,
    y: cRect.top - sRect.top + cRect.height / 2,
  };

  const links = [
    { port: "office", color: "#0284c7" },
    { port: "personal", color: "#7c3aed" },
    { port: "calendar", color: "#0d9488" },
    { port: "reminders", color: "#d97706" },
  ];

  let html = "";
  links.forEach(({ port, color }) => {
    const el = document.querySelector(`[data-port="${port}"]`);
    if (!el) return;
    const pRect = el.getBoundingClientRect();
    const px = pRect.left - sRect.left + pRect.width / 2;
    const py = pRect.top - sRect.top + pRect.height / 2;
    const midX = (px + coreCenter.x) / 2;
    const d = `M ${coreCenter.x} ${coreCenter.y} C ${midX} ${coreCenter.y}, ${midX} ${py}, ${px} ${py}`;
    html += `<path class="flow-wire-base" d="${d}" />`;
    html += `<path class="flow-wire-active" d="${d}" stroke="${color}" />`;
  });
  svg.innerHTML = html;
}

// ---------- Real 3D Mouse Tilt on Spatial Cards ----------
function init3DTilt() {
  document.querySelectorAll(".tilt-card").forEach((card) => {
    card.addEventListener("mousemove", (e) => {
      const r = card.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width;
      const y = (e.clientY - r.top) / r.height;
      const rotY = (x - 0.5) * 9;
      const rotX = (0.5 - y) * 9;
      card.style.setProperty("--mx", `${Math.round(x * 100)}%`);
      card.style.setProperty("--my", `${Math.round(y * 100)}%`);
      card.style.transform = `perspective(900px) rotateX(${rotX}deg) rotateY(${rotY}deg) translateY(-2px)`;
    });
    card.addEventListener("mouseleave", () => {
      card.style.transform = "";
    });
  });
}

function pulseNode(nodeId) {
  const el = document.getElementById(nodeId);
  if (!el) return;
  el.classList.add("pulse-hit");
  setTimeout(() => el.classList.remove("pulse-hit"), 1200);
}

function setOrbState(thinking, label) {
  state.orbThinking = thinking;
  const el = document.getElementById("orb-state-label");
  if (el && label) el.textContent = label.toUpperCase();
}

// ---------- Navigation & Filtering ----------
function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".dock-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tab}`);
  });
  if (tab === "assistant") {
    requestAnimationFrame(drawFlowWires);
  }
}

function initNav() {
  document.querySelectorAll(".dock-item").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.querySelectorAll(".spatial-node[data-target-tab]").forEach((node) => {
    node.addEventListener("click", () => switchTab(node.dataset.targetTab));
  });

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.category = btn.dataset.category;
      document.body.dataset.workspace = state.category;
      state.orbEnergy = 0.9;
      refreshAll();
    });
  });

  window.addEventListener("resize", drawFlowWires);
}

// ---------- Data Loading & Spatial Previews ----------
async function loadBriefing() {
  const tz = new Date().getTimezoneOffset();
  const data = await api(`/api/briefing?tz_offset=${tz}`);
  document.getElementById("briefing-greeting").textContent = data.greeting;
  document.getElementById("briefing-summary").textContent = data.summary;

  const s = data.stats;
  document.getElementById("metric-office").textContent = s.office_pending;
  document.getElementById("metric-personal").textContent = s.personal_pending;
  document.getElementById("metric-events").textContent = s.today_events;
  document.getElementById("metric-reminders").textContent = s.active_reminders;

  const total = s.office_pending + s.personal_pending + s.completed_tasks;
  const officePct = total ? (s.office_pending / total) * 100 : 0;
  const personalPct = total ? (s.personal_pending / total) * 100 : 0;
  const donePct = total ? (s.completed_tasks / total) * 100 : 0;
  document.getElementById("seg-office").style.width = `${officePct}%`;
  document.getElementById("seg-personal").style.width = `${personalPct}%`;
  document.getElementById("seg-done").style.width = `${donePct}%`;
  document.getElementById("workload-ratio-label").textContent = total
    ? `${Math.round(donePct)}% done · ${s.pending_tasks} open`
    : "No tasks yet";
}

async function loadTasks() {
  const q = state.category !== "all" ? `?category=${state.category}` : "";
  const data = await api(`/api/tasks${q}`);
  state.tasks = data.tasks;
  const pending = state.tasks.filter((t) => !t.completed);
  document.getElementById("nav-tasks-count").textContent = pending.length;
  renderTasks();
  renderSpatialTaskPreviews();
}

function renderSpatialTaskPreviews() {
  const office = state.tasks.filter((t) => !t.completed && t.category === "office").slice(0, 3);
  const personal = state.tasks.filter((t) => !t.completed && t.category === "personal").slice(0, 3);

  const renderRows = (items, emptyText) =>
    items.length
      ? items
          .map(
            (t) => `
          <div class="mini-row">
            <span class="mini-row-title">${escapeHtml(t.title)}</span>
            <span class="tag tag-${t.priority}">${t.priority}</span>
          </div>`
          )
          .join("")
      : `<div class="mini-empty">${emptyText}</div>`;

  document.getElementById("preview-office").innerHTML = renderRows(office, "All clear in Office");
  document.getElementById("preview-personal").innerHTML = renderRows(personal, "No personal errands");
  requestAnimationFrame(drawFlowWires);
}

function renderTasks() {
  const el = document.getElementById("tasks-list");
  if (!state.tasks.length) {
    el.innerHTML = `<div class="glass-card muted">No tasks yet. Add one above or command DayFlow AI!</div>`;
    return;
  }
  el.innerHTML = state.tasks
    .map(
      (t) => `
      <div class="item-card ${t.completed ? "completed" : ""}">
        <div class="item-main">
          <input type="checkbox" ${t.completed ? "checked" : ""} onchange="toggleTask(${t.id}, this.checked)" />
          <div>
            <div class="item-title">${escapeHtml(t.title)}</div>
            <div class="item-meta">
              <span class="tag tag-${t.category}">${t.category}</span>
              <span class="tag tag-${t.priority}">${t.priority}</span>
              ${t.due_date ? `<span>Due: ${escapeHtml(t.due_date)}</span>` : ""}
              <span>~${t.estimated_minutes} min</span>
            </div>
          </div>
        </div>
        <div class="item-actions">
          <button class="btn btn-danger btn-sm" onclick="deleteTask(${t.id})">Delete</button>
        </div>
      </div>`
    )
    .join("");
}

async function loadEvents() {
  const params = new URLSearchParams();
  if (state.category !== "all") params.set("category", state.category);
  const filterDate = document.getElementById("calendar-filter-date").value;
  if (filterDate) params.set("date", filterDate);
  const qs = params.toString() ? `?${params.toString()}` : "";
  const data = await api(`/api/events${qs}`);
  state.events = data.events;
  document.getElementById("nav-events-count").textContent = state.events.length;
  renderEvents();

  const preview = document.getElementById("preview-events");
  const slice = state.events.slice(0, 3);
  preview.innerHTML = slice.length
    ? slice
        .map(
          (ev) => `
        <div class="mini-row">
          <span class="mini-row-title">${escapeHtml(ev.title)}</span>
          <span class="muted">${escapeHtml(ev.start_time)}</span>
        </div>`
        )
        .join("")
    : `<div class="mini-empty">Calendar is open today</div>`;
  requestAnimationFrame(drawFlowWires);
}

function renderEvents() {
  const el = document.getElementById("events-list");
  if (!state.events.length) {
    el.innerHTML = `<div class="glass-card muted">No events scheduled for this view.</div>`;
    return;
  }
  el.innerHTML = state.events
    .map(
      (ev) => `
      <div class="item-card">
        <div class="item-main">
          <div>
            <div class="item-title">${escapeHtml(ev.title)}</div>
            <div class="item-meta">
              <span class="tag tag-${ev.category}">${ev.category}</span>
              <span>${escapeHtml(ev.date)} | ${escapeHtml(ev.start_time)} - ${escapeHtml(ev.end_time)}</span>
              ${ev.location ? `<span>Location: ${escapeHtml(ev.location)}</span>` : ""}
            </div>
          </div>
        </div>
        <div class="item-actions">
          <button class="btn btn-danger btn-sm" onclick="deleteEvent(${ev.id})">Delete</button>
        </div>
      </div>`
    )
    .join("");
}

async function loadReminders() {
  const q = state.category !== "all" ? `?category=${state.category}` : "";
  const data = await api(`/api/reminders${q}`);
  state.reminders = data.reminders;
  document.getElementById("nav-reminders-count").textContent = state.reminders.length;
  renderReminders();

  const nextEl = document.getElementById("preview-reminders");
  if (state.reminders.length) {
    const r = state.reminders[0];
    nextEl.textContent = `Next: ${r.title} (${r.remind_at.slice(11, 16)})`;
  } else {
    nextEl.textContent = "No active alerts";
  }
}

function renderReminders() {
  const el = document.getElementById("reminders-list");
  if (!state.reminders.length) {
    el.innerHTML = `<div class="glass-card muted">No active reminders.</div>`;
    return;
  }
  el.innerHTML = state.reminders
    .map(
      (r) => `
      <div class="item-card">
        <div class="item-main">
          <div>
            <div class="item-title">${escapeHtml(r.title)}</div>
            <div class="item-meta">
              <span class="tag tag-${r.category}">${r.category}</span>
              <span>At: ${escapeHtml(r.remind_at.replace("T", " "))}</span>
            </div>
          </div>
        </div>
        <div class="item-actions">
          <button class="btn btn-ghost btn-sm" onclick="dismissReminder(${r.id})">Dismiss</button>
          <button class="btn btn-danger btn-sm" onclick="deleteReminder(${r.id})">Delete</button>
        </div>
      </div>`
    )
    .join("");
}

async function loadChatHistory() {
  const data = await api("/api/chat/history");
  const container = document.getElementById("chat-messages");
  container.innerHTML = "";
  if (!data.messages.length) {
    appendChatBubble(
      "assistant",
      "DayFlow Core online. Tell me to add tasks, schedule events, set reminders, or synthesize your day."
    );
    return;
  }
  data.messages.forEach((m) => {
    let actions = [];
    try {
      actions = JSON.parse(m.actions_json || "[]");
    } catch (_) {}
    appendChatBubble(m.role, m.content, actions);
  });
}

function appendChatBubble(role, text, actions = []) {
  const container = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = text;
  if (actions && actions.length) {
    const okCount = actions.filter((a) => a.status === "ok").length;
    if (okCount > 0) {
      const note = document.createElement("div");
      note.className = "msg-actions";
      note.textContent = `Synced to spatial canvas (${okCount} action${okCount > 1 ? "s" : ""})`;
      div.appendChild(note);
    }
  }
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

// ---------- Mutations ----------
window.toggleTask = async (id, completed) => {
  await api(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ completed }) });
  state.orbEnergy = 0.8;
  await refreshAll();
};

window.deleteTask = async (id) => {
  await api(`/api/tasks/${id}`, { method: "DELETE" });
  showToast("Task deleted");
  await refreshAll();
};

window.deleteEvent = async (id) => {
  await api(`/api/events/${id}`, { method: "DELETE" });
  showToast("Event deleted");
  await refreshAll();
};

window.dismissReminder = async (id) => {
  await api(`/api/reminders/${id}`, { method: "PATCH", body: JSON.stringify({ dismissed: true }) });
  showToast("Reminder dismissed");
  await refreshAll();
};

window.deleteReminder = async (id) => {
  await api(`/api/reminders/${id}`, { method: "DELETE" });
  showToast("Reminder deleted");
  await refreshAll();
};

async function sendChatMessage(message) {
  appendChatBubble("user", message);
  const btn = document.getElementById("chat-send-btn");
  btn.disabled = true;
  btn.textContent = "...";
  setOrbState(true, "Synthesizing...");
  try {
    const res = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        timezone_offset_minutes: new Date().getTimezoneOffset(),
      }),
    });
    appendChatBubble("assistant", res.reply, res.actions_taken);
    updateModePill(res.mode);
    state.orbEnergy = 1.0;

    if (res.actions_taken && res.actions_taken.length) {
      res.actions_taken.forEach((a) => {
        if (a.type === "create_task" || a.type === "complete_task") {
          pulseNode(a.item?.category === "personal" ? "node-personal" : "node-office");
        } else if (a.type === "create_event") {
          pulseNode("node-calendar");
        } else if (a.type === "create_reminder") {
          pulseNode("node-focus");
        }
      });
      setOrbState(false, "Flow Updated");
      await refreshAll();
    } else {
      setOrbState(false, "DayFlow Core Online");
    }
  } catch (err) {
    appendChatBubble("assistant", `Error: ${err.message}`);
    setOrbState(false, "DayFlow Core Online");
  } finally {
    btn.disabled = false;
    btn.textContent = "Run";
  }
}

function updateModePill(mode) {
  const pill = document.getElementById("ai-mode-text");
  if (!pill) return;
  pill.textContent = mode === "gemini" || state.geminiKey ? "Gemini AI" : "Local Engine";
}

// ---------- Radial Focus Timer ----------
function renderFocus() {
  const m = String(Math.floor(state.focusSeconds / 60)).padStart(2, "0");
  const s = String(state.focusSeconds % 60).padStart(2, "0");
  document.getElementById("focus-display").textContent = `${m}:${s}`;
  const ring = document.getElementById("focus-ring-progress");
  if (ring) {
    const circumference = 2 * Math.PI * 50;
    const progress = state.focusDuration ? state.focusSeconds / state.focusDuration : 1;
    ring.style.strokeDashoffset = String(circumference * (1 - progress));
  }
}

function initFocusTimer() {
  const toggleBtn = document.getElementById("focus-toggle");
  const resetBtn = document.getElementById("focus-reset");

  document.querySelectorAll(".focus-presets .chip-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      clearInterval(state.focusTimer);
      state.focusTimer = null;
      toggleBtn.textContent = "Start";
      const mins = Number(btn.dataset.minutes);
      state.focusDuration = mins * 60;
      state.focusSeconds = state.focusDuration;
      document.getElementById("focus-mode-label").textContent = `${mins}m Deep Work`;
      renderFocus();
    });
  });

  toggleBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (state.focusTimer) {
      clearInterval(state.focusTimer);
      state.focusTimer = null;
      toggleBtn.textContent = "Start";
      return;
    }
    toggleBtn.textContent = "Pause";
    state.focusTimer = setInterval(() => {
      if (state.focusSeconds > 0) {
        state.focusSeconds -= 1;
        renderFocus();
      } else {
        clearInterval(state.focusTimer);
        state.focusTimer = null;
        toggleBtn.textContent = "Start";
        showToast("Focus session complete! Take a short break.");
      }
    }, 1000);
  });

  resetBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    clearInterval(state.focusTimer);
    state.focusTimer = null;
    toggleBtn.textContent = "Start";
    state.focusSeconds = state.focusDuration;
    renderFocus();
  });
  renderFocus();
}

// ---------- Reminder Polling ----------
function checkDueReminders() {
  const now = new Date();
  state.reminders.forEach((r) => {
    if (r.dismissed || state.firedReminders.has(r.id)) return;
    const target = new Date(r.remind_at);
    if (!Number.isNaN(target.getTime()) && target <= now) {
      state.firedReminders.add(r.id);
      showToast(`Reminder: ${r.title}`);
      if ("Notification" in window && Notification.permission === "granted") {
        new Notification("DayFlow AI Reminder", { body: r.title });
      }
    }
  });
}

async function refreshAll() {
  await Promise.all([loadBriefing(), loadTasks(), loadEvents(), loadReminders()]);
  requestAnimationFrame(drawFlowWires);
}

async function bootstrapData() {
  try {
    await Promise.all([refreshAll(), loadChatHistory()]);
  } catch (err) {
    if (err.message !== "Authentication required") showToast(err.message);
  }
}

// ---------- Init ----------
document.addEventListener("DOMContentLoaded", async () => {
  init3DCore();
  init3DTilt();
  initNav();
  initFocusTimer();
  requestAnimationFrame(drawFlowWires);

  document.getElementById("today-date-label").textContent = new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });
  document.getElementById("event-date").value = todayISO();
  document.getElementById("task-due-date").value = todayISO();

  const health = await api("/api/health").catch(() => ({ gemini_configured: false, auth_required: false }));
  state.authRequired = Boolean(health.auth_required);
  if (state.authRequired) document.getElementById("lock-app-btn").classList.remove("hidden");
  if (state.geminiKey || health.gemini_configured) updateModePill("gemini");

  document.getElementById("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const key = document.getElementById("access-key-input").value.trim();
    try {
      await api("/api/auth/verify", { method: "POST", body: JSON.stringify({ access_key: key }) });
      state.accessKey = key;
      sessionStorage.setItem("dayflow_access_key", key);
      document.getElementById("access-key-input").value = "";
      hideAuthModal();
      await bootstrapData();
    } catch (_) {
      showAuthModal(true);
    }
  });

  document.getElementById("lock-app-btn").addEventListener("click", () => {
    state.accessKey = "";
    sessionStorage.removeItem("dayflow_access_key");
    showAuthModal(false);
  });

  document.getElementById("chat-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("chat-input");
    const msg = input.value.trim();
    if (!msg) return;
    input.value = "";
    await sendChatMessage(msg);
  });

  document.querySelectorAll(".quick-prompt").forEach((btn) => {
    btn.addEventListener("click", () => sendChatMessage(btn.dataset.prompt));
  });

  document.getElementById("clear-chat-btn").addEventListener("click", async () => {
    await api("/api/chat/history", { method: "DELETE" });
    await loadChatHistory();
  });

  document.getElementById("refresh-briefing-btn").addEventListener("click", loadBriefing);

  document.getElementById("task-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/tasks", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("task-title").value.trim(),
        category: document.getElementById("task-category").value,
        priority: document.getElementById("task-priority").value,
        due_date: document.getElementById("task-due-date").value || null,
        estimated_minutes: Number(document.getElementById("task-minutes").value || 30),
      }),
    });
    document.getElementById("task-title").value = "";
    showToast("Task added");
    await refreshAll();
  });

  document.getElementById("event-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/events", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("event-title").value.trim(),
          category: document.getElementById("event-category").value,
          date: document.getElementById("event-date").value,
          start_time: document.getElementById("event-start").value,
          end_time: document.getElementById("event-end").value,
          location: document.getElementById("event-location").value.trim(),
        }),
      });
      document.getElementById("event-title").value = "";
      document.getElementById("event-location").value = "";
      showToast(res.conflicts?.length ? `Scheduled (overlaps ${res.conflicts[0].title})` : "Event scheduled");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("calendar-filter-date").addEventListener("change", loadEvents);
  document.getElementById("calendar-show-all").addEventListener("click", () => {
    document.getElementById("calendar-filter-date").value = "";
    loadEvents();
  });

  document.getElementById("reminder-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/reminders", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("reminder-title").value.trim(),
        category: document.getElementById("reminder-category").value,
        remind_at: document.getElementById("reminder-at").value,
      }),
    });
    document.getElementById("reminder-title").value = "";
    showToast("Reminder set");
    await refreshAll();
  });

  document.getElementById("notify-perm-btn").addEventListener("click", async () => {
    if (!("Notification" in window)) return showToast("Browser notifications not supported here");
    const perm = await Notification.requestPermission();
    showToast(`Notification permission: ${perm}`);
  });

  const modal = document.getElementById("settings-modal");
  document.getElementById("open-settings-btn").addEventListener("click", () => {
    document.getElementById("gemini-key-input").value = state.geminiKey;
    modal.classList.remove("hidden");
  });
  document.getElementById("close-settings-btn").addEventListener("click", () => modal.classList.add("hidden"));
  document.getElementById("save-settings-btn").addEventListener("click", () => {
    const key = document.getElementById("gemini-key-input").value.trim();
    state.geminiKey = key;
    if (key) localStorage.setItem("dayflow_gemini_key", key);
    else localStorage.removeItem("dayflow_gemini_key");
    updateModePill(key ? "gemini" : "local");
    modal.classList.add("hidden");
    showToast(key ? "Gemini API key saved" : "Using local smart engine");
  });
  document.getElementById("clear-key-btn").addEventListener("click", () => {
    state.geminiKey = "";
    localStorage.removeItem("dayflow_gemini_key");
    document.getElementById("gemini-key-input").value = "";
    updateModePill("local");
    showToast("Gemini API key removed");
  });

  if (state.authRequired && !state.accessKey) {
    showAuthModal(false);
  } else {
    await bootstrapData();
  }
  setInterval(checkDueReminders, 15000);
});
