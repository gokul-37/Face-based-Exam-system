/* =========================================================
   ProctorGuard Spatial Glass — Interactive 3D Proctoring App
   ========================================================= */

const QUESTIONS = [
  {
    prompt: "In Raft consensus, what prevents a candidate with a stale log from winning a leader election?",
    options: [
      "The election timeout is strictly lower for nodes with longer logs.",
      "Voters deny RequestVote RPCs if the candidate's last log entry is less up-to-date than their own.",
      "Followers automatically append missing entries from the current leader before voting.",
      "Candidates must present a quorum-signed Raft certificate prior to campaigning."
    ],
    answer: 1
  },
  {
    prompt: "Which property differentiates Ed25519 signatures from standard randomized ECDSA?",
    options: [
      "Ed25519 derives its signing nonce deterministically from the private key and message.",
      "Ed25519 requires a trusted third-party key escrow server for verification.",
      "Ed25519 produces signatures larger than 4096 bits for quantum resistance.",
      "Ed25519 only supports symmetric message authentication codes."
    ],
    answer: 0
  },
  {
    prompt: "Under the CAP theorem, when a network partition occurs in a CP system, what happens to minority-side writes?",
    options: [
      "They are accepted locally and merged later using last-write-wins.",
      "They are broadcast via gossip and committed optimistically.",
      "They are rejected or blocked until quorum consistency can be guaranteed.",
      "They automatically replicate to an unpartitioned read replica."
    ],
    answer: 2
  },
  {
    prompt: "Why does TLS 1.3 enforce ephemeral Diffie-Hellman (ECDHE) key exchange rather than static RSA key transport?",
    options: [
      "To reduce the total number of cipher suites supported by HTTP/1.1.",
      "To guarantee Perfect Forward Secrecy if the server's long-term private key is later compromised.",
      "To eliminate the need for X.509 server certificates during the handshake.",
      "To allow middleboxes to passively decrypt archived session traffic."
    ],
    answer: 1
  },
  {
    prompt: "In a distributed tracing pipeline, which value uniquely correlates every span belonging to the same user request?",
    options: [
      "Host PID",
      "TLS Session Ticket",
      "Trace ID",
      "Bloom Filter Hash"
    ],
    answer: 2
  }
];

const state = {
  view: "checkin",
  theme: "light",
  verified: false,
  scanning: false,
  webcamActive: false,
  stream: null,
  matchScore: 98.4,
  examStarted: false,
  examSubmitted: false,
  currentQuestion: 0,
  answers: new Array(QUESTIONS.length).fill(null),
  markedReview: new Set(),
  secondsRemaining: 45 * 60,
  elapsedSeconds: 0,
  timerId: null,
  flags: 0,
  maxFlags: 4,
  locked: false,
  lockEverTriggered: false,
  decision: "pending",
  events: [],
  confidenceHistory: [97.8, 98.1, 98.4, 98.2, 98.6, 98.4, 98.0, 98.5],
  pointer: { x: 0, y: 0, targetX: 0, targetY: 0 },
  headTurnBoost: 0
};

/* ---------- Utility ---------- */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function formatHMS(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds));
  const hh = String(Math.floor(s / 3600)).padStart(2, "0");
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

function nowTime() {
  const d = new Date();
  return [d.getHours(), d.getMinutes(), d.getSeconds()]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}

function getThemeColors() {
  const styles = getComputedStyle(document.documentElement);
  return {
    accent: styles.getPropertyValue("--mesh-accent").trim() || "#174D38",
    primary: styles.getPropertyValue("--primary").trim() || "#174D38",
    error: styles.getPropertyValue("--error").trim() || "#4D1717",
    warning: styles.getPropertyValue("--warning").trim() || "#9A5B00",
    onSurface: styles.getPropertyValue("--on-surface").trim() || "#1A1C1C",
    muted: styles.getPropertyValue("--on-surface-variant").trim() || "#454747",
    border: styles.getPropertyValue("--outline-variant").trim() || "#CBCBCB"
  };
}

