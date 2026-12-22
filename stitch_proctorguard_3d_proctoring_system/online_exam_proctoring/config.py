"""Central configuration for the Online Examination System.

All security settings, file paths, and face-proctoring thresholds live here
so the system is easy to tune and explain without hunting through code.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    # ------------------------------------------------------------------
    # Flask & Security
    # ------------------------------------------------------------------
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-change-this-secret-key-2026")
    DEBUG = False
    TESTING = False

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("FLASK_ENV") == "production"

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600  # 1 hour

    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB (allows multi-pose enrollment frames)

    # ------------------------------------------------------------------
    # Paths
    # ------------------------------------------------------------------
    DATA_DIR = BASE_DIR / "data"
    DATABASE_PATH = Path(
        os.environ.get("DATABASE_PATH", str(DATA_DIR / "exam_proctor.db"))
    )
    MODELS_DIR = BASE_DIR / "models"
    YUNET_MODEL_PATH = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
    SFACE_MODEL_PATH = MODELS_DIR / "face_recognition_sface_2021dec.onnx"
    PHONE_MODEL_PATH = MODELS_DIR / "yolov8n.pt"
    YOLO_CONFIG_DIR = DATA_DIR / "ultralytics"

    # ------------------------------------------------------------------
    # Face Proctoring Thresholds (single source of truth)
    # ------------------------------------------------------------------
    # Browser sends one webcam frame to Flask every N seconds.
    FRAME_INTERVAL_SECONDS = 2

    # Automatically stop & submit the exam once this many flags are logged.
    MAX_FLAGS_BEFORE_TERMINATE = 4

    # Flag "face_absent" if no face is detected for this many seconds or more.
    FACE_ABSENT_SECONDS = 5

    # Flag "multiple_faces" if this many or more faces appear in a frame.
    MULTIPLE_FACES_THRESHOLD = 2

    # Run SFace identity verification every N monitored frames.
    VERIFY_EVERY_N_FRAMES = 2

    # Flag "face_mismatch" after this many consecutive failed checks.
    MISMATCH_CONSECUTIVE_LIMIT = 3

    # Dual-threshold YuNet detection:
    # - Stricter (0.85) for clean enrollment & pre-exam verification
    # - More sensitive (0.55) during live monitoring so a 2nd person standing
    #   farther back in the room is reliably detected!
    YUNET_SCORE_THRESHOLD = 0.85
    YUNET_MONITOR_SCORE_THRESHOLD = 0.55
    YUNET_NMS_THRESHOLD = 0.30
    YUNET_TOP_K = 10

    # OpenCV SFace cosine similarity threshold (with multi-pose centroid).
    SFACE_COSINE_THRESHOLD = 0.42
    SFACE_MODEL_NAME = "sface_2021dec_multipose"

    # Strict face visibility / quality checks for registration & verification.
    # Rejects dark, blurry, tiny, or partially hidden faces.
    MIN_FACE_SIZE_PX = 90
    MIN_SHARPNESS_VAR = 55.0  # Laplacian variance; lower = blurry / obscured
    MIN_BRIGHTNESS = 60.0     # Mean grayscale 0–255; lower = too dark
    MAX_BRIGHTNESS = 225.0    # Higher = washed out / glare

    # Head pose ("looking_sideways" / away) thresholds using YuNet 5 landmarks.
    # yaw_ratio = (nose_x - eye_midpoint_x) / inter_eye_distance
    HEAD_YAW_THRESHOLD = 0.28
    # pitch_ratio = (nose_y - eye_mid_y) / (mouth_mid_y - eye_mid_y)
    HEAD_PITCH_DOWN_THRESHOLD = 0.68
    HEAD_PITCH_UP_THRESHOLD = 0.24
    LOOKING_SIDEWAYS_CONSECUTIVE = 1

    # Mobile phone detection (YOLOv8n COCO class 67 = "cell phone").
    # Runs every monitored frame at 480px with conf >= 0.25 for reliable recall.
    PHONE_DETECT_EVERY_N_FRAMES = 1
    PHONE_CONF_THRESHOLD = 0.25
    PHONE_IMAGE_SIZE = 480
    PHONE_COCO_CLASS_ID = 67

    # Resize incoming frames so CPU usage stays low on 4 GB RAM laptops.
    MAX_FRAME_WIDTH = 640

    # Grace buffer (seconds) when checking server-side exam deadline on submit.
    TIMER_GRACE_SECONDS = 3

    # Event types stored in proctor_events.
    PROCTOR_EVENT_TYPES = (
        "face_absent",
        "multiple_faces",
        "face_mismatch",
        "looking_sideways",
        "mobile_phone",
        "tab_switch",
        "camera_off",
    )


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = True
