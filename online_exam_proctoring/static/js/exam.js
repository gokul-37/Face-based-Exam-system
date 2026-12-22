/* =====================================================================
   exam.js — Timed MCQ UI, auto-save answers, and 2-second frame monitor
   ===================================================================== */
(function () {
  const cfg = window.EXAM_DATA;
  if (!cfg) return;

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const questions = cfg.questions || [];
  const answers = { ...(cfg.savedAnswers || {}) };
  let currentIdx = 0;
  let remaining = Number(cfg.remainingSeconds || 0);
  let submitted = false;

  const timerEl = document.getElementById("exam-timer");
  const saveEl = document.getElementById("save-status");
  const paletteEl = document.getElementById("question-palette");
  const qCounterEl = document.getElementById("q-counter");
  const qMarksEl = document.getElementById("q-marks");
  const qTextEl = document.getElementById("q-text");
  const qOptionsEl = document.getElementById("q-options");
  const prevBtn = document.getElementById("btn-prev");
  const nextBtn = document.getElementById("btn-next");
  const submitForm = document.getElementById("submit-exam-form");
  const warningEl = document.getElementById("proctor-warning");
  const flagChip = document.getElementById("flag-chip");
  const monitorVideo = document.getElementById("monitor-video");
  const monitorCanvas = document.getElementById("monitor-canvas");
  const monitorBadge = document.getElementById("monitor-badge");
  const monitorCaption = document.getElementById("monitor-caption");
  const miniLog = document.getElementById("mini-log");

  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(sec));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h > 0) return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  function renderPalette() {
    paletteEl.innerHTML = "";
    questions.forEach((q, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "palette-pill";
      if (idx === currentIdx) btn.classList.add("is-current");
      if (answers[String(q.id)]) btn.classList.add("is-answered");
      btn.textContent = String(idx + 1);
      btn.addEventListener("click", () => {
        currentIdx = idx;
        renderQuestion();
      });
      paletteEl.appendChild(btn);
    });
  }

  async function saveAnswer(questionId, option) {
    answers[String(questionId)] = option;
    renderPalette();
    saveEl.textContent = "Saving...";
    try {
      const resp = await fetch(cfg.urls.saveAnswer, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ question_id: questionId, selected_option: option }),
      });
      const data = await resp.json();
      if (data.expired && data.redirect) {
        submitted = true;
        window.location.href = data.redirect;
        return;
      }
      if (data.ok) {
        saveEl.textContent = "Saved";
        if (typeof data.remaining_seconds === "number") remaining = data.remaining_seconds;
      } else {
        saveEl.textContent = "Save failed";
      }
    } catch {
      saveEl.textContent = "Offline — retry";
    }
  }

  function renderQuestion() {
    const q = questions[currentIdx];
    if (!q) return;
    qCounterEl.textContent = `Question ${currentIdx + 1} of ${questions.length}`;
    qMarksEl.textContent = `${q.marks} Mark${q.marks === 1 ? "" : "s"}`;
    qTextEl.textContent = q.question_text;

    const chosen = answers[String(q.id)] || null;
    const opts = [
      ["A", q.option_a],
      ["B", q.option_b],
      ["C", q.option_c],
      ["D", q.option_d],
    ];
    qOptionsEl.innerHTML = "";
    opts.forEach(([key, label]) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "exam-option";
      btn.setAttribute("role", "radio");
      btn.setAttribute("aria-checked", chosen === key ? "true" : "false");
      if (chosen === key) btn.classList.add("is-selected");
      btn.innerHTML = `<span class="opt-dot"></span><strong>${key}.</strong><span></span>`;
      btn.querySelector("span:last-child").textContent = label;
      btn.addEventListener("click", () => {
        saveAnswer(q.id, key);
        renderQuestion();
      });
      qOptionsEl.appendChild(btn);
    });

    prevBtn.disabled = currentIdx === 0;
    nextBtn.disabled = currentIdx === questions.length - 1;
    renderPalette();
  }

  prevBtn.addEventListener("click", () => {
    if (currentIdx > 0) {
      currentIdx--;
      renderQuestion();
    }
  });
  nextBtn.addEventListener("click", () => {
    if (currentIdx < questions.length - 1) {
      currentIdx++;
      renderQuestion();
    }
  });

  // Countdown timer synced from server; auto-submits when it hits 0.
  timerEl.textContent = fmtTime(remaining);
  setInterval(() => {
    if (submitted) return;
    remaining = Math.max(0, remaining - 1);
    timerEl.textContent = fmtTime(remaining);
    if (remaining <= 60) timerEl.classList.add("is-urgent");
    if (remaining === 0) {
      submitted = true;
      submitForm.onsubmit = null;
      submitForm.submit();
    }
  }, 1000);

  // Append newly logged events to right-rail log card.
  function prependLog(ev) {
    const li = document.createElement("li");
    li.className = "log-entry log-warn";
    const t = (ev.started_at || "").slice(11, 19);
    li.innerHTML = `<strong>${ev.event_type.toUpperCase()}</strong> <span class="mono">${t}</span><div>${ev.details || ""}</div>`;
    miniLog.prepend(li);
  }

  const maxFlags = Number(cfg.maxFlags || 4);

  function updateFlagChip(count) {
    flagChip.textContent = `Flags: ${count} / ${maxFlags}`;
    if (count >= maxFlags - 1) {
      flagChip.className = "status-chip chip-error";
    } else if (count >= 1) {
      flagChip.className = "status-chip chip-warn";
    } else {
      flagChip.className = "status-chip chip-ok";
    }
  }

  function handleTermination(data) {
    submitted = true;
    warningEl.hidden = false;
    warningEl.textContent = data.warning || `Exam stopped automatically: ${maxFlags} / ${maxFlags} flags registered.`;
    warningEl.style.background = "#f5e2e2";
    warningEl.style.borderColor = "#4d1717";
    warningEl.style.color = "#3a090a";
    if (typeof data.flag_count === "number") updateFlagChip(data.flag_count);
    setTimeout(() => {
      window.location.href = data.redirect || cfg.urls.result;
    }, 900);
  }

  async function reportCameraOff(reason) {
    if (submitted) return;
    warningEl.hidden = false;
    warningEl.textContent = `Warning: ${reason}. Please restore your webcam.`;
    monitorBadge.textContent = "Camera Off";
    monitorBadge.className = "mini-status-pill is-warn";
    try {
      const resp = await fetch(cfg.urls.cameraOff, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ reason }),
      });
      const data = await resp.json();
      if (typeof data.flag_count === "number") updateFlagChip(data.flag_count);
      (data.logged_events || []).forEach(prependLog);
      if (data.terminated) handleTermination(data);
    } catch {
      // ignore transient network errors
    }
  }

  async function reportDistraction(state, reason) {
    if (submitted || !cfg.urls.distraction) return;
    if (state === "away") {
      warningEl.hidden = false;
      warningEl.textContent = `Warning: ${reason}. Stay on the exam tab.`;
    }
    try {
      const resp = await fetch(cfg.urls.distraction, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ state, reason }),
      });
      const data = await resp.json();
      if (typeof data.flag_count === "number") updateFlagChip(data.flag_count);
      (data.logged_events || []).forEach(prependLog);
      if (data.terminated) handleTermination(data);
    } catch {
      monitorCaption.textContent = "Warning: could not reach server to log distraction event.";
    }
  }

  // Track tab switching and leaving the exam window (debounced so Alt+Tab logs once).
  let awayReported = false;
  document.addEventListener("visibilitychange", () => {
    if (submitted) return;
    if (document.hidden && !awayReported) {
      awayReported = true;
      reportDistraction("away", "Switched browser tab or minimized exam window");
    } else if (!document.hidden && awayReported) {
      awayReported = false;
      reportDistraction("returned", "Returned to exam tab");
    }
  });
  window.addEventListener("blur", () => {
    if (submitted || awayReported) return;
    awayReported = true;
    reportDistraction("away", "Exam window lost focus (switched application)");
  });
  window.addEventListener("focus", () => {
    if (submitted || !awayReported) return;
    awayReported = false;
    reportDistraction("returned", "Returned to exam window");
  });

  async function startMonitoring() {
    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      monitorVideo.srcObject = stream;
      monitorBadge.textContent = "Monitoring Live";
      const track = stream.getVideoTracks()[0];
      if (track) {
        track.addEventListener("ended", () => reportCameraOff("Webcam stream stopped"));
      }
    } catch {
      reportCameraOff("Webcam permission revoked or unavailable");
      return;
    }

    let inFlight = false;
    setInterval(async () => {
      if (submitted || inFlight || !monitorVideo.videoWidth) return;
      inFlight = true;
      const vw = monitorVideo.videoWidth;
      const vh = monitorVideo.videoHeight;
      const scale = Math.min(1, 640 / vw);
      monitorCanvas.width = Math.round(vw * scale);
      monitorCanvas.height = Math.round(vh * scale);
      monitorCanvas.getContext("2d").drawImage(monitorVideo, 0, 0, monitorCanvas.width, monitorCanvas.height);
      const frame = monitorCanvas.toDataURL("image/jpeg", 0.85);

      try {
        const resp = await fetch(cfg.urls.monitorFrame, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({ frame }),
        });
        const data = await resp.json();
        if (data.terminated) {
          (data.logged_events || []).forEach(prependLog);
          handleTermination(data);
          return;
        }
        if (data.expired && data.redirect) {
          submitted = true;
          window.location.href = data.redirect;
          return;
        }
        if (!resp.ok || !data.ok) {
          monitorCaption.textContent = `Monitoring error: ${data.error || "Server rejected frame"}`;
          return;
        }

        if (typeof data.remaining_seconds === "number") remaining = data.remaining_seconds;
        if (typeof data.flag_count === "number") updateFlagChip(data.flag_count);
        (data.logged_events || []).forEach(prependLog);

        if (data.warning) {
          warningEl.hidden = false;
          warningEl.textContent = data.warning;
          if (data.phone_detected) {
            monitorBadge.textContent = `Phone (${Math.round((data.phone_conf || 0) * 100)}%)`;
          } else if (data.face_count === 0) {
            monitorBadge.textContent = "No Face";
          } else if (data.face_count > 1) {
            monitorBadge.textContent = `${data.face_count} Faces`;
          } else if (data.yaw_direction && data.yaw_direction !== "center") {
            monitorBadge.textContent = `Looking ${data.yaw_direction}`;
          } else {
            monitorBadge.textContent = "Mismatch";
          }
          monitorBadge.className = "mini-status-pill is-warn";
          monitorCaption.textContent = data.warning;
        } else {
          warningEl.hidden = true;
          if (typeof data.similarity === "number") {
            const pct = Math.max(0, Math.min(100, Math.round(data.similarity * 100)));
            monitorBadge.textContent = `Face Verified (${pct}%)`;
            monitorCaption.textContent = `Face verified (similarity ${data.similarity.toFixed(2)}) · Faces: ${data.face_count}`;
          } else {
            monitorBadge.textContent = "Face Present";
            monitorCaption.textContent = `Faces: ${data.face_count} · Gaze: center · No phone`;
          }
          monitorBadge.className = "mini-status-pill";
        }
      } catch (err) {
        monitorCaption.textContent = "Monitoring paused: cannot reach Flask server.";
      } finally {
        inFlight = false;
      }
    }, cfg.frameIntervalMs || 2000);
  }

  renderQuestion();
  startMonitoring();
})();