function showToast(message, severity = "ok") {
  const region = $("#toast-region");
  const el = document.createElement("div");
  el.className = `toast sev-${severity}`;
  el.textContent = message;
  region.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

function logEvent(message, severity = "ok") {
  state.events.unshift({
    time: nowTime(),
    message,
    severity
  });
  if (state.events.length > 40) state.events.pop();
  renderLogs();
}

function renderLogs() {
  const html = state.events
    .map(
      (ev) => `
      <li class="log-item sev-${ev.severity}">
        <span class="log-time">${ev.time}</span>
        <span class="log-msg">${ev.message}</span>
      </li>`
    )
    .join("");
  $("#event-log").innerHTML = html;
  $("#review-event-log").innerHTML = html || `<li class="log-item sev-ok"><span class="log-time">--:--:--</span><span class="log-msg">No events recorded yet.</span></li>`;
  $("#log-count").textContent = `${state.events.length} EVENT${state.events.length === 1 ? "" : "S"}`;
}

/* ---------- Navigation & Theme ---------- */
function setView(target) {
  state.view = target;
  $$(".view").forEach((v) => v.classList.remove("is-active"));
  $(`#view-${target}`).classList.add("is-active");
  $$(".step-pill").forEach((p) =>
    p.classList.toggle("is-active", p.dataset.viewTarget === target)
  );

  if (target === "exam") {
    ensureTimerRunning();
    const name = $("#input-name").value.trim() || "Candidate";
    const id = $("#input-id").value.trim() || "PG-0000";
    $("#exam-candidate-line").textContent = `Candidate: ${name} · ID ${id}`;
  }
  if (target === "review") {
    renderReview();
  }
}

function toggleTheme() {
  state.theme = state.theme === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  $("#theme-icon-sun").style.display = state.theme === "light" ? "block" : "none";
  $("#theme-icon-moon").style.display = state.theme === "dark" ? "block" : "none";
  if (state.view === "review") drawConfidenceChart();
}

function updateGlobalStatus(text, tone = "success") {
  const badge = $("#global-status-badge");
  badge.className = `status-badge badge-${tone}`;
  $("#global-status-text").textContent = text;
}

/* ---------- 3D Parametric Biometric Face Mesh ---------- */
function buildFaceMesh() {
  const rows = 15;
  const cols = 13;
  const points = [];
  const edges = [];

  for (let r = 0; r < rows; r++) {
    const v = (r / (rows - 1)) * 2 - 1; // -1 (forehead) to +1 (chin)
    for (let c = 0; c < cols; c++) {
      const u = (c / (cols - 1)) * 2 - 1; // -1 (left) to +1 (right)

      // Sculpt an organic human head silhouette
      const jawTaper = v > 0 ? 1 - 0.36 * Math.pow(v, 1.55) : 1 - 0.1 * Math.pow(-v, 2);
      const x = u * 0.72 * jawTaper;
      const y = v * 0.96;

      // Ellipsoid base curvature + facial landmarks (nose bridge, brow, eye sockets, lips)
      const r2 = Math.min(1, x * x * 1.45 + y * y * 0.9);
      let z = Math.sqrt(Math.max(0.02, 1 - r2)) * 0.62;

      // Brow ridge
      z += 0.08 * Math.exp(-Math.pow((v + 0.28) / 0.14, 2)) * Math.exp(-Math.pow(u / 0.85, 2));
      // Eye sockets indentation
      const eyeL = Math.exp(-Math.pow((u + 0.34) / 0.18, 2) - Math.pow((v + 0.14) / 0.12, 2));
      const eyeR = Math.exp(-Math.pow((u - 0.34) / 0.18, 2) - Math.pow((v + 0.14) / 0.12, 2));
      z -= 0.13 * (eyeL + eyeR);
      // Cheekbones
      const cheekL = Math.exp(-Math.pow((u + 0.44) / 0.22, 2) - Math.pow((v - 0.12) / 0.22, 2));
      const cheekR = Math.exp(-Math.pow((u - 0.44) / 0.22, 2) - Math.pow((v - 0.12) / 0.22, 2));
      z += 0.07 * (cheekL + cheekR);
      // Nose bridge & tip
      const nose = Math.exp(-Math.pow(u / 0.13, 2)) * Math.exp(-Math.pow((v - 0.08) / 0.24, 2));
      const noseTip = Math.exp(-Math.pow(u / 0.11, 2) - Math.pow((v - 0.2) / 0.1, 2));
      z += 0.18 * nose + 0.12 * noseTip;
      // Lips contour
      const lips = Math.exp(-Math.pow(u / 0.28, 2) - Math.pow((v - 0.47) / 0.08, 2));
      z += 0.08 * lips;

      const isLandmark =
        Math.abs(u) < 0.02 ||
        (Math.abs(v + 0.14) < 0.08 && Math.abs(Math.abs(u) - 0.34) < 0.12) ||
        (Math.abs(v - 0.47) < 0.07 && Math.abs(u) < 0.26) ||
        (Math.abs(v - 0.2) < 0.08 && Math.abs(u) < 0.1);

      points.push({ x, y, z, isLandmark });
    }
  }

  // Grid + diagonal triangulation edges
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i = r * cols + c;
      if (c + 1 < cols) edges.push([i, i + 1]);
      if (r + 1 < rows) edges.push([i, i + cols]);
      if (r + 1 < rows && c + 1 < cols && (r + c) % 2 === 0) {
        edges.push([i, i + cols + 1]);
      }
    }
  }
  return { points, edges };
}

