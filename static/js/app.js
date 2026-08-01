/* O2A front-end controller */
const O2A = (() => {
  // ---------------------------------------- helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  let toastTimer;
  function toast(msg, isErr = false) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.toggle("err", isErr);
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  function fmtTime(sec) {
    sec = Math.floor(sec || 0);
    const m = String(Math.floor(sec / 60)).padStart(2, "0");
    const s = String(sec % 60).padStart(2, "0");
    return `${m}:${s}`;
  }

  function fmtDate(iso) {
    if (!iso) return "-";
    try { return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); }
    catch (_) { return iso; }
  }

  // ---------------------------------------- ollama chip
  async function refreshChip() {
    const chip = $("#ollamaChip");
    if (!chip) return null;
    try {
      const s = await api("/api/status");
      const up = s.ollama.up;
      chip.classList.toggle("up", up);
      chip.classList.toggle("down", !up);
      $("#ollamaLabel").textContent = up ? `Ollama • ${s.ollama.model}` : "Ollama offline";
      return s;
    } catch (_) {
      chip.classList.add("down");
      $("#ollamaLabel").textContent = "Server error";
      return null;
    }
  }

  // ---------------------------------------- dashboard
  async function initDashboard() {
    const s = await refreshChip();
    if (s) {
      $("#statWorkflows").textContent = s.workflow_count;
      $("#statOllama").textContent = s.ollama.up ? "Online" : "Offline";
      $("#statModel").textContent = s.ollama.model || "-";
      $("#statRecorder").textContent = s.recorder.available ? "Ready" : "N/A";
      $("#statPlayer").textContent = s.player.available ? "Ready" : "N/A";
    }
    try {
      const list = await api("/api/workflows");
      const box = $("#recentList");
      if (!list.length) { box.innerHTML = `<div class="empty muted">No workflows yet. Record your first task -></div>`; return; }
      box.innerHTML = list.slice(0, 5).map((w) => `
        <div class="recent-item">
          <div><div class="r-name">${esc(w.name)}</div><div class="r-meta">${w.event_count} events • ${fmtDate(w.created_at)}</div></div>
          <a class="link" href="/workflows">Open</a>
        </div>`).join("");
    } catch (e) { toast(e.message, true); }
  }

  // ---------------------------------------- record
  function initRecord() {
    refreshChip();
    const btnStart = $("#btnStart"), btnStop = $("#btnStop");
    const card = $(".record-card");
    let poll, pendingEvents = [], pendingDuration = 0;

    async function tick() {
      try {
        const st = await api("/api/record/status");
        $("#capState").textContent = st.available ? "Active" : "Unavailable";
        if (st.recording) {
          $("#timer").textContent = fmtTime(st.elapsed);
          $("#evtCount").textContent = st.event_count;
        }
      } catch (_) {}
    }

    btnStart.addEventListener("click", async () => {
      try {
        const r = await api("/api/record/start", { method: "POST" });
        if (!r.ok) return toast(r.error, true);
        card.classList.add("live");
        $("#recState").textContent = "Recording... go do your task";
        btnStart.disabled = true; btnStop.disabled = false;
        toast("Recording started");
        poll = setInterval(tick, 500);
      } catch (e) { toast(e.message, true); }
    });

    btnStop.addEventListener("click", async () => {
      clearInterval(poll);
      try {
        const r = await api("/api/record/stop", { method: "POST" });
        card.classList.remove("live");
        $("#recState").textContent = "Stopped — tag any variable fields below";
        btnStart.disabled = false; btnStop.disabled = true;
        pendingEvents = r.events || [];
        pendingDuration = r.duration || 0;
        renderParamTagPanel(pendingEvents);
      } catch (e) { toast(e.message, true); }
    });

    function renderParamTagPanel(events) {
      const panel = $("#paramTagPanel");
      if (!panel) return;
      panel.hidden = false;
      const fills = events.filter(e => e.type === "fill");
      $("#paramTagList").innerHTML = fills.length
        ? fills.map((e) => `
          <div class="param-row">
            <span class="param-selector">${esc(e.selector)}</span>
            <span class="param-value">"${esc(e.value)}"</span>
            <input type="text" class="param-name-input" data-selector="${esc(e.selector)}"
                   placeholder="leave blank for fixed value, or name it e.g. amount">
          </div>`).join("")
        : `<div class="muted">No fillable fields recorded.</div>`;
      $("#btnSaveRecording").disabled = false;
    }

    const btnSave = $("#btnSaveRecording");
    if (btnSave) {
      btnSave.addEventListener("click", async () => {
        const paramMap = {};
        $$(".param-name-input").forEach(inp => {
          const name = inp.value.trim();
          if (name) paramMap[inp.dataset.selector] = name;
        });
        const taggedEvents = pendingEvents.map(e =>
          (e.type === "fill" && paramMap[e.selector]) ? { ...e, param: paramMap[e.selector] } : e
        );
        const body = {
          name: $("#wfName").value.trim(),
          description: $("#wfDesc").value.trim(),
          tags: $("#wfTags").value.split(",").map(t => t.trim()).filter(Boolean),
          duration: pendingDuration,
          events: taggedEvents,
        };
        try {
          const r = await api("/api/record/save", { method: "POST", body: JSON.stringify(body) });
          $("#recState").textContent = "Saved ✓";
          toast(`Saved "${r.workflow.name}"`);
          $("#wfName").value = ""; $("#wfDesc").value = ""; $("#wfTags").value = "";
          $("#paramTagPanel").hidden = true;
          pendingEvents = []; pendingDuration = 0;
        } catch (e) { toast(e.message, true); }
      });
    }

    tick();
  }

  // ---------------------------------------- workflows
  function initWorkflows() {
    refreshChip();
    const grid = $("#wfGrid");
    let current = null, playPoll;

    async function load() {
      try {
        const list = await api("/api/workflows");
        if (!list.length) { grid.innerHTML = `<div class="empty muted">No workflows yet. Record one to get started.</div>`; return; }
        grid.innerHTML = list.map((w) => `
          <div class="wf-card" data-id="${w.id}">
            <h3>${esc(w.name)}</h3>
            <div class="wf-desc">${esc(w.description || "No description.")}</div>
            <div class="chips">${(w.tags || []).map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div>
            ${(w.parameters && w.parameters.length) ? `<div class="chips params">${w.parameters.map(p => `<span class="chip param-chip">${esc(p)}</span>`).join("")}</div>` : ""}
            <div class="wf-foot">
              <span class="wf-meta">${w.event_count} events • ${Math.round(w.duration)}s</span>
              <span class="link">Details -></span>
            </div>
          </div>`).join("");
        $$(".wf-card", grid).forEach(c => c.addEventListener("click", () => openDrawer(c.dataset.id)));
      } catch (e) { toast(e.message, true); }
    }

    async function openDrawer(id) {
      try {
        const w = await api(`/api/workflows/${id}`);
        current = w;
        $("#dName").textContent = w.name;
        $("#dDesc").textContent = w.description || "No description.";
        $("#dTags").innerHTML = (w.tags || []).map(t => `<span class="chip">${esc(t)}</span>`).join("");
        $("#dEvents").textContent = (w.events || []).length;
        $("#dDuration").textContent = Math.round(w.duration || 0) + "s";
        $("#dCreated").textContent = fmtDate(w.created_at);
        $("#dTimeline").innerHTML = (w.events || []).slice(0, 200).map(renderEvent).join("") ||
          `<div class="muted">No events.</div>`;
        $("#drawer").hidden = false; $("#scrim").hidden = false;
      } catch (e) { toast(e.message, true); }
    }

    function renderEvent(e) {
      let label, cls, detail;
      if (e.type === "click") { label = "click"; cls = "tl-click"; detail = `${e.button} @ ${e.x}, ${e.y}`; }
      else if (e.type === "key") { label = "key"; cls = "tl-key"; detail = e.key; }
      else if (e.type === "scroll") { label = "scroll"; cls = "tl-scroll"; detail = `dy ${e.dy}`; }
      else if (e.type === "fill") { label = "fill"; cls = "tl-key"; detail = e.param ? `${e.selector} = "${e.value}" [${e.param}]` : `${e.selector} = "${e.value}"`; }
      else { label = e.type; cls = "tl-scroll"; detail = ""; }
      return `<div class="tl-item"><span class="tl-badge ${cls}">${label}</span><span>${esc(detail)}</span><span class="tl-time">${(e.t||0).toFixed(2)}s</span></div>`;
    }

    function closeDrawer() { $("#drawer").hidden = true; $("#scrim").hidden = true; current = null; }
    $("#dClose").addEventListener("click", closeDrawer);
    $("#scrim").addEventListener("click", closeDrawer);

    $("#dDelete").addEventListener("click", async () => {
      if (!current || !confirm(`Delete "${current.name}"?`)) return;
      try { await api(`/api/workflows/${current.id}`, { method: "DELETE" }); toast("Deleted"); closeDrawer(); load(); }
      catch (e) { toast(e.message, true); }
    });

    $("#dPlay").addEventListener("click", async () => {
      if (!current) return;
      try {
        const r = await api(`/api/workflows/${current.id}/play`, { method: "POST", body: JSON.stringify({ speed: 1 }) });
        if (!r.ok) return toast(r.error, true);
        toast("Running in 2s — switch to your target window!");
        closeDrawer();
        startPlayPoll();
      } catch (e) { toast(e.message, true); }
    });

    function startPlayPoll() {
      const bar = $("#playbar");
      bar.hidden = false;
      clearInterval(playPoll);
      playPoll = setInterval(async () => {
        try {
          const st = await api("/api/play/status");
          const pct = st.total ? Math.round((st.current / st.total) * 100) : 0;
          $("#playbarFill").style.width = pct + "%";
          $("#playbarText").textContent = st.playing ? `Playing "${st.workflow}" • ${st.current}/${st.total}` : "Finished";
          if (!st.playing) { clearInterval(playPoll); setTimeout(() => bar.hidden = true, 1500); }
        } catch (_) {}
      }, 400);
    }

    $("#btnStopPlay").addEventListener("click", async () => {
      await api("/api/play/stop", { method: "POST" }); toast("Playback stopped");
    });

    load();
  }

  // ---------------------------------------- agent
  function initAgent() {
    let lastPlan = null, runPoll;

    (async () => {
      const s = await refreshChip();
      if (s && s.ollama.models.length) {
        $("#modelSelect").innerHTML = `<option value="">Default (${s.ollama.model})</option>` +
          s.ollama.models.map(m => `<option value="${m}">${m}</option>`).join("");
      }
    })();

    $$(".suggestion").forEach(b => b.addEventListener("click", () => { $("#demand").value = b.textContent; }));

    $("#btnPlan").addEventListener("click", async () => {
      const demand = $("#demand").value.trim();
      if (!demand) return toast("Describe what you need first", true);
      const btn = $("#btnPlan"); btn.disabled = true; btn.textContent = "Thinking...";
      try {
        const plan = await api("/api/agent/plan", {
          method: "POST",
          body: JSON.stringify({ demand, model: $("#modelSelect").value || null }),
        });
        if (!plan.ok) return toast(plan.error, true);
        lastPlan = plan;
        renderPlan(plan);
      } catch (e) { toast(e.message, true); }
      finally { btn.disabled = false; btn.textContent = "Plan ✦"; }
    });

    function renderPlan(plan) {
      $("#planPanel").hidden = false;
      $("#runPanel").hidden = true;
      $("#reasoning").textContent = plan.reasoning || "";
      $("#confidence").textContent = plan.confidence ? `Confidence ${Math.round(plan.confidence * 100)}%` : "";
      const clarify = $("#clarify");
      if (plan.needs_clarification && plan.clarifying_question) {
        clarify.hidden = false; clarify.textContent = "❓ " + plan.clarifying_question;
      } else clarify.hidden = true;

      const steps = plan.steps || [];
      $("#planSteps").innerHTML = steps.length
        ? steps.map(s => {
            const paramEntries = Object.entries(s.params || {});
            const paramStr = paramEntries.length
              ? `<div class="plan-step-params">${paramEntries.map(([k, v]) => `<span class="chip param-chip">${esc(k)} = "${esc(v)}"</span>`).join("")}</div>`
              : "";
            return `<li><div><div class="plan-step-name">${esc(s.name)}</div><div class="plan-step-why">${esc(s.why || "")}</div>${paramStr}</div></li>`;
          }).join("")
        : `<li class="plan-step-name muted">No matching workflow found.</li>`;
      $("#btnRun").disabled = steps.length === 0;
    }

    $("#btnReplan").addEventListener("click", () => { $("#planPanel").hidden = true; lastPlan = null; });

    $("#btnRun").addEventListener("click", async () => {
      if (!lastPlan || !lastPlan.steps.length) return;
      try {
        await api("/api/agent/run", { method: "POST", body: JSON.stringify({ steps: lastPlan.steps }) });
        toast("Executing plan — switch to your target window!");
        $("#runPanel").hidden = false;
        startRunPoll();
      } catch (e) { toast(e.message, true); }
    });

    function startRunPoll() {
      clearInterval(runPoll);
      runPoll = setInterval(async () => {
        try {
          const st = await api("/api/agent/run/status");
          const log = st.log || [];
          $("#runLog").innerHTML = log.length ? log.map(l => `
            <div class="log-item">
              <span class="log-status log-${l.status}">${l.status}</span>
              <span>Step ${l.step}: ${esc(l.name || "-")}</span>
              ${l.error ? `<span class="muted">${esc(l.error)}</span>` : ""}
            </div>`).join("") : `<div class="muted">Starting...</div>`;
          if (!st.active) { clearInterval(runPoll); }
        } catch (_) {}
      }, 500);
    }
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // auto-refresh chip on every page
  document.addEventListener("DOMContentLoaded", refreshChip);

  return { initDashboard, initRecord, initWorkflows, initAgent, toast };
})();