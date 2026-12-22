/* =====================================================================
   face_capture.js — Handles guided 3D Face ID enrollment & pre-exam check
   Uses getUserMedia to send JPEG frames over HTTPS/localhost with CSRF.
   ===================================================================== */
(function () {
  const cfg = window.PROCTOR_PAGE;
  if (!cfg) return;

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const canvas = document.getElementById("capture-canvas");

  async function postJson(url, body) {
    const resp = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken,
      },
      body: JSON.stringify(body),
    });
    const data = await resp.json().catch(() => ({ ok: false, error: "Unexpected server response." }));
    return { status: resp.status, data };
  }

  function grabVideoFrame(videoEl, maxWidth = 640, quality = 0.9) {
    const vw = videoEl.videoWidth || 640;
    const vh = videoEl.videoHeight || 480;
    const scale = Math.min(1, maxWidth / vw);
    canvas.width = Math.round(vw * scale);
    canvas.height = Math.round(vh * scale);
    const ctx = canvas.getContext("2d");
    ctx.drawImage(videoEl, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", quality);
  }

  function fileToDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("Could not read image file."));
      reader.readAsDataURL(file);
    });
  }

  // -------------------- MODE 1: 3D Face Registration --------------------
  if (cfg.mode === "enroll") {
    const video = document.getElementById("enroll-video");
    const placeholder = document.getElementById("ring-placeholder");
    const ringTicks = document.getElementById("ring-ticks");
    const promptEl = document.getElementById("ring-prompt");
    const badgeEl = document.getElementById("scanner-badge");
    const msgEl = document.getElementById("enroll-message");
    const helperEl = document.getElementById("scan-helper");
    const thumbRow = document.getElementById("thumb-row");
    const consentEl = document.getElementById("enroll-consent");
    const startBtn = document.getElementById("btn-start-scan");
    const uploadBtn = document.getElementById("btn-save-upload");
    const uploadInput = document.getElementById("enroll-upload");
    const continueWrap = document.getElementById("enroll-continue-wrap");

    const POSES = ["Front", "Left", "Right", "Up", "Down"];
    const TOTAL_TICKS = 40;
    const tickEls = [];
    for (let i = 0; i < TOTAL_TICKS; i++) {
      const el = document.createElement("span");
      el.className = "ring-tick";
      el.style.transform = `rotate(${(360 / TOTAL_TICKS) * i}deg) translateY(-118px)`;
      ringTicks.appendChild(el);
      tickEls.push(el);
    }

    function setProgress(pct) {
      const lit = Math.round((pct / 100) * TOTAL_TICKS);
      tickEls.forEach((t, idx) => t.classList.toggle("is-lit", idx < lit));
      badgeEl.textContent = pct >= 100 ? "Scan Complete" : `3D Scanning ${pct}%`;
    }

    let stream = null;
    let scanning = false;

    async function saveReferenceFrames(frameDataUrls) {
      const payload = Array.isArray(frameDataUrls)
        ? { frames: frameDataUrls, consent: consentEl.checked }
        : { frame: frameDataUrls, consent: consentEl.checked };
      const { data } = await postJson(cfg.urls.registerFace, payload);
      if (data.ok) {
        badgeEl.className = "status-chip chip-ok";
        badgeEl.textContent = "Enrolled";
        msgEl.className = "alert alert-success";
        msgEl.textContent = data.message;
        promptEl.textContent = "Face Profile Saved";
        setProgress(100);
        if (continueWrap) continueWrap.hidden = false;
      } else {
        badgeEl.className = "status-chip chip-warn";
        msgEl.className = "alert alert-error";
        msgEl.textContent = data.error || "Could not save face profile.";
      }
      return data.ok;
    }

    startBtn?.addEventListener("click", async () => {
      if (scanning) return;
      if (!consentEl.checked) {
        msgEl.className = "alert alert-warning";
        msgEl.textContent = "Please tick the webcam consent checkbox before scanning.";
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
        video.srcObject = stream;
        video.hidden = false;
        placeholder.style.display = "none";
      } catch (err) {
        msgEl.className = "alert alert-warning";
        msgEl.textContent = "Camera access denied or unavailable. Use the Fallback Photo Upload option instead.";
        return;
      }

      scanning = true;
      startBtn.disabled = true;
      thumbRow.innerHTML = "";
      document.querySelectorAll(".pose-pill").forEach((p) => {
        p.classList.remove("is-done");
        p.textContent = p.dataset.pose;
      });

      const capturedFrames = [];
      let captured = 0;

      for (const pose of POSES) {
        promptEl.textContent = pose === "Front" ? "Look straight ahead" : `Turn your head slightly ${pose.toUpperCase()}`;
        helperEl.textContent = `Hold still for ${pose} capture...`;
        await new Promise((r) => setTimeout(r, 950));

        const frame = grabVideoFrame(video, 640, 0.9);
        const { data } = await postJson(cfg.urls.checkFace, { frame });
        if (!data.ok) {
          const reason = data.message || data.error || "Face is not clear enough. Adjust lighting and hold still.";
          helperEl.textContent = reason;
          msgEl.className = "alert alert-warning";
          msgEl.textContent = reason;
          promptEl.textContent = "Face Not Clear";
          await new Promise((r) => setTimeout(r, 1400));
          const retryFrame = grabVideoFrame(video, 640, 0.9);
          const retry = await postJson(cfg.urls.checkFace, { frame: retryFrame });
          if (!retry.ok) {
            const retryReason = retry.message || retry.error || reason;
            msgEl.className = "alert alert-error";
            msgEl.textContent = retryReason;
            helperEl.textContent = retryReason;
            scanning = false;
            startBtn.disabled = false;
            badgeEl.textContent = "Retry Needed";
            promptEl.textContent = "Fix Visibility";
            if (stream) stream.getTracks().forEach((t) => t.stop());
            return;
          }
          capturedFrames.push(retryFrame);
          addThumb(retryFrame, pose);
        } else {
          capturedFrames.push(frame);
          addThumb(frame, pose);
        }

        captured += 1;
        setProgress(Math.round((captured / POSES.length) * 100));
        const pill = document.querySelector(`.pose-pill[data-pose="${pose}"]`);
        if (pill) {
          pill.classList.add("is-done");
          pill.textContent = `✓ ${pose}`;
        }
      }

      helperEl.textContent = "Averaging multi-pose SFace embeddings for higher accuracy...";
      await saveReferenceFrames(capturedFrames.length ? capturedFrames : [grabVideoFrame(video, 640, 0.9)]);
      if (stream) {
        stream.getTracks().forEach((t) => t.stop());
      }
      scanning = false;
      startBtn.disabled = false;
    });

    function addThumb(dataUrl, label) {
      const wrap = document.createElement("div");
      wrap.className = "thumb-item";
      wrap.innerHTML = `<img src="${dataUrl}" alt="${label} pose" /><span>${label}</span>`;
      thumbRow.appendChild(wrap);
    }

    uploadBtn?.addEventListener("click", async () => {
      if (!consentEl.checked) {
        msgEl.className = "alert alert-warning";
        msgEl.textContent = "Please tick the webcam consent checkbox first.";
        return;
      }
      const file = uploadInput.files?.[0];
      if (!file) {
        msgEl.className = "alert alert-warning";
        msgEl.textContent = "Please choose a photo file first.";
        return;
      }
      const dataUrl = await fileToDataUrl(file);
      await saveReferenceFrames(dataUrl);
    });
  }

  // -------------------- MODE 2: Pre-Exam Verification --------------------
  if (cfg.mode === "verify") {
    const video = document.getElementById("verify-video");
    const camBadge = document.getElementById("verify-cam-badge");
    const msgEl = document.getElementById("verify-message");
    const startCamBtn = document.getElementById("btn-start-cam");
    const verifyBtn = document.getElementById("btn-verify-face");
    const startExamBtn = document.getElementById("btn-start-exam");
    const uploadInput = document.getElementById("verify-upload");
    const scanLine = document.getElementById("verify-scan-line");

    let stream = null;

    startCamBtn?.addEventListener("click", async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
        video.srcObject = stream;
        camBadge.className = "status-chip chip-ok";
        camBadge.textContent = "Camera Live";
        msgEl.textContent = "Camera is live. Click \"Verify My Face\" to match your profile.";
      } catch (err) {
        camBadge.className = "status-chip chip-warn";
        camBadge.textContent = "Camera Unavailable";
        msgEl.textContent = "Could not access webcam. You can upload a verification photo on the right.";
      }
    });

    verifyBtn?.addEventListener("click", async () => {
      let frame = null;
      const file = uploadInput?.files?.[0];
      if (file) {
        frame = await fileToDataUrl(file);
      } else if (stream && video.videoWidth > 0) {
        frame = grabVideoFrame(video);
      } else {
        msgEl.className = "alert alert-warning";
        msgEl.textContent = "Start your camera or choose a verification photo first.";
        return;
      }

      verifyBtn.disabled = true;
      scanLine?.classList.add("is-scanning");
      const { data } = await postJson(cfg.urls.verifyFace, { frame });
      scanLine?.classList.remove("is-scanning");
      verifyBtn.disabled = false;

      if (data.ok && data.matched) {
        msgEl.className = "alert alert-success";
        msgEl.textContent = data.message;
        startExamBtn.disabled = false;
        startExamBtn.textContent = "Start Exam Now";
      } else {
        msgEl.className = "alert alert-error";
        msgEl.textContent = data.error || "Face verification failed. Please retry.";
      }
    });
  }
})();