const FACE_MESH = buildFaceMesh();

function renderMeshOnCanvas(canvas, t, compact = false) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const colors = getThemeColors();
  const accent = state.locked ? colors.error : state.flags >= 3 ? colors.warning : colors.accent;

  // Smooth cursor-following yaw/pitch plus subtle breathing idle motion
  const yaw = state.pointer.x * 0.42 + state.headTurnBoost + Math.sin(t * 0.0009) * 0.08;
  const pitch = state.pointer.y * 0.24 + Math.cos(t * 0.0007) * 0.05;
  const roll = Math.sin(t * 0.0005) * 0.02;

  const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
  const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
  const cosR = Math.cos(roll), sinR = Math.sin(roll);

  const scale = compact ? Math.min(w, h) * 0.38 : Math.min(w, h) * 0.34;
  const cx = w / 2;
  const cy = compact ? h * 0.46 : h * 0.47;

  const projected = FACE_MESH.points.map((p) => {
    // Rotate Y
    const x1 = p.x * cosY + p.z * sinY;
    const z1 = -p.x * sinY + p.z * cosY;
    // Rotate X
    const y2 = p.y * cosP - z1 * sinP;
    const z2 = p.y * sinP + z1 * cosP;
    // Rotate Z
    const x3 = x1 * cosR - y2 * sinR;
    const y3 = x1 * sinR + y2 * cosR;

    const persp = 2.8 / (2.8 - z2 * 0.85);
    return {
      sx: cx + x3 * scale * persp,
      sy: cy + y3 * scale * persp,
      z: z2,
      isLandmark: p.isLandmark
    };
  });

  // Draw wireframe edges with depth-weighted opacity
  ctx.lineWidth = compact ? 0.85 : 1.0;
  for (const [a, b] of FACE_MESH.edges) {
    const pa = projected[a];
    const pb = projected[b];
    const depthAlpha = Math.max(0.06, Math.min(0.62, ((pa.z + pb.z) * 0.5 + 0.55) * 0.45));
    ctx.strokeStyle = accent;
    ctx.globalAlpha = state.webcamActive ? depthAlpha * 0.55 : depthAlpha;
    ctx.beginPath();
    ctx.moveTo(pa.sx, pa.sy);
    ctx.lineTo(pb.sx, pb.sy);
    ctx.stroke();
  }

  // Draw landmark nodes
  for (const p of projected) {
    const alpha = Math.max(0.15, Math.min(0.95, (p.z + 0.45) * 0.85));
    ctx.fillStyle = accent;
    ctx.globalAlpha = p.isLandmark ? alpha : alpha * 0.42;
    ctx.beginPath();
    ctx.arc(p.sx, p.sy, p.isLandmark ? (compact ? 1.8 : 2.5) : 1.15, 0, Math.PI * 2);
    ctx.fill();
  }

  // Subtle iris tracking reticles during verified or scanning states
  if (!compact && (state.verified || state.scanning)) {
    const pulseR = 10 + Math.sin(t * 0.006) * 2.5;
    ctx.globalAlpha = 0.72;
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.4;
    for (const idx of [49, 55]) {
      const eye = projected[idx];
      if (!eye) continue;
      ctx.beginPath();
      ctx.arc(eye.sx, eye.sy, pulseR, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;

  // Update Hero pose telemetry readout
  if (!compact) {
    const yDeg = (yaw * 57.3).toFixed(1);
    const pDeg = (pitch * 57.3).toFixed(1);
    const rDeg = (roll * 57.3).toFixed(1);
    const fmt = (v) => (parseFloat(v) >= 0 ? `+${v}` : v);
    $("#hero-pose-vector").textContent = `Y:${fmt(yDeg)}° P:${fmt(pDeg)}° R:${fmt(rDeg)}°`;
  }
}

function animate(t) {
  state.pointer.x += (state.pointer.targetX - state.pointer.x) * 0.08;
  state.pointer.y += (state.pointer.targetY - state.pointer.y) * 0.08;
  state.headTurnBoost *= 0.96;

  if (state.view === "checkin") {
    renderMeshOnCanvas($("#mesh-canvas-hero"), t, false);
  } else if (state.view === "exam") {
    renderMeshOnCanvas($("#mesh-canvas-mini"), t, true);
  }
  requestAnimationFrame(animate);
}

/* ---------- Live Webcam Mode ---------- */
async function enableWebcam() {
  if (state.webcamActive) return;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
    state.stream = stream;
    state.webcamActive = true;
    const vHero = $("#webcam-video");
    const vMini = $("#webcam-video-mini");
    vHero.srcObject = stream;
    vMini.srcObject = stream;
    vHero.hidden = false;
    vMini.hidden = false;
    $("#btn-mode-cam").classList.add("is-active");
    $("#btn-mode-sim").classList.remove("is-active");
    $("#cam-note").innerHTML = "Live webcam active with 3D spatial mesh overlay. Camera feed remains local to your browser.";
    showToast("Live webcam feed connected", "ok");
    logEvent("Live webcam source connected locally", "ok");
  } catch {
    showToast("Webcam unavailable — staying on 3D Mesh Simulation", "warning");
    $("#cam-note").innerHTML = "Camera access unavailable or denied. Using interactive <strong>3D Mesh Simulation</strong>.";
    $("#btn-mode-sim").classList.add("is-active");
    $("#btn-mode-cam").classList.remove("is-active");
  }
}

function disableWebcam() {
  if (state.stream) {
    state.stream.getTracks().forEach((tr) => tr.stop());
    state.stream = null;
  }
  state.webcamActive = false;
  $("#webcam-video").hidden = true;
  $("#webcam-video-mini").hidden = true;
  $("#btn-mode-sim").classList.add("is-active");
  $("#btn-mode-cam").classList.remove("is-active");
  $("#cam-note").innerHTML = "Move your cursor across the reticle to tilt the 3D spatial mesh, or switch to <strong>Live Webcam</strong> for camera preview.";
}

/* ---------- Face Verification Flow ---------- */
function runFaceVerification() {
  if (state.scanning) return;
  state.scanning = true;
  $("#btn-verify").disabled = true;
  $("#verify-progress-wrap").hidden = false;
  const sweep = $("#hero-scan-sweep");
  sweep.classList.remove("is-scanning");
  void sweep.offsetWidth;
  sweep.classList.add("is-scanning");

  const start = performance.now();
  const duration = 2400;
  const steps = [
    { at: 0, label: "Mapping 3D facial geometry..." },
    { at: 35, label: "Validating gaze & liveness vector..." },
    { at: 70, label: "Matching biometric signature..." },
    { at: 95, label: "Finalizing identity attestation..." }
  ];

  function tick(now) {
    const pct = Math.min(100, ((now - start) / duration) * 100);
    $("#verify-progress-fill").style.width = `${pct.toFixed(0)}%`;
    $("#verify-progress-pct").textContent = `${pct.toFixed(0)}%`;
    const activeStep = [...steps].reverse().find((s) => pct >= s.at);
    if (activeStep) $("#verify-progress-label").textContent = activeStep.label;
    $("#hero-match-value").textContent = `${(72 + pct * 0.264).toFixed(1)}%`;

    if (pct < 100) {
      requestAnimationFrame(tick);
    } else {
      state.scanning = false;
      state.verified = true;
      state.matchScore = 98.4;
      $("#hero-match-value").textContent = "98.4%";
      $("#btn-verify").disabled = false;
      $("#btn-verify").querySelector("span").textContent = "Re-Run Face Verification";
      $("#btn-begin-exam").disabled = false;
      $("#checkin-alert").classList.add("is-verified");
      $("#checkin-alert-title").textContent = "Identity Verified — 98.4% Match";
      $("#checkin-alert-desc").textContent = "Biometric liveness passed. You may now begin your proctored assessment.";
      updateGlobalStatus("Identity Verified", "success");
      logEvent("Identity Verified — 98.4% biometric match", "ok");
      showToast("Identity Verified — 98.4% Match", "ok");
    }
  }
  requestAnimationFrame(tick);
}

/* ---------- Exam Logic ---------- */
function ensureTimerRunning() {
  if (state.timerId || state.examSubmitted) return;
  state.examStarted = true;
  renderQuestion();
  if (!state.events.length) {
    logEvent("Proctored exam session initialized", "ok");
  }
  updateGlobalStatus("Monitoring Active", "success");
  state.timerId = setInterval(() => {
    if (state.locked || state.examSubmitted) return;
    state.secondsRemaining = Math.max(0, state.secondsRemaining - 1);
    state.elapsedSeconds += 1;
    $("#exam-timer").textContent = formatHMS(state.secondsRemaining);

    // Subtle live match jitter
    if (state.elapsedSeconds % 4 === 0) {
      const jitter = (Math.random() - 0.45) * 0.7;
      state.matchScore = Math.max(91.2, Math.min(99.4, +(state.matchScore + jitter).toFixed(1)));
      $("#exam-match").textContent = `${state.matchScore.toFixed(1)}%`;
      $("#mini-confidence").textContent = `CONF ${state.matchScore.toFixed(1)}%`;
      state.confidenceHistory.push(state.matchScore);
      if (state.confidenceHistory.length > 24) state.confidenceHistory.shift();
    }

    if (state.secondsRemaining === 0) {
      submitExam();
    }
  }, 1000);
}

function renderQuestion() {
  const q = QUESTIONS[state.currentQuestion];
  $("#question-index").textContent = `QUESTION 0${state.currentQuestion + 1} OF 0${QUESTIONS.length} · 20 POINTS`;
  $("#question-prompt").textContent = q.prompt;

  // Pills
  $("#question-pills").innerHTML = QUESTIONS.map((_, idx) => {
    const classes = ["q-pill"];
    if (idx === state.currentQuestion) classes.push("is-current");
    else if (state.answers[idx] !== null) classes.push("is-answered");
    if (state.markedReview.has(idx)) classes.push("is-review");
    return `<button type="button" class="${classes.join(" ")}" data-q-idx="${idx}">${idx + 1}</button>`;
  }).join("");

  $$("[data-q-idx]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.currentQuestion = Number(btn.dataset.qIdx);
      renderQuestion();
    })
  );

  // Mark for review toggle
  const reviewBtn = $("#btn-mark-review");
  const isMarked = state.markedReview.has(state.currentQuestion);
  reviewBtn.classList.toggle("is-flagged", isMarked);
  reviewBtn.querySelector("span").textContent = isMarked ? "Marked for Review" : "Mark for Review";

  // Options
  const keys = ["A", "B", "C", "D"];
  $("#options-list").innerHTML = q.options
    .map((opt, idx) => {
      const selected = state.answers[state.currentQuestion] === idx;
      return `
        <button type="button" class="option-card ${selected ? "is-selected" : ""}" role="radio" aria-checked="${selected}" data-opt-idx="${idx}">
          <span class="opt-key">${keys[idx]}</span>
          <span>${opt}</span>
        </button>`;
    })
    .join("");

  $$("[data-opt-idx]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.answers[state.currentQuestion] = Number(btn.dataset.optIdx);
      renderQuestion();
    })
  );

  $("#btn-prev-q").disabled = state.currentQuestion === 0;
  $("#btn-next-q").style.display = state.currentQuestion === QUESTIONS.length - 1 ? "none" : "inline-flex";
}

