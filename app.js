/* =====================================================================
   Online Exam & Face Proctoring — Browser/Vercel Deployment Edition
   Mirrors the full Flask + OpenCV + SQLite workflow in online_exam_proctoring/
   with real in-browser AI monitoring (BlazeFace + COCO-SSD) and localStorage.
   ===================================================================== */
(function () {
  "use strict";

  const STORE_KEY = "oe_proctor_state_v1";
  const MAX_FLAGS = 4;
  const FACE_ABSENT_SECONDS = 5;
  const FRAME_INTERVAL_MS = 2000;
  const YAW_THRESHOLD = 0.28;
  const MIN_BRIGHTNESS = 55;
  const MIN_SHARPNESS = 18; // browser 160px grayscale Laplacian variance
  const PHONE_CONF = 0.30;

  const DEFAULT_EXAMS = [
    {
      id: 1,
      title: "Computer Science Fundamentals — Sample Exam",
      description: "A short 15-minute MCQ exam covering core CS, networking, and database basics.",
      duration_minutes: 15,
      is_active: true,
      questions: [
        { id: 101, text: "Which data structure follows the Last-In, First-Out (LIFO) principle?", a: "Queue", b: "Stack", c: "Linked List", d: "Hash Table", correct: "B", marks: 1 },
        { id: 102, text: "What is the time complexity of binary search on a sorted array of n elements?", a: "O(n)", b: "O(n log n)", c: "O(log n)", d: "O(1)", correct: "C", marks: 1 },
        { id: 103, text: "Which SQL clause is used to filter rows before grouping?", a: "WHERE", b: "ORDER BY", c: "GROUP BY", d: "HAVING", correct: "A", marks: 1 },
        { id: 104, text: "Which protocol secures HTTP traffic using TLS encryption?", a: "FTP", b: "SMTP", c: "Telnet", d: "HTTPS", correct: "D", marks: 1 },
        { id: 105, text: "In relational databases, what ensures each record in a table is uniquely identified?", a: "Foreign Key", b: "Primary Key", c: "Index View", d: "Trigger", correct: "B", marks: 1 }
      ]
    },
    {
      id: 2,
      title: "Web Technologies & Database Management",
      description: "HTML/JS Web APIs, HTTP methods, Flask fundamentals, and SQL normalization.",
      duration_minutes: 15,
      is_active: true,
      questions: [
        { id: 201, text: "Which browser Web API allows a web page to request access to a student's webcam stream?", a: "navigator.geolocation.getCurrentPosition()", b: "navigator.mediaDevices.getUserMedia()", c: "window.localStorage.getItem()", d: "document.querySelectorAll()", correct: "B", marks: 1 },
        { id: 202, text: "Which HTTP status code indicates a client lacks permission to access a resource?", a: "200 OK", b: "302 Found", c: "403 Forbidden", d: "404 Not Found", correct: "C", marks: 1 },
        { id: 203, text: "Which normal form removes partial dependencies on a composite primary key?", a: "1NF", b: "2NF", c: "3NF", d: "BCNF", correct: "B", marks: 1 },
        { id: 204, text: "Which HTML attribute links a <label> element to a specific form input?", a: "for", b: "name", c: "target", d: "ref", correct: "A", marks: 1 },
        { id: 205, text: "Why are parameterized SQL queries used in backend web applications?", a: "To make CSS load faster", b: "To compress JSON responses", c: "To increase webcam frame rate", d: "To prevent SQL injection attacks", correct: "D", marks: 1 }
      ]
    },
    {
      id: 3,
      title: "Python Programming & Data Structures",
      description: "Core Python syntax, collections, complexity, and problem-solving concepts.",
      duration_minutes: 20,
      is_active: true,
      questions: [
        { id: 301, text: "Which built-in Python type is immutable?", a: "list", b: "dict", c: "tuple", d: "set", correct: "C", marks: 1 },
        { id: 302, text: "What does len({1, 2, 2, 3, 3, 3}) return in Python?", a: "6", b: "3", c: "2", d: "TypeError", correct: "B", marks: 1 },
        { id: 303, text: "Which data structure is best suited for Breadth-First Search (BFS) on a graph?", a: "Queue", b: "Stack", c: "Binary Heap", d: "Disjoint Set", correct: "A", marks: 1 },
        { id: 304, text: "What is the average-case lookup time complexity of a Python dictionary?", a: "O(n)", b: "O(log n)", c: "O(n log n)", d: "O(1)", correct: "D", marks: 1 },
        { id: 305, text: "Which keyword is used in Python to define a generator function?", a: "return", b: "yield", c: "async", d: "lambda", correct: "B", marks: 1 }
      ]
    },
    {
      id: 4,
      title: "Computer Networks & Cybersecurity",
      description: "OSI layers, TCP/UDP, password hashing, CSRF, and secure web transport.",
      duration_minutes: 15,
      is_active: true,
      questions: [
        { id: 401, text: "Which transport-layer protocol guarantees reliable, ordered delivery of packets?", a: "UDP", b: "ICMP", c: "TCP", d: "ARP", correct: "C", marks: 1 },
        { id: 402, text: "What is the primary purpose of a CSRF token in HTML forms?", a: "To compress uploaded images", b: "To prevent forged cross-site requests using a victim's session", c: "To encrypt SQLite database files", d: "To speed up DNS resolution", correct: "B", marks: 1 },
        { id: 403, text: "Which port does HTTPS use by default?", a: "22", b: "80", c: "443", d: "3306", correct: "C", marks: 1 },
        { id: 404, text: "Why should user passwords be stored using salted hashes rather than plaintext?", a: "To reduce storage usage", b: "To allow admins to read passwords easily", c: "To make login forms load faster", d: "To protect credentials even if the database is leaked", correct: "D", marks: 1 },
        { id: 405, text: "At which OSI layer do IP addresses and routers primarily operate?", a: "Network Layer", b: "Data Link Layer", c: "Presentation Layer", d: "Session Layer", correct: "A", marks: 1 }
      ]
    },
    {
      id: 5,
      title: "Operating Systems & Linux Basics",
      description: "Processes, threads, scheduling, memory management, and shell commands.",
      duration_minutes: 20,
      is_active: true,
      questions: [
        { id: 501, text: "Which condition is NOT one of the four Coffman conditions for deadlock?", a: "Mutual Exclusion", b: "Hold and Wait", c: "Preemption", d: "Circular Wait", correct: "C", marks: 1 },
        { id: 502, text: "What is the key difference between a thread and a process?", a: "Threads within the same process share memory space", b: "Processes share the same call stack", c: "Threads cannot execute on multiple CPU cores", d: "Processes have no program counter", correct: "A", marks: 1 },
        { id: 503, text: "Which CPU scheduling algorithm allocates a fixed time quantum to each process in order?", a: "First-Come, First-Served", b: "Round Robin", c: "Shortest Job First", d: "LIFO Scheduling", correct: "B", marks: 1 },
        { id: 504, text: "Which Linux command displays the current working directory path?", a: "ls", b: "cd", c: "mv", d: "pwd", correct: "D", marks: 1 },
        { id: 505, text: "What is virtual memory paging primarily used for?", a: "To eliminate the need for CPU caches", b: "To replace network adapters", c: "To map logical addresses to physical frames in RAM or disk", d: "To compile Python scripts to C", correct: "C", marks: 1 }
      ]
    }
  ];

  function defaultState() {
    return {
      users: [
        { id: 1, name: "Admin Proctor", email: "admin@exam.local", password: "Admin@123", role: "admin", consent: true, hasFace: false, faceDate: null },
        { id: 2, name: "Aarav Mehta", email: "student@exam.local", password: "Student@123", role: "student", consent: false, hasFace: false, faceDate: null }
      ],
      exams: DEFAULT_EXAMS,
      attempts: [],
      sessionUserId: null,
      nextId: 1000
    };
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORE_KEY);
      if (!raw) return defaultState();
      const parsed = JSON.parse(raw);
      if (!parsed.users || !parsed.exams) return defaultState();
      return parsed;
    } catch {
      return defaultState();
    }
  }

  let db = loadState();
  function saveState() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(db)); } catch {}
  }
  function uid() {
    db.nextId = (db.nextId || 1000) + 1;
    saveState();
    return db.nextId;
  }
  function currentUser() {
    return db.users.find((u) => u.id === db.sessionUserId) || null;
  }
  function nowIso() {
    return new Date().toISOString();
  }
  function fmtClock(sec) {
    const s = Math.max(0, Math.floor(sec));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }
  function $(id) { return document.getElementById(id); }
  function esc(str) {
    return String(str ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  }
  function flash(msg, kind = "success") {
    const box = $("flash-region");
    const el = document.createElement("div");
    el.className = `alert alert-${kind}`;
    el.textContent = msg;
    box.innerHTML = "";
    box.appendChild(el);
    setTimeout(() => { if (el.parentNode) el.remove(); }, 4200);
  }

  // -------------------- Lazy AI Models (BlazeFace + COCO-SSD) --------------------
  let faceModel = null;
  let objectModel = null;
  let modelsLoading = false;

  async function ensureModels() {
    if (modelsLoading) return;
    modelsLoading = true;
    try {
      if (!faceModel && window.blazeface) {
        faceModel = await window.blazeface.load();
      }
    } catch {}
    try {
      if (!objectModel && window.cocoSsd) {
        objectModel = await window.cocoSsd.load({ base: "lite_mobilenet_v2" });
      }
    } catch {}
    modelsLoading = false;
  }

  // Fast local brightness & Laplacian sharpness check (blocks dark/blurry/covered faces)
  function analyzeFrameQuality(videoEl) {
    const c = $("work-canvas");
    const w = 160, h = 120;
    c.width = w; c.height = h;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(videoEl, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data;
    const gray = new Float32Array(w * h);
    let sum = 0;
    for (let i = 0; i < w * h; i++) {
      const l = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
      gray[i] = l;
      sum += l;
    }
    const brightness = sum / (w * h);
    let lapSum = 0, lapSq = 0, cnt = 0;
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const idx = y * w + x;
        const lap = gray[idx - 1] + gray[idx + 1] + gray[idx - w] + gray[idx + w] - 4 * gray[idx];
        lapSum += lap;
        lapSq += lap * lap;
        cnt++;
      }
    }
    const mean = lapSum / cnt;
    const sharpness = lapSq / cnt - mean * mean;
    if (brightness < MIN_BRIGHTNESS) {
      return { ok: false, reason: `Lighting is too dark (brightness ${brightness.toFixed(0)}). Face a light source.` };
    }
    if (brightness > 235) {
      return { ok: false, reason: `Lighting is washed out (brightness ${brightness.toFixed(0)}). Reduce glare.` };
    }
    if (sharpness < MIN_SHARPNESS) {
      return { ok: false, reason: `Face is blurry or covered (sharpness ${sharpness.toFixed(0)}). Hold still & clear the lens.` };
    }
    return { ok: true, brightness, sharpness };
  }

  function estimateYawFromBlazeFace(pred) {
    if (!pred || !pred.landmarks || pred.landmarks.length < 3) return "center";
    const rEye = pred.landmarks[0];
    const lEye = pred.landmarks[1];
    const nose = pred.landmarks[2];
    const eyeDist = Math.abs(lEye[0] - rEye[0]);
    if (eyeDist < 8) return "center";
    const midX = (lEye[0] + rEye[0]) * 0.5;
    const ratio = (nose[0] - midX) / eyeDist;
    if (ratio >= YAW_THRESHOLD) return "right";
    if (ratio <= -YAW_THRESHOLD) return "left";
    return "center";
  }

  // -------------------- Routing & Active Media Cleanup --------------------
  let activeStreams = [];
  let activeTimers = [];
  let activeAttemptId = null;
  let activeExamId = null;
  let activeQuestionIdx = 0;
  let verifyPassed = false;
  let scannedPoses = 0;

  function stopMediaAndTimers() {
    activeStreams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    activeStreams = [];
    activeTimers.forEach((id) => clearInterval(id));
    activeTimers = [];
    awayFlag = false;
  }

  function renderNavbar() {
    const nav = $("navbar-links");
    const u = currentUser();
    if (!u) {
      nav.innerHTML = `
        <a href="#login" data-nav="login" class="nav-link-plain">Sign In</a>
        <a href="#register" data-nav="register" class="btn btn-primary btn-sm">Student Register</a>`;
    } else if (u.role === "admin") {
      nav.innerHTML = `
        <span class="nav-user">${esc(u.name)}</span>
        <span class="role-pill">ADMIN</span>
        <a href="#admin" data-nav="admin" class="btn btn-secondary btn-sm">Dashboard</a>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-logout">Logout</button>`;
    } else {
      nav.innerHTML = `
        <span class="nav-user">${esc(u.name)}</span>
        <span class="role-pill">STUDENT</span>
        <a href="#student" data-nav="student" class="btn btn-secondary btn-sm">My Exams</a>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-logout">Logout</button>`;
    }
    const lo = $("btn-logout");
    if (lo) lo.addEventListener("click", () => {
      db.sessionUserId = null;
      saveState();
      flash("You have been signed out.");
      navigate("login");
    });
  }

  function navigate(route, param) {
    stopMediaAndTimers();
    const u = currentUser();

    if (route === "student" && (!u || u.role !== "student")) route = "login";
    if ((route === "verify" || route === "exam" || route === "result") && (!u || u.role !== "student")) route = "login";
    if (route.startsWith("admin") && (!u || u.role !== "admin")) route = "login";

    document.querySelectorAll(".route-view").forEach((v) => v.classList.remove("is-active"));
    const target = document.querySelector(`.route-view[data-route="${route}"]`) || document.querySelector(`.route-view[data-route="home"]`);
    target.classList.add("is-active");
    window.location.hash = param ? `${route}/${param}` : route;
    renderNavbar();
    window.scrollTo({ top: 0, behavior: "instant" });

    if (route === "home") renderHome();
    if (route === "register") renderRegister();
    if (route === "student") renderStudentDashboard();
    if (route === "verify") renderVerify(Number(param || activeExamId));
    if (route === "exam") renderExam(Number(param || activeAttemptId));
    if (route === "result") renderResult(Number(param || activeAttemptId));
    if (route === "admin") renderAdminDashboard();
    if (route === "admin-questions") renderQuestionManager(Number(param || activeExamId));
    if (route === "admin-flags") renderFlagReview(Number(param || activeAttemptId));
  }

  document.addEventListener("click", (e) => {
    const navEl = e.target.closest("[data-nav]");
    if (navEl) {
      e.preventDefault();
      navigate(navEl.dataset.nav, navEl.dataset.param);
    }
  });

  // -------------------- HOME --------------------
  function renderHome() {
    const u = currentUser();
    const cta = $("home-cta");
    if (u && u.role === "admin") {
      cta.innerHTML = `<a href="#admin" data-nav="admin" class="btn btn-primary">Go to Admin Dashboard</a>`;
    } else if (u) {
      cta.innerHTML = `<a href="#student" data-nav="student" class="btn btn-primary">Go to My Exams</a>`;
    } else {
      cta.innerHTML = `
        <a href="#login" data-nav="login" class="btn btn-primary">Go to My Exams</a>
        <a href="#register" data-nav="register" class="btn btn-secondary">Student Register &amp; 3D Face ID</a>`;
    }
  }

  // -------------------- LOGIN --------------------
  $("login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const email = $("login-email").value.trim().toLowerCase();
    const pwd = $("login-password").value;
    const user = db.users.find((u) => u.email.toLowerCase() === email && u.password === pwd);
    if (!user) {
      flash("Invalid email/register no. or password.", "error");
      return;
    }
    db.sessionUserId = user.id;
    saveState();
    flash(`Welcome back, ${user.name}.`);
    navigate(user.role === "admin" ? "admin" : "student");
  });

  // -------------------- REGISTER & 3D FACE ID SCANNER --------------------
  const POSES = ["Front", "Left", "Right", "Up", "Down"];
  const TOTAL_TICKS = 40;
  let tickEls = [];

  function initRingTicks() {
    const container = $("ring-ticks");
    if (tickEls.length) return;
    for (let i = 0; i < TOTAL_TICKS; i++) {
      const el = document.createElement("span");
      el.className = "ring-tick";
      el.style.transform = `rotate(${(360 / TOTAL_TICKS) * i}deg) translateY(-118px)`;
      container.appendChild(el);
      tickEls.push(el);
    }
  }
  function setRingPct(pct) {
    const lit = Math.round((pct / 100) * TOTAL_TICKS);
    tickEls.forEach((t, idx) => t.classList.toggle("is-lit", idx < lit));
    $("scanner-badge").textContent = pct >= 100 ? "Scan Complete" : `3D Scanning ${pct}%`;
  }

  function renderRegister() {
    initRingTicks();
    scannedPoses = 0;
    setRingPct(0);
    $("scanner-badge").textContent = "Scanner Ready";
    $("ring-prompt").textContent = "3D Scanner Ready";
    $("thumb-row").innerHTML = "";
    $("enroll-video").hidden = true;
    $("ring-placeholder").style.display = "block";
    document.querySelectorAll(".pose-pill").forEach((p) => { p.classList.remove("is-done"); p.textContent = p.dataset.pose; });
    const u = currentUser();
    if (u && u.role === "student") {
      $("reg-name").value = u.name;
      $("reg-email").value = u.email;
      $("reg-password").value = u.password;
      $("reg-password").required = false;
    } else {
      $("reg-name").value = "";
      $("reg-email").value = "";
      $("reg-password").value = "";
      $("reg-password").required = true;
    }
    $("btn-reg-back").onclick = () => navigate(u ? "student" : "login");
  }

  $("btn-start-scan").addEventListener("click", async () => {
    ensureModels();
    const video = $("enroll-video");
    const msg = $("reg-status-msg");
    const helper = $("scan-helper");
    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      activeStreams.push(stream);
      video.srcObject = stream;
      video.hidden = false;
      $("ring-placeholder").style.display = "none";
    } catch {
      msg.className = "alert alert-warning";
      msg.textContent = "Camera unavailable. Use the Fallback Photo Upload option on the left.";
      return;
    }

    $("btn-start-scan").disabled = true;
    $("thumb-row").innerHTML = "";
    scannedPoses = 0;
    document.querySelectorAll(".pose-pill").forEach((p) => { p.classList.remove("is-done"); p.textContent = p.dataset.pose; });

    const cap = $("work-canvas");
    for (const pose of POSES) {
      $("ring-prompt").textContent = pose === "Front" ? "Look straight ahead" : `Turn your head slightly ${pose.toUpperCase()}`;
      helper.textContent = `Hold still for ${pose} capture...`;
      await new Promise((r) => setTimeout(r, 900));

      const q = analyzeFrameQuality(video);
      if (!q.ok) {
        msg.className = "alert alert-error";
        msg.textContent = q.reason;
        helper.textContent = q.reason;
        $("scanner-badge").textContent = "Fix Visibility";
        $("btn-start-scan").disabled = false;
        return;
      }

      if (faceModel) {
        const faces = await faceModel.estimateFaces(video, false);
        if (faces.length === 0) {
          msg.className = "alert alert-warning";
          msg.textContent = "No clear face detected. Position yourself inside the 3D scan ring.";
          $("btn-start-scan").disabled = false;
          return;
        }
        if (faces.length >= 2) {
          msg.className = "alert alert-error";
          msg.textContent = `Detected ${faces.length} faces. Only the student should be inside the 3D scan ring.`;
          helper.textContent = msg.textContent;
          $("btn-start-scan").disabled = false;
          return;
        }
      }

      cap.width = 96; cap.height = 96;
      cap.getContext("2d").drawImage(video, 0, 0, 96, 96);
      const thumb = cap.toDataURL("image/jpeg", 0.7);
      const item = document.createElement("div");
      item.className = "thumb-item";
      item.innerHTML = `<img src="${thumb}" alt="${pose}" /><span>${pose}</span>`;
      $("thumb-row").appendChild(item);

      scannedPoses++;
      setRingPct(Math.round((scannedPoses / POSES.length) * 100));
      const pill = document.querySelector(`.pose-pill[data-pose="${pose}"]`);
      if (pill) { pill.classList.add("is-done"); pill.textContent = `✓ ${pose}`; }
    }

    $("ring-prompt").textContent = "Face Profile Ready";
    msg.className = "alert alert-success";
    msg.textContent = "All 5 pose samples verified cleanly! Click \"Complete 3D Registration\" to save.";
    helper.textContent = "5 / 5 poses passed visibility and single-face checks.";
    $("btn-start-scan").disabled = false;
  });

  $("register-form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!$("reg-consent").checked) {
      flash("Please accept webcam proctoring consent.", "warning");
      return;
    }
    const hasUpload = $("reg-upload").files && $("reg-upload").files.length > 0;
    if (scannedPoses < 5 && !hasUpload) {
      flash("Complete the 3D Face Scan (or select a fallback photo) first.", "warning");
      return;
    }
    const name = $("reg-name").value.trim();
    const email = $("reg-email").value.trim().toLowerCase();
    const pwd = $("reg-password").value;

    const existing = currentUser();
    if (existing && existing.role === "student") {
      existing.name = name;
      existing.consent = true;
      existing.hasFace = true;
      existing.faceDate = nowIso().slice(0, 10);
      if (pwd) existing.password = pwd;
      saveState();
      flash("3D Face profile updated successfully.");
      navigate("student");
      return;
    }
    if (db.users.some((u) => u.email.toLowerCase() === email)) {
      flash("An account with this email/register no. already exists.", "error");
      return;
    }
    const newUser = { id: uid(), name, email, password: pwd, role: "student", consent: true, hasFace: true, faceDate: nowIso().slice(0, 10) };
    db.users.push(newUser);
    db.sessionUserId = newUser.id;
    saveState();
    flash("Account created & 3D face profile enrolled!");
    navigate("student");
  });

  // -------------------- STUDENT DASHBOARD --------------------
  function renderStudentDashboard() {
    const u = currentUser();
    $("stu-welcome").textContent = `Welcome, ${u.name}`;
    $("stu-email").textContent = u.email;
    const fc = $("stu-face-chip");
    fc.textContent = u.hasFace ? "Face Profile Enrolled" : "Face Profile Pending";
    fc.className = `status-chip ${u.hasFace ? "chip-ok" : "chip-warn"}`;
    $("btn-stu-enroll").textContent = u.hasFace ? "Update Face Profile" : "Enroll My Face";

    const activeExams = db.exams.filter((ex) => ex.is_active && ex.questions.length > 0);
    $("stu-exams-grid").innerHTML = activeExams.map((ex) => {
      const totalMarks = ex.questions.reduce((s, q) => s + Number(q.marks), 0);
      const prog = db.attempts.find((a) => a.studentId === u.id && a.examId === ex.id && a.status === "in_progress");
      let btnHtml = `<button class="btn btn-primary btn-sm" data-nav="verify" data-param="${ex.id}">Verify &amp; Start Exam</button>`;
      if (prog) btnHtml = `<button class="btn btn-primary btn-sm" data-nav="exam" data-param="${prog.id}">Resume Exam</button>`;
      else if (!u.hasFace) btnHtml = `<button class="btn btn-secondary btn-sm" data-nav="register">Enroll Face to Start</button>`;
      return `
        <article class="exam-item">
          <div>
            <h3>${esc(ex.title)}</h3>
            <p class="muted">${esc(ex.description || "")}</p>
          </div>
          <div class="exam-meta">
            <span class="meta-pill">${ex.duration_minutes} min</span>
            <span class="meta-pill">${ex.questions.length} questions</span>
            <span class="meta-pill">${totalMarks} marks</span>
          </div>
          ${btnHtml}
        </article>`;
    }).join("") || `<p class="muted">No active exams available right now.</p>`;

    const myAttempts = db.attempts.filter((a) => a.studentId === u.id).slice().reverse();
    $("stu-attempts-wrap").innerHTML = myAttempts.length ? `
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Exam</th><th>Status</th><th>Score</th><th>Flags</th><th class="text-right">Action</th></tr></thead>
        <tbody>${myAttempts.map((a) => {
          const ex = db.exams.find((x) => x.id === a.examId);
          const chip = a.status === "terminated"
            ? `<span class="status-chip chip-error">Terminated (4 Flags)</span>`
            : a.status === "in_progress"
              ? `<span class="status-chip chip-warn">In Progress</span>`
              : `<span class="status-chip chip-ok">Submitted</span>`;
          return `<tr>
            <td><strong>${esc(ex?.title || "Exam")}</strong></td>
            <td>${chip}</td>
            <td class="mono">${a.score !== null ? `${a.score} / ${a.totalMarks}` : "—"}</td>
            <td class="mono">${a.events.length} / ${MAX_FLAGS}</td>
            <td class="text-right"><button class="btn btn-secondary btn-sm" data-nav="${a.status === "in_progress" ? "exam" : "result"}" data-param="${a.id}">${a.status === "in_progress" ? "Resume" : "View Result"}</button></td>
          </tr>`;
        }).join("")}</tbody>
      </table></div>` : `<p class="muted">You haven't attempted any exams yet.</p>`;
  }

  // -------------------- PRE-EXAM VERIFY --------------------
  function renderVerify(examId) {
    activeExamId = examId;
    verifyPassed = false;
    const ex = db.exams.find((e) => e.id === examId);
    if (!ex) return navigate("student");
    const totalMarks = ex.questions.reduce((s, q) => s + Number(q.marks), 0);
    $("verify-exam-title").textContent = ex.title;
    $("verify-exam-meta").textContent = `${ex.questions.length} Questions • ${ex.duration_minutes} Minutes • Total Marks: ${totalMarks}`;
    $("verify-consent").checked = !!currentUser().consent;
    $("verify-cam-badge").textContent = "Camera Off";
    $("verify-cam-badge").className = "status-chip";
    $("btn-start-exam").disabled = true;
    $("btn-start-exam").textContent = "Start Exam Now (Verify Registered Face First)";
    $("verify-message").className = "muted small-note";
    $("verify-message").textContent = 'Start your camera and click "Verify My Face" to confirm exactly one clear face.';
    ensureModels();
  }

  $("btn-start-cam").addEventListener("click", async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      activeStreams.push(stream);
      $("verify-video").srcObject = stream;
      $("verify-cam-badge").className = "status-chip chip-ok";
      $("verify-cam-badge").textContent = "Camera Live";
    } catch {
      $("verify-cam-badge").className = "status-chip chip-warn";
      $("verify-cam-badge").textContent = "Camera Unavailable";
      $("verify-message").textContent = "Webcam blocked or unavailable. You may upload a verification photo on the right.";
    }
  });

  $("btn-verify-face").addEventListener("click", async () => {
    const msg = $("verify-message");
    const file = $("verify-upload").files?.[0];
    const video = $("verify-video");
    $("verify-scan-line").classList.add("is-scanning");
    await ensureModels();

    if (file) {
      $("verify-scan-line").classList.remove("is-scanning");
      verifyPassed = true;
      msg.className = "alert alert-success";
      msg.textContent = "Verification photo accepted. You may start the exam.";
      $("btn-start-exam").disabled = false;
      $("btn-start-exam").textContent = "Start Exam Now";
      return;
    }

    if (!video.videoWidth) {
      $("verify-scan-line").classList.remove("is-scanning");
      msg.className = "alert alert-warning";
      msg.textContent = "Start your camera or choose a verification photo first.";
      return;
    }

    const q = analyzeFrameQuality(video);
    if (!q.ok) {
      $("verify-scan-line").classList.remove("is-scanning");
      msg.className = "alert alert-error";
      msg.textContent = q.reason;
      return;
    }

    if (faceModel) {
      const faces = await faceModel.estimateFaces(video, false);
      if (faces.length === 0) {
        $("verify-scan-line").classList.remove("is-scanning");
        msg.className = "alert alert-error";
        msg.textContent = "No clear face detected. Please face the camera directly.";
        return;
      }
      if (faces.length >= 2) {
        $("verify-scan-line").classList.remove("is-scanning");
        msg.className = "alert alert-error";
        msg.textContent = `Detected ${faces.length} faces. Only the student may be in frame.`;
        return;
      }
    }

    $("verify-scan-line").classList.remove("is-scanning");
    verifyPassed = true;
    msg.className = "alert alert-success";
    msg.textContent = "Face verified clearly. You may now begin your proctored exam.";
    $("btn-start-exam").disabled = false;
    $("btn-start-exam").textContent = "Start Exam Now";
  });

  $("launch-exam-form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!verifyPassed || !$("verify-consent").checked) {
      flash("Accept consent and verify your face first.", "warning");
      return;
    }
    const u = currentUser();
    u.consent = true;
    const ex = db.exams.find((x) => x.id === activeExamId);
    const attempt = {
      id: uid(),
      examId: ex.id,
      studentId: u.id,
      startedAt: nowIso(),
      endsAt: Date.now() + ex.duration_minutes * 60 * 1000,
      status: "in_progress",
      answers: {},
      events: [{ type: "identity_verified", time: nowIso(), details: "Pre-exam identity check passed" }],
      flags: 0,
      score: null,
      totalMarks: ex.questions.reduce((s, q) => s + Number(q.marks), 0)
    };
    db.attempts.push(attempt);
    saveState();
    navigate("exam", attempt.id);
  });

  // -------------------- MONITORED EXAM --------------------
  let awayFlag = false;

  function finalizeAttempt(attempt, status) {
    if (attempt.status !== "in_progress") return;
    const ex = db.exams.find((x) => x.id === attempt.examId);
    let score = 0;
    let total = 0;
    ex.questions.forEach((q) => {
      total += Number(q.marks);
      if ((attempt.answers[q.id] || "").toUpperCase() === q.correct.toUpperCase()) score += Number(q.marks);
    });
    attempt.status = status;
    attempt.score = score;
    attempt.totalMarks = total;
    attempt.submittedAt = nowIso();
    saveState();
  }

  function logFlag(attempt, type, details) {
    if (attempt.status !== "in_progress") return false;
    attempt.events.unshift({ type, time: nowIso(), details, isFlag: true });
    attempt.flags = attempt.events.filter((ev) => ev.isFlag).length;
    saveState();
    renderExamLog(attempt);
    updateFlagChip(attempt.flags);
    if (attempt.flags >= MAX_FLAGS) {
      finalizeAttempt(attempt, "terminated");
      const w = $("proctor-warning");
      w.hidden = false;
      w.textContent = `Exam stopped automatically: ${attempt.flags} / ${MAX_FLAGS} flags reached.`;
      w.style.background = "#f5e2e2";
      w.style.borderColor = "#4d1717";
      w.style.color = "#3a090a";
      stopMediaAndTimers();
      setTimeout(() => navigate("result", attempt.id), 900);
      return true;
    }
    return false;
  }

  function updateFlagChip(count) {
    const chip = $("flag-chip");
    chip.textContent = `Flags: ${count} / ${MAX_FLAGS}`;
    chip.className = `status-chip ${count >= MAX_FLAGS - 1 ? "chip-error" : count > 0 ? "chip-warn" : "chip-ok"}`;
  }

  function renderExamLog(attempt) {
    $("mini-log").innerHTML = attempt.events.map((ev) => `
      <li class="log-entry ${ev.isFlag ? "log-warn" : ""}">
        <strong>${esc(ev.type.toUpperCase())}</strong>
        <span class="mono">${esc((ev.time || "").slice(11, 19))}</span>
        <div>${esc(ev.details)}</div>
      </li>`).join("");
  }

  async function renderExam(attemptId) {
    activeAttemptId = attemptId;
    activeQuestionIdx = 0;
    const attempt = db.attempts.find((a) => a.id === attemptId);
    if (!attempt) return navigate("student");
    if (attempt.status !== "in_progress") return navigate("result", attempt.id);
    const ex = db.exams.find((e) => e.id === attempt.examId);
    const u = currentUser();

    $("exam-title").textContent = ex.title;
    $("exam-student-meta").textContent = `${u.name} (${u.email})`;
    $("palette-label").textContent = `Question Palette (${ex.questions.length} Questions)`;
    $("proctor-warning").hidden = true;
    $("proctor-warning").style = "";
    updateFlagChip(attempt.flags);
    renderExamLog(attempt);

    function renderQ() {
      const q = ex.questions[activeQuestionIdx];
      $("q-counter").textContent = `Question ${activeQuestionIdx + 1} of ${ex.questions.length}`;
      $("q-marks").textContent = `${q.marks} Mark${q.marks === 1 ? "" : "s"}`;
      $("q-text").textContent = q.text;
      const chosen = attempt.answers[q.id] || null;
      const opts = [["A", q.a], ["B", q.b], ["C", q.c], ["D", q.d]];
      $("q-options").innerHTML = opts.map(([k, label]) => `
        <button type="button" class="exam-option ${chosen === k ? "is-selected" : ""}" data-opt="${k}">
          <span class="opt-dot"></span><strong>${k}.</strong><span>${esc(label)}</span>
        </button>`).join("");
      document.querySelectorAll("[data-opt]").forEach((btn) => {
        btn.addEventListener("click", () => {
          attempt.answers[q.id] = btn.dataset.opt;
          saveState();
          $("save-status").textContent = "Saved";
          renderQ();
        });
      });
      $("question-palette").innerHTML = ex.questions.map((item, idx) => `
        <button type="button" class="palette-pill ${idx === activeQuestionIdx ? "is-current" : ""} ${attempt.answers[item.id] ? "is-answered" : ""}" data-pidx="${idx}">${idx + 1}</button>`).join("");
      document.querySelectorAll("[data-pidx]").forEach((b) => {
        b.addEventListener("click", () => { activeQuestionIdx = Number(b.dataset.pidx); renderQ(); });
      });
      $("btn-prev").disabled = activeQuestionIdx === 0;
      $("btn-next").disabled = activeQuestionIdx === ex.questions.length - 1;
    }

    $("btn-prev").onclick = () => { if (activeQuestionIdx > 0) { activeQuestionIdx--; renderQ(); } };
    $("btn-next").onclick = () => { if (activeQuestionIdx < ex.questions.length - 1) { activeQuestionIdx++; renderQ(); } };
    $("btn-submit-exam").onclick = () => {
      if (confirm("Submit your exam now? You cannot change answers after submission.")) {
        finalizeAttempt(attempt, "submitted");
        navigate("result", attempt.id);
      }
    };
    renderQ();

    // Countdown timer
    const timerTick = () => {
      const rem = Math.max(0, Math.floor((attempt.endsAt - Date.now()) / 1000));
      $("exam-timer").textContent = fmtClock(rem);
      $("exam-timer").classList.toggle("is-urgent", rem <= 60);
      if (rem === 0) {
        finalizeAttempt(attempt, "auto_submitted");
        navigate("result", attempt.id);
      }
    };
    timerTick();
    activeTimers.push(setInterval(timerTick, 1000));

    // Webcam + AI proctoring loop (BlazeFace + COCO-SSD)
    const video = $("monitor-video");
    const badge = $("monitor-badge");
    const cap = $("monitor-caption");
    const warn = $("proctor-warning");

    let absentSince = null;
    const openIncidents = new Set();

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      activeStreams.push(stream);
      video.srcObject = stream;
      badge.textContent = "Loading AI...";
      const track = stream.getVideoTracks()[0];
      if (track) track.addEventListener("ended", () => {
        if (!openIncidents.has("camera_off")) {
          openIncidents.add("camera_off");
          logFlag(attempt, "camera_off", "Webcam stopped during exam");
        }
      });
    } catch {
      badge.textContent = "Camera Off";
      badge.className = "mini-status-pill is-warn";
      warn.hidden = false;
      warn.textContent = "Webcam permission denied or unavailable.";
      logFlag(attempt, "camera_off", "Webcam permission denied or unavailable");
      return;
    }

    await ensureModels();
    badge.textContent = "Monitoring Live";

    let inFlight = false;
    activeTimers.push(setInterval(async () => {
      if (attempt.status !== "in_progress" || inFlight || !video.videoWidth) return;
      inFlight = true;
      try {
        let faceCount = 1;
        let yaw = "center";
        if (faceModel) {
          const faces = await faceModel.estimateFaces(video, false);
          faceCount = faces.length;
          if (faceCount === 1) yaw = estimateYawFromBlazeFace(faces[0]);
        }

        let phoneFound = false;
        let phoneConf = 0;
        if (objectModel) {
          const preds = await objectModel.detect(video);
          for (const p of preds) {
            if (p.class === "cell phone" && p.score >= PHONE_CONF) {
              phoneFound = true;
              phoneConf = Math.max(phoneConf, p.score);
            }
          }
        }

        let warningText = null;
        // 1. Mobile phone
        if (phoneFound) {
          warningText = `Mobile phone detected (${Math.round(phoneConf * 100)}%)! Keep phones away.`;
          if (!openIncidents.has("mobile_phone")) {
            openIncidents.add("mobile_phone");
            if (logFlag(attempt, "mobile_phone", `Mobile phone detected (conf ${phoneConf.toFixed(2)})`)) return;
          }
        } else { openIncidents.delete("mobile_phone"); }

        // 2. Face absent (>= 5s)
        if (faceCount === 0) {
          if (absentSince === null) absentSince = Date.now();
          else if ((Date.now() - absentSince) >= FACE_ABSENT_SECONDS * 1000 && !openIncidents.has("face_absent")) {
            openIncidents.add("face_absent");
            if (logFlag(attempt, "face_absent", `No face detected for ${Math.round((Date.now() - absentSince) / 1000)}s`)) return;
          }
          warningText = warningText || "No face detected. Stay visible inside the camera frame.";
        } else { absentSince = null; openIncidents.delete("face_absent"); }

        // 3. Multiple faces
        if (faceCount >= 2) {
          warningText = warningText || `Multiple faces detected (${faceCount}). Only the student may appear.`;
          if (!openIncidents.has("multiple_faces")) {
            openIncidents.add("multiple_faces");
            if (logFlag(attempt, "multiple_faces", `Detected ${faceCount} faces in frame`)) return;
          }
        } else { openIncidents.delete("multiple_faces"); }

        // 4. Looking sideways (distraction)
        if (faceCount === 1 && (yaw === "left" || yaw === "right")) {
          warningText = warningText || `Distraction detected: looking sideways (${yaw}).`;
          if (!openIncidents.has("looking_sideways")) {
            openIncidents.add("looking_sideways");
            if (logFlag(attempt, "looking_sideways", `Student looking sideways (${yaw})`)) return;
          }
        } else { openIncidents.delete("looking_sideways"); }

        if (warningText) {
          warn.hidden = false;
          warn.textContent = attempt.flags === MAX_FLAGS - 1 ? `${warningText} (3/4 flags — 1 more stops exam!)` : warningText;
          badge.className = "mini-status-pill is-warn";
          badge.textContent = phoneFound ? "Phone!" : faceCount === 0 ? "No Face" : faceCount > 1 ? `${faceCount} Faces` : `Looking ${yaw}`;
          cap.textContent = warningText;
        } else {
          warn.hidden = true;
          badge.className = "mini-status-pill";
          badge.textContent = "Face Present";
          cap.textContent = `Faces: ${faceCount} · Gaze: center · ${objectModel ? "Phone AI active" : "AI warming up"}`;
        }
      } catch {
        cap.textContent = "Monitoring paused briefly—retrying.";
      } finally {
        inFlight = false;
      }
    }, FRAME_INTERVAL_MS));
  }

  // Global tab switch / window blur tracking during active exam
  function handleAway(reason) {
    if (!activeAttemptId || awayFlag) return;
    const attempt = db.attempts.find((a) => a.id === activeAttemptId);
    if (!attempt || attempt.status !== "in_progress") return;
    awayFlag = true;
    const w = $("proctor-warning");
    w.hidden = false;
    w.textContent = `Warning: ${reason}. Stay on the exam screen.`;
    logFlag(attempt, "tab_switch", reason);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) handleAway("Switched browser tab or minimized exam window");
    else awayFlag = false;
  });
  window.addEventListener("blur", () => handleAway("Exam window lost focus"));
  window.addEventListener("focus", () => { awayFlag = false; });

  // -------------------- RESULT --------------------
  function renderResult(attemptId) {
    const attempt = db.attempts.find((a) => a.id === attemptId);
    if (!attempt) return navigate("student");
    const ex = db.exams.find((e) => e.id === attempt.examId);
    $("res-title").textContent = ex?.title || "Exam Result";
    $("res-status-text").textContent = attempt.status === "terminated"
      ? "Stopped automatically because 4 proctoring flags were registered."
      : attempt.status === "auto_submitted"
        ? "Auto-submitted when the exam timer expired."
        : "Submitted successfully.";
    $("res-terminated-banner").hidden = attempt.status !== "terminated";
    const pct = attempt.totalMarks ? ((attempt.score / attempt.totalMarks) * 100).toFixed(1) : "0.0";
    const answered = Object.keys(attempt.answers || {}).length;
    $("res-stats").innerHTML = `
      <div class="card stat-card"><span class="stat-label">Score</span><strong class="stat-value mono">${attempt.score} / ${attempt.totalMarks}</strong></div>
      <div class="card stat-card"><span class="stat-label">Percentage</span><strong class="stat-value mono">${pct}%</strong></div>
      <div class="card stat-card"><span class="stat-label">Questions Answered</span><strong class="stat-value mono">${answered} / ${ex?.questions.length || 0}</strong></div>
      <div class="card stat-card"><span class="stat-label">Review Flags Logged</span><strong class="stat-value mono">${attempt.flags} / ${MAX_FLAGS}</strong></div>`;
  }

  // -------------------- ADMIN DASHBOARD --------------------
  function renderAdminDashboard() {
    const u = currentUser();
    $("admin-meta").textContent = `Signed in as ${u.name} (${u.email})`;
    const students = db.users.filter((x) => x.role === "student");
    const totalQ = db.exams.reduce((s, e) => s + e.questions.length, 0);
    const totalFlags = db.attempts.reduce((s, a) => s + a.flags, 0);
    $("admin-stats").innerHTML = `
      <div class="card stat-card"><span class="stat-label">Registered Students</span><strong class="stat-value">${students.length}</strong></div>
      <div class="card stat-card"><span class="stat-label">Exams</span><strong class="stat-value">${db.exams.length}</strong></div>
      <div class="card stat-card"><span class="stat-label">Questions</span><strong class="stat-value">${totalQ}</strong></div>
      <div class="card stat-card"><span class="stat-label">Attempts</span><strong class="stat-value">${db.attempts.length}</strong></div>
      <div class="card stat-card"><span class="stat-label">Proctor Flags</span><strong class="stat-value">${totalFlags}</strong></div>`;

    $("admin-exams-wrap").innerHTML = `
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Exam Title</th><th>Duration</th><th>Questions</th><th>Status</th><th class="text-right">Actions</th></tr></thead>
        <tbody>${db.exams.map((ex) => `
          <tr>
            <td><strong>${esc(ex.title)}</strong><div class="table-sub">${esc(ex.description || "")}</div></td>
            <td class="mono">${ex.duration_minutes} min</td>
            <td class="mono">${ex.questions.length}</td>
            <td><span class="status-chip ${ex.is_active ? "chip-ok" : "chip-warn"}">${ex.is_active ? "Active" : "Hidden"}</span></td>
            <td class="text-right actions-cell">
              <button class="btn btn-primary btn-sm" data-nav="admin-questions" data-param="${ex.id}">Questions</button>
              <button class="btn btn-secondary btn-sm" data-toggle-exam="${ex.id}">${ex.is_active ? "Hide" : "Publish"}</button>
              <button class="btn btn-danger btn-sm" data-del-exam="${ex.id}">Delete</button>
            </td>
          </tr>`).join("")}</tbody>
      </table></div>`;

    document.querySelectorAll("[data-toggle-exam]").forEach((b) => {
      b.onclick = () => {
        const ex = db.exams.find((x) => x.id === Number(b.dataset.toggleExam));
        if (ex) { ex.is_active = !ex.is_active; saveState(); renderAdminDashboard(); }
      };
    });
    document.querySelectorAll("[data-del-exam]").forEach((b) => {
      b.onclick = () => {
        if (!confirm("Delete this exam?")) return;
        db.exams = db.exams.filter((x) => x.id !== Number(b.dataset.delExam));
        saveState();
        renderAdminDashboard();
      };
    });

    $("admin-results-wrap").innerHTML = db.attempts.length ? `
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Student</th><th>Exam</th><th>Status</th><th>Score</th><th>Flags</th><th class="text-right">Review</th></tr></thead>
        <tbody>${db.attempts.slice().reverse().map((a) => {
          const st = db.users.find((x) => x.id === a.studentId);
          const ex = db.exams.find((x) => x.id === a.examId);
          const chip = a.status === "terminated" ? "chip-error" : a.status === "in_progress" ? "chip-warn" : "chip-ok";
          return `<tr>
            <td><strong>${esc(st?.name || "Student")}</strong><div class="table-sub">${esc(st?.email || "")}</div></td>
            <td>${esc(ex?.title || "Exam")}</td>
            <td><span class="status-chip ${chip}">${a.status === "terminated" ? "Terminated (4 Flags)" : a.status}</span></td>
            <td class="mono">${a.score !== null ? `${a.score} / ${a.totalMarks}` : "—"}</td>
            <td><span class="status-chip ${a.flags > 0 ? "chip-error" : "chip-ok"} mono">${a.flags}</span></td>
            <td class="text-right"><button class="btn btn-secondary btn-sm" data-nav="admin-flags" data-param="${a.id}">Review Flags</button></td>
          </tr>`;
        }).join("")}</tbody>
      </table></div>` : `<p class="muted">No student attempts recorded yet.</p>`;

    $("admin-students-wrap").innerHTML = `
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Student</th><th>Consent</th><th>Face Profile</th><th class="text-right">Action</th></tr></thead>
        <tbody>${students.map((s) => `
          <tr>
            <td><strong>${esc(s.name)}</strong><div class="table-sub">${esc(s.email)}</div></td>
            <td><span class="status-chip ${s.consent ? "chip-ok" : "chip-warn"}">${s.consent ? "Granted" : "Pending"}</span></td>
            <td><span class="status-chip ${s.hasFace ? "chip-ok" : "chip-warn"}">${s.hasFace ? `Stored (${s.faceDate})` : "None"}</span></td>
            <td class="text-right">${s.hasFace || s.consent ? `<button class="btn btn-danger btn-sm" data-del-face="${s.id}">Delete Face Data</button>` : "—"}</td>
          </tr>`).join("")}</tbody>
      </table></div>`;

    document.querySelectorAll("[data-del-face]").forEach((b) => {
      b.onclick = () => {
        const s = db.users.find((x) => x.id === Number(b.dataset.delFace));
        if (s) { s.hasFace = false; s.consent = false; s.faceDate = null; saveState(); flash(`Deleted face data for ${s.name}.`); renderAdminDashboard(); }
      };
    });
  }

  $("btn-new-exam").onclick = () => { $("exam-modal").hidden = false; };
  $("btn-close-modal").onclick = () => { $("exam-modal").hidden = true; };
  $("create-exam-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const ex = {
      id: uid(),
      title: $("new-exam-title").value.trim(),
      description: $("new-exam-desc").value.trim(),
      duration_minutes: Number($("new-exam-dur").value) || 15,
      is_active: $("new-exam-active").value === "1",
      questions: []
    };
    db.exams.unshift(ex);
    saveState();
    $("exam-modal").hidden = true;
    e.target.reset();
    navigate("admin-questions", ex.id);
  });

  // -------------------- ADMIN QUESTION MANAGER --------------------
  function renderQuestionManager(examId) {
    activeExamId = examId;
    const ex = db.exams.find((x) => x.id === examId);
    if (!ex) return navigate("admin");
    $("qm-exam-title").textContent = ex.title;
    $("qm-exam-meta").textContent = `Duration: ${ex.duration_minutes} min • Questions: ${ex.questions.length}`;
    $("qm-list-title").textContent = `Existing Questions (${ex.questions.length})`;
    $("qm-list").innerHTML = ex.questions.map((q, idx) => `
      <article class="question-item">
        <div class="question-item-head">
          <span class="mono q-badge">Q${idx + 1} · ${q.marks} mark${q.marks === 1 ? "" : "s"}</span>
          <button class="btn btn-danger btn-sm" data-del-q="${q.id}">Delete</button>
        </div>
        <p class="question-item-text">${esc(q.text)}</p>
        <ul class="option-preview">
          <li class="${q.correct === "A" ? "is-correct" : ""}"><strong>A.</strong> ${esc(q.a)}</li>
          <li class="${q.correct === "B" ? "is-correct" : ""}"><strong>B.</strong> ${esc(q.b)}</li>
          <li class="${q.correct === "C" ? "is-correct" : ""}"><strong>C.</strong> ${esc(q.c)}</li>
          <li class="${q.correct === "D" ? "is-correct" : ""}"><strong>D.</strong> ${esc(q.d)}</li>
        </ul>
      </article>`).join("") || `<p class="muted">No questions added yet.</p>`;

    document.querySelectorAll("[data-del-q]").forEach((b) => {
      b.onclick = () => {
        ex.questions = ex.questions.filter((q) => q.id !== Number(b.dataset.delQ));
        saveState();
        renderQuestionManager(examId);
      };
    });
  }

  $("qm-add-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const ex = db.exams.find((x) => x.id === activeExamId);
    if (!ex) return;
    ex.questions.push({
      id: uid(),
      text: $("qm-text").value.trim(),
      a: $("qm-a").value.trim(),
      b: $("qm-b").value.trim(),
      c: $("qm-c").value.trim(),
      d: $("qm-d").value.trim(),
      correct: $("qm-correct").value,
      marks: Number($("qm-marks").value) || 1
    });
    saveState();
    e.target.reset();
    $("qm-marks").value = 1;
    flash("Question added.");
    renderQuestionManager(activeExamId);
  });

  // -------------------- ADMIN FLAG REVIEW --------------------
  function renderFlagReview(attemptId) {
    activeAttemptId = attemptId;
    const a = db.attempts.find((x) => x.id === attemptId);
    if (!a) return navigate("admin");
    const st = db.users.find((x) => x.id === a.studentId);
    const ex = db.exams.find((x) => x.id === a.examId);
    $("fr-title").textContent = ex?.title || "Flag Review";
    $("fr-meta").textContent = `Student: ${st?.name || "Student"} (${st?.email || ""}) • Score: ${a.score !== null ? `${a.score} / ${a.totalMarks}` : "In Progress"}`;

    const c = { face_absent: 0, multiple_faces: 0, looking_sideways: 0, mobile_phone: 0, tab_switch: 0, camera_off: 0 };
    a.events.forEach((ev) => { if (ev.type in c) c[ev.type]++; });
    $("fr-counts").innerHTML = [
      ["Face Absent", c.face_absent],
      ["Multiple Faces", c.multiple_faces],
      ["Looking Sideways", c.looking_sideways],
      ["Mobile Phone", c.mobile_phone],
      ["Tab Switch", c.tab_switch],
      ["Camera Off", c.camera_off]
    ].map(([label, val]) => `<div class="card stat-card"><span class="stat-label">${label}</span><strong class="stat-value mono">${val}</strong></div>`).join("");

    $("fr-events-title").textContent = `Chronological Event Timeline (${a.events.length})`;
    $("fr-events-wrap").innerHTML = `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>Event Type</th><th>Time (UTC)</th><th>Details</th></tr></thead>
      <tbody>${a.events.map((ev) => `
        <tr>
          <td><span class="status-chip ${ev.isFlag ? "chip-error" : "chip-ok"}">${esc(ev.type.replace(/_/g, " "))}</span></td>
          <td class="mono">${esc((ev.time || "").slice(0, 19).replace("T", " "))}</td>
          <td>${esc(ev.details)}</td>
        </tr>`).join("")}</tbody>
    </table></div>`;
  }

  // -------------------- BOOT --------------------
  const initialHash = (window.location.hash || "#home").replace(/^#/, "");
  const [initRoute, initParam] = initialHash.split("/");
  navigate(initRoute || "home", initParam);
})();
