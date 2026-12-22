# Online Examination System with Face-Based Proctoring

This repository contains:

1. **Live Frontend Web App (Vercel-ready, root directory)** — `index.html`, `styles.css`, `app.js`
   - Deployed directly on Vercel (`https://face-based-exam-system.vercel.app`)
   - Interactive Spatial Glass 3D biometric face-mesh check-in, live webcam preview, timed MCQ exam, proctoring flag simulation & tab-switch detection, and proctor audit dashboard.
2. **Full Python + Flask + OpenCV + SQLite Backend (`online_exam_proctoring/`)**
   - Real **YuNet** (`cv2.FaceDetectorYN`) face detection & 5-point landmark head-pose tracking (`looking_sideways` / `down` / `up`)
   - Real **SFace** (`cv2.FaceRecognizerSF`) multi-pose averaged face verification with strict brightness, sharpness & face-size quality gates
   - Real **YOLOv8n** (`COCO class 67 = cell phone`) mobile phone detection
   - Browser tab-switch / window-blur distraction detection
   - Automatic exam termination at **4 flags** (`MAX_FLAGS_BEFORE_TERMINATE = 4`)
   - Role-based auth (`student` / `admin`), password hashing, CSRF protection, server-enforced timer, auto-save answers, automatic scoring, and admin flag review & face data deletion.

---

## Why Vercel Serves the Root Static App
Vercel serverless Python functions have strict bundle-size limits (`250 MB`) and read-only ephemeral disks, which cannot persist SQLite or run `opencv-python` + `torch` + `ultralytics` + ONNX/YOLO weights reliably.

- **For Vercel:** Serves `index.html`, `styles.css`, and `app.js` from the repository root (`vercel.json`).
- **For the full Flask + OpenCV backend:** Run locally or deploy `online_exam_proctoring/` to a persistent Python host (Render, Railway, or a VM).

---

## Run the Full Flask + OpenCV Backend Locally

```powershell
cd online_exam_proctoring

# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Download YuNet, SFace, and YOLOv8n model weights
python scripts/download_models.py

# 3. Seed demo accounts and 5 MCQ exams (25 questions)
python scripts/seed_db.py

# 4. Run Flask server
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

### Demo Credentials
- **Admin:** `admin@exam.local` / `Admin@123`
- **Student:** `student@exam.local` / `Student@123`

### Run Automated Tests
```powershell
cd online_exam_proctoring
python -m pytest -v
```
