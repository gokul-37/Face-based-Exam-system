# Online Examination System with Face-Based Proctoring

A lightweight, college-friendly web application for conducting remote objective (MCQ) exams with webcam-assisted identity verification, real-time OpenCV face monitoring, automatic scoring, and human-reviewable event logs.

> **Important Note:** Face-related flags (`face_absent`, `multiple_faces`, `face_mismatch`, `camera_off`) are recorded as events for **human review**, never as automatic proof of cheating.

---

## Tech Stack
- **Backend:** Python 3, Flask, Flask-WTF (CSRF), Werkzeug password hashing
- **Frontend:** HTML, CSS, vanilla JavaScript (no React / no build step)
- **Computer Vision:** OpenCV CPU models from OpenCV Zoo
  - **YuNet** (`cv2.FaceDetectorYN`) for face detection
  - **SFace** (`cv2.FaceRecognizerSF`) for 128-D face embedding verification
- **Database:** SQLite (`data/exam_proctor.db`)
- **Hardware Target:** Laptop with **4 GB RAM**, no GPU required

---

## Folder Structure
```text
online_exam_proctoring/
├── app.py                      # App factory, CSRF, security headers, landing page
├── config.py                   # Single config file (security + all proctoring thresholds)
├── db.py                       # SQLite helpers and 7-table schema
├── auth.py                     # Register, login, logout, RBAC decorators
├── admin.py                    # Admin exam/question CRUD, results, flag review, delete face data
├── student.py                  # Consent, face verification, exam engine, timer, auto-save, monitoring
├── proctor.py                  # YuNet + SFace wrapper & continuous-incident FlagTracker
├── models/                     # Downloaded ONNX models (gitignored)
├── scripts/
│   ├── download_models.py      # Downloads YuNet & SFace ONNX (verifies not Git LFS pointers)
│   └── seed_db.py              # Idempotent demo admin, student & sample exam
├── templates/
│   ├── base.html, home.html, error.html
│   ├── auth/                   # login.html, register.html
│   ├── student/                # dashboard.html, consent_verify.html, exam.html, result.html
│   └── admin/                  # dashboard.html, exam_form.html, questions.html, question_edit.html, flag_review.html
├── static/
│   ├── css/style.css
│   └── js/                     # face_capture.js, exam.js
├── tests/
│   ├── test_phase1_auth.py
│   ├── test_phase2_admin.py
│   ├── test_scoring.py
│   ├── test_timer.py
│   └── test_flags.py
└── requirements.txt
```

---

## Setup Steps

```powershell
cd online_exam_proctoring

# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Download official OpenCV Zoo ONNX models (verifies real ONNX files)
python scripts/download_models.py

# 3. Seed demo admin, demo student, and sample exam
python scripts/seed_db.py

# 4. Run the Flask server
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

### Demo Accounts
| Role | Email | Password |
|---|---|---|
| **Admin** | `admin@exam.local` | `Admin@123` |
| **Student** | `student@exam.local` | `Student@123` |

---

## Running Tests
```powershell
python -m pytest -v
```

---

## How It Works
1. **Login / Registration:** Passwords are hashed with `werkzeug.security`. Self-registration always assigns the `student` role.
2. **Consent & Face Registration:** Student accepts webcam consent and completes the guided **3D Face ID Scanner** (or fallback photo upload). Exactly one face is required; only the numeric SFace embedding (`float32` bytes) is saved in `face_embeddings`.
3. **Pre-Exam Verification:** Live webcam (or fallback photo) is compared to the registered embedding using cosine similarity against `Config.SFACE_COSINE_THRESHOLD`.
4. **Timed Exam & Auto-Save:** The server stores `started_at` and `ends_at`. Every answer selection auto-saves to SQLite so refreshing the page loses nothing. `correct_option` is never sent to the browser.
5. **Live Monitoring:** Every `2s`, the browser posts a downscaled JPEG frame (`<= 640px`). YuNet counts faces and SFace runs periodically (`VERIFY_EVERY_N_FRAMES = 3`). `FlagTracker` logs **one row per continuous incident** in `proctor_events` and closes it when cleared.
6. **Evaluation & Review:** When submitted or when the server deadline expires, answers are graded automatically on the server. Admins review scores, inspect chronological flag timelines, and can delete a student's stored face data.

### Key Thresholds (`config.py`)
| Setting | Default | Purpose |
|---|---|---|
| `FRAME_INTERVAL_SECONDS` | `2` | Browser frame upload cadence |
| `FACE_ABSENT_SECONDS` | `5` | Seconds without a face before logging `face_absent` |
| `MULTIPLE_FACES_THRESHOLD` | `2` | Faces needed to trigger `multiple_faces` |
| `VERIFY_EVERY_N_FRAMES` | `3` | Frequency of SFace verification (saves CPU) |
| `MISMATCH_CONSECUTIVE_LIMIT` | `3` | Consecutive failed matches before logging `face_mismatch` |
| `SFACE_COSINE_THRESHOLD` | `0.363` | OpenCV SFace cosine match threshold |

---

## Limitations & Privacy
- **No anti-spoofing liveness model:** Printed photos or phone screens held up to a camera may fool SFace in simple CPU-only setups.
- **Lighting & camera angle:** Poor lighting, strong backlight, or heavy occlusion can lower cosine similarity and cause false mismatch warnings.
- **Single-process in-memory tracker:** `FlagTracker` stores open-incident state in memory per Flask worker; for multi-worker deployments, persist open state in SQLite/Redis.
- **Privacy by design:** No webcam video or raw images are saved to disk or the database—only numeric embeddings and event timestamps. Admins can erase a student's face embedding at any time.