function triggerFlag(kind) {
  if (state.locked) return;
  const meta = {
    gaze: { label: "Head turned away from screen (> 3.0s)", pill: "HEAD TURNED", dip: -4.2 },
    tab: { label: "Browser window focus lost / tab switch", pill: "WINDOW BLUR", dip: -2.8 },
    multi: { label: "Secondary face detected in frame", pill: "MULTI-FACE ALERT", dip: -6.5 }
  }[kind];

  if (!meta) return;
  state.flags = Math.min(state.maxFlags, state.flags + 1);
  if (kind === "gaze") state.headTurnBoost = 0.65;
  state.matchScore = Math.max(82.4, +(state.matchScore + meta.dip).toFixed(1));
  state.confidenceHistory.push(state.matchScore);
  if (state.confidenceHistory.length > 24) state.confidenceHistory.shift();

  $("#exam-match").textContent = `${state.matchScore.toFixed(1)}%`;
  $("#mini-confidence").textContent = `CONF ${state.matchScore.toFixed(1)}%`;
  $("#mini-pose-pill").textContent = meta.pill;
  setTimeout(() => {
    if (!state.locked) $("#mini-pose-pill").textContent = "LOOKING CENTER";
  }, 2400);

  syncFlagUI();
  logEvent(`${meta.label} (Flag ${state.flags} / ${state.maxFlags})`, state.flags >= state.maxFlags ? "error" : "warning");
  showToast(`Flag ${state.flags} / ${state.maxFlags}: ${meta.pill}`, state.flags >= state.maxFlags ? "error" : "warning");

  if (state.flags >= state.maxFlags) {
    state.locked = true;
    state.lockEverTriggered = true;
    $("#lock-overlay").hidden = false;
    updateGlobalStatus("Proctoring Lock Active", "error");
    logEvent("Proctoring Lock Active — awaiting proctor clearance", "error");
  }
}

