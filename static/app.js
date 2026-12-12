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
  if (state.geminiKey) {
    headers["X-Gemini-Api-Key"] = state.geminiKey;
  }
  if (state.accessKey) {
    headers["Authorization"] = `Bearer ${state.accessKey}`;
  }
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

// ---------- Navigation & Filtering ----------
function initNav() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      state.activeTab = btn.dataset.tab;
      document.getElementById(`tab-${state.activeTab}`).classList.add("active");
      const titles = {
        assistant: "Assistant & Daily Briefing",
        tasks: "Tasks & To-Do",
        calendar: "Calendar & Schedule",
        reminders: "Reminders",
      };
      document.getElementById("page-title").textContent = titles[state.activeTab];
    });
  });

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.category = btn.dataset.category;
      refreshAll();
    });
  });
}

// ---------- Data Loading ----------
async function loadBriefing() {
  const tz = new Date().getTimezoneOffset();
  const data = await api(`/api/briefing?tz_offset=${tz}`);
  document.getElementById("briefing-greeting").textContent = `${data.greeting} — Daily Briefing`;
  document.getElementById("briefing-meta").textContent = `Date: ${data.date}`;
  document.getElementById("briefing-summary").textContent = data.summary;

  const s = data.stats;
  document.getElementById("briefing-stats").innerHTML = `
    <div class="stat-box"><div class="stat-value">${s.pending_tasks}</div><div class="stat-label">Pending Tasks</div></div>
    <div class="stat-box"><div class="stat-value">${s.high_priority}</div><div class="stat-label">High Priority</div></div>
    <div class="stat-box"><div class="stat-value">${s.today_events}</div><div class="stat-label">Events Today</div></div>
    <div class="stat-box"><div class="stat-value">${s.active_reminders}</div><div class="stat-label">Active Reminders</div></div>
  `;
}

async function loadTasks() {
  const q = state.category !== "all" ? `?category=${state.category}` : "";
  const data = await api(`/api/tasks${q}`);
  state.tasks = data.tasks;
  const pendingCount = state.tasks.filter((t) => !t.completed).length;
  document.getElementById("nav-tasks-count").textContent = pendingCount;
  renderTasks();
}

function renderTasks() {
  const el = document.getElementById("tasks-list");
  if (!state.tasks.length) {
    el.innerHTML = `<div class="card muted">No tasks yet. Add one above or ask DayFlow AI in chat!</div>`;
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
}

function renderEvents() {
  const el = document.getElementById("events-list");
  if (!state.events.length) {
    el.innerHTML = `<div class="card muted">No events scheduled for this view.</div>`;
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
}

function renderReminders() {
  const el = document.getElementById("reminders-list");
  if (!state.reminders.length) {
    el.innerHTML = `<div class="card muted">No active reminders.</div>`;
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
      "Hi! I'm DayFlow AI. Ask me to add office or personal tasks, schedule calendar events, set reminders, or generate your daily briefing."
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
      note.textContent = `Updated workspace (${okCount} action${okCount > 1 ? "s" : ""} applied)`;
      div.appendChild(note);
    }
  }
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

// ---------- Mutations ----------
window.toggleTask = async (id, completed) => {
  await api(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ completed }) });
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
    if (res.actions_taken && res.actions_taken.length) {
      await refreshAll();
    }
  } catch (err) {
    appendChatBubble("assistant", `Error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Send";
  }
}

function updateModePill(mode) {
  const pill = document.getElementById("ai-mode-pill");
  if (mode === "gemini" || state.geminiKey) {
    pill.textContent = "Mode: Gemini AI";
  } else {
    pill.textContent = "Mode: Local Smart Engine";
  }
}

// ---------- Focus Timer ----------
function renderFocus() {
  const m = String(Math.floor(state.focusSeconds / 60)).padStart(2, "0");
  const s = String(state.focusSeconds % 60).padStart(2, "0");
  document.getElementById("focus-display").textContent = `${m}:${s}`;
}

function initFocusTimer() {
  const toggleBtn = document.getElementById("focus-toggle");
  const resetBtn = document.getElementById("focus-reset");

  document.querySelectorAll(".focus-presets .chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      clearInterval(state.focusTimer);
      state.focusTimer = null;
      toggleBtn.textContent = "Start";
      const mins = Number(btn.dataset.minutes);
      state.focusDuration = mins * 60;
      state.focusSeconds = state.focusDuration;
      document.getElementById("focus-mode-label").textContent = `${mins}m Focus`;
      renderFocus();
    });
  });

  toggleBtn.addEventListener("click", () => {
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

  resetBtn.addEventListener("click", () => {
    clearInterval(state.focusTimer);
    state.focusTimer = null;
    toggleBtn.textContent = "Start";
    state.focusSeconds = state.focusDuration;
    renderFocus();
  });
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
}

async function bootstrapData() {
  try {
    await Promise.all([refreshAll(), loadChatHistory()]);
  } catch (err) {
    if (err.message !== "Authentication required") {
      showToast(err.message);
    }
  }
}

// ---------- Init ----------
document.addEventListener("DOMContentLoaded", async () => {
  initNav();
  initFocusTimer();

  document.getElementById("today-date-label").textContent = new Date().toLocaleDateString(undefined, {
    weekday: "long",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  document.getElementById("event-date").value = todayISO();
  document.getElementById("task-due-date").value = todayISO();

  const health = await api("/api/health").catch(() => ({ gemini_configured: false, auth_required: false }));
  state.authRequired = Boolean(health.auth_required);
  if (state.authRequired) {
    document.getElementById("lock-app-btn").classList.remove("hidden");
  }
  if (state.geminiKey || health.gemini_configured) {
    document.getElementById("ai-mode-pill").textContent = "Mode: Gemini AI";
  }

  // Auth form
  document.getElementById("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const key = document.getElementById("access-key-input").value.trim();
    try {
      await api("/api/auth/verify", {
        method: "POST",
        body: JSON.stringify({ access_key: key }),
      });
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

  // Forms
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
      if (res.conflicts && res.conflicts.length) {
        showToast(`Event scheduled (overlaps with ${res.conflicts[0].title})`);
      } else {
        showToast("Event scheduled");
      }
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

  // Notifications
  document.getElementById("notify-perm-btn").addEventListener("click", async () => {
    if (!("Notification" in window)) {
      showToast("Browser notifications not supported here");
      return;
    }
    const perm = await Notification.requestPermission();
    showToast(`Notification permission: ${perm}`);
  });

  // Settings modal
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