function syncFlagUI() {
  $("#exam-flags").textContent = `${state.flags} / ${state.maxFlags}`;
  const badge = $("#exam-status-badge");
  const text = $("#exam-status-text");
  if (state.flags >= state.maxFlags) {
    badge.className = "status-badge badge-error";
    text.textContent = "Proctoring Lock Active";
    $("#exam-flags").className = "metric-value mono text-error";
  } else if (state.flags >= 2) {
    badge.className = "status-badge badge-warning";
    text.textContent = "Elevated Monitoring";
    $("#exam-flags").className = "metric-value mono text-warning";
    updateGlobalStatus("Elevated Monitoring", "warning");
  } else {
    badge.className = "status-badge badge-success";
    text.textContent = "Monitoring Active";
    $("#exam-flags").className = "metric-value mono";
    updateGlobalStatus("Monitoring Active", "success");
  }
}

function clearLockAndFlags(message = "Proctor cleared session lock — monitoring resumed") {
  state.locked = false;
  state.flags = 0;
  state.matchScore = 98.4;
  $("#lock-overlay").hidden = true;
  $("#exam-match").textContent = "98.4%";
  $("#mini-confidence").textContent = "CONF 98.4%";
  syncFlagUI();
  logEvent(message, "ok");
  showToast("Session lock cleared", "ok");
}

function submitExam() {
  state.examSubmitted = true;
  state.locked = false;
  $("#lock-overlay").hidden = true;
  logEvent("Assessment submitted for proctor audit", "ok");
  setView("review");
}

/* ---------- Review & Confidence Sparkline ---------- */
function renderReview() {
  let correct = 0;
  let answered = 0;
  QUESTIONS.forEach((q, idx) => {
    if (state.answers[idx] !== null) {
      answered++;
      if (state.answers[idx] === q.answer) correct++;
    }
  });
  const avg = state.confidenceHistory.reduce((a, b) => a + b, 0) / state.confidenceHistory.length;

  $("#kpi-score").textContent = `${correct * 20} / 100`;
  $("#kpi-answered").textContent = `${answered} of ${QUESTIONS.length} questions answered`;
  $("#kpi-match").textContent = `${avg.toFixed(1)}%`;
  $("#kpi-flags").textContent = `${state.flags} / ${state.maxFlags}`;
  $("#kpi-lock-note").textContent = state.lockEverTriggered
    ? "Security lock was triggered during session"
    : "No security lock triggered";
  $("#kpi-duration").textContent = formatHMS(state.elapsedSeconds);
  renderLogs();
  drawConfidenceChart();
}

function drawConfidenceChart() {
  const canvas = $("#confidence-chart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const colors = getThemeColors();
  const pad = { top: 24, right: 24, bottom: 30, left: 46 };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;
  const minV = 80;
  const maxV = 100;
  const toY = (v) => pad.top + ((maxV - v) / (maxV - minV)) * plotH;

  // Grid lines
  ctx.font = "500 11px 'Fira Code', monospace";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (const val of [80, 85, 90, 95, 100]) {
    const y = toY(val);
    ctx.strokeStyle = val === 85 ? colors.error : colors.border;
    ctx.globalAlpha = val === 85 ? 0.55 : 0.45;
    ctx.setLineDash(val === 85 ? [5, 5] : []);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(w - pad.right, y);
    ctx.stroke();

    ctx.globalAlpha = 0.85;
    ctx.fillStyle = val === 85 ? colors.error : colors.muted;
    ctx.fillText(`${val}%`, pad.left - 8, y);
  }
  ctx.setLineDash([]);
  ctx.globalAlpha = 1;

  const data = state.confidenceHistory;
  const stepX = data.length > 1 ? plotW / (data.length - 1) : plotW;

  // Gradient area
  const grad = ctx.createLinearGradient(0, pad.top, 0, h - pad.bottom);
  grad.addColorStop(0, state.theme === "dark" ? "rgba(34,211,238,0.28)" : "rgba(23,77,56,0.22)");
  grad.addColorStop(1, "rgba(23,77,56,0.01)");
  ctx.fillStyle = grad;
  ctx.beginPath();
  data.forEach((v, i) => {
    const x = pad.left + i * stepX;
    const y = toY(v);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.lineTo(pad.left + (data.length - 1) * stepX, h - pad.bottom);
  ctx.lineTo(pad.left, h - pad.bottom);
  ctx.closePath();
  ctx.fill();

  // Line
  ctx.strokeStyle = colors.primary;
  ctx.lineWidth = 2.5;
  ctx.lineJoin = "round";
  ctx.beginPath();
  data.forEach((v, i) => {
    const x = pad.left + i * stepX;
    const y = toY(v);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Data nodes
  data.forEach((v, i) => {
    const x = pad.left + i * stepX;
    const y = toY(v);
    ctx.fillStyle = v < 90 ? colors.warning : colors.primary;
    ctx.beginPath();
    ctx.arc(x, y, 3.6, 0, Math.PI * 2);
    ctx.fill();
  });
}

function resetAll() {
  clearInterval(state.timerId);
  state.timerId = null;
  state.verified = false;
  state.examStarted = false;
  state.examSubmitted = false;
  state.currentQuestion = 0;
  state.answers = new Array(QUESTIONS.length).fill(null);
  state.markedReview.clear();
  state.secondsRemaining = 45 * 60;
  state.elapsedSeconds = 0;
  state.flags = 0;
  state.locked = false;
  state.lockEverTriggered = false;
  state.matchScore = 98.4;
  state.events = [];
  state.confidenceHistory = [97.8, 98.1, 98.4, 98.2, 98.6, 98.4, 98.0, 98.5];

  $("#hero-match-value").textContent = "--.-%";
  $("#verify-progress-wrap").hidden = true;
  $("#verify-progress-fill").style.width = "0%";
  $("#btn-begin-exam").disabled = true;
  $("#btn-verify").querySelector("span").textContent = "Launch Face Verification";
  $("#checkin-alert").classList.remove("is-verified");
  $("#checkin-alert-title").textContent = "Verification Required";
  $("#checkin-alert-desc").textContent = "Run face verification to unlock your proctored exam session.";
  $("#exam-timer").textContent = "00:45:00";
  syncFlagUI();
  updateGlobalStatus("System Ready", "success");
  setView("checkin");
}

/* ---------- Wire Events ---------- */
function init() {
  $$(".step-pill").forEach((pill) =>
    pill.addEventListener("click", () => setView(pill.dataset.viewTarget))
  );

  $("#theme-toggle").addEventListener("click", toggleTheme);
  $("#btn-mode-sim").addEventListener("click", disableWebcam);
  $("#btn-mode-cam").addEventListener("click", enableWebcam);
  $("#btn-verify").addEventListener("click", runFaceVerification);
  $("#btn-begin-exam").addEventListener("click", () => setView("exam"));

  // Subtle 3D tilt tracking on hero biometric stage
  const stage = $("#hero-viewport-stage");
  const tiltFrame = $("#hero-tilt-frame");
  stage.addEventListener("pointermove", (e) => {
    const r = stage.getBoundingClientRect();
    const nx = ((e.clientX - r.left) / r.width) * 2 - 1;
    const ny = ((e.clientY - r.top) / r.height) * 2 - 1;
    state.pointer.targetX = Math.max(-1, Math.min(1, nx));
    state.pointer.targetY = Math.max(-1, Math.min(1, ny));
    tiltFrame.style.transform = `rotateY(${nx * 4.5}deg) rotateX(${-ny * 3.5}deg)`;
  });
  stage.addEventListener("pointerleave", () => {
    state.pointer.targetX = 0;
    state.pointer.targetY = 0;
    tiltFrame.style.transform = "rotateY(0deg) rotateX(0deg)";
  });

  // Exam controls
  $("#btn-prev-q").addEventListener("click", () => {
    if (state.currentQuestion > 0) {
      state.currentQuestion--;
      renderQuestion();
    }
  });
  $("#btn-next-q").addEventListener("click", () => {
    if (state.currentQuestion < QUESTIONS.length - 1) {
      state.currentQuestion++;
      renderQuestion();
    }
  });
  $("#btn-mark-review").addEventListener("click", () => {
    if (state.markedReview.has(state.currentQuestion)) {
      state.markedReview.delete(state.currentQuestion);
    } else {
      state.markedReview.add(state.currentQuestion);
    }
    renderQuestion();
  });
  $("#btn-submit-exam").addEventListener("click", submitExam);

  // Proctoring triggers + real tab-switch detection
  $$("[data-trigger]").forEach((btn) =>
    btn.addEventListener("click", () => triggerFlag(btn.dataset.trigger))
  );
  $("#btn-reset-flags").addEventListener("click", () => clearLockAndFlags("Proctoring flags reset for testing"));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && state.view === "exam" && !state.examSubmitted && !state.locked) {
      triggerFlag("tab");
    }
  });

  // Lock overlay actions
  $("#btn-unlock-clear").addEventListener("click", () => clearLockAndFlags("Mark Session Cleared — proctor lock lifted"));
  $("#btn-lock-submit").addEventListener("click", submitExam);

  // Review actions
  $("#btn-clear-session").addEventListener("click", () => {
    state.decision = "cleared";
    $("#review-decision-badge").className = "status-badge badge-success";
    $("#review-decision-text").textContent = "Session Cleared";
    logEvent("Proctor marked session cleared", "ok");
    showToast("Session marked cleared", "ok");
  });
  $("#btn-flag-session").addEventListener("click", () => {
    state.decision = "flagged";
    $("#review-decision-badge").className = "status-badge badge-error";
    $("#review-decision-text").textContent = "Flagged for Review";
    logEvent("Session flagged for manual integrity review", "error");
    showToast("Flagged for manual review", "error");
  });
  $("#btn-restart-all").addEventListener("click", resetAll);

  renderQuestion();
  renderLogs();
  requestAnimationFrame(animate);
}

document.addEventListener("DOMContentLoaded", init);
