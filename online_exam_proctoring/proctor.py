"""Face detection, multi-pose SFace verification, head-pose, phone detection & flag logic.

Models used (all CPU-only):
- YuNet (cv2.FaceDetectorYN): dual-threshold face detection + 5 facial landmarks
- SFace (cv2.FaceRecognizerSF): 128-D face embedding verification (averaged across poses)
- YOLOv8n (COCO class 67 = 'cell phone'): mobile phone detection every frame at 480px

Only numeric embeddings (float32 bytes) and event timestamps are stored—never video.
"""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from config import Config


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def decode_data_url_image(data_url: str) -> np.ndarray | None:
    """Decode a browser canvas data URL (JPEG/PNG) or base64 string into a BGR ndarray."""
    if not data_url:
        return None
    encoded = data_url.split(",", 1)[1] if "," in data_url else data_url
    try:
        raw = base64.b64decode(encoded)
    except Exception:
        return None
    return decode_image_bytes(raw)


def decode_image_bytes(raw: bytes) -> np.ndarray | None:
    """Decode uploaded image bytes safely and downscale to Config.MAX_FRAME_WIDTH."""
    if not raw:
        return None
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None
    return resize_frame(img, Config.MAX_FRAME_WIDTH)


def resize_frame(frame: np.ndarray, max_width: int = Config.MAX_FRAME_WIDTH) -> np.ndarray:
    """Shrink large webcam frames so detection stays fast on 4 GB RAM laptops."""
    h, w = frame.shape[:2]
    if w <= max_width:
        return frame
    scale = max_width / float(w)
    new_h = max(1, int(round(h * scale)))
    return cv2.resize(frame, (max_width, new_h), interpolation=cv2.INTER_AREA)


def serialize_embedding(embedding: np.ndarray) -> bytes:
    return np.asarray(embedding, dtype=np.float32).tobytes()


def deserialize_embedding(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32).reshape(1, -1)


def normalize_embedding(embedding: np.ndarray) -> np.ndarray:
    vec = np.asarray(embedding, dtype=np.float32).reshape(1, -1)
    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec = vec / norm
    return vec


def average_embeddings(embeddings: list[np.ndarray]) -> np.ndarray:
    """Average multiple pose embeddings and L2-normalize for stronger SFace accuracy."""
    if not embeddings:
        raise ValueError("Cannot average an empty list of embeddings.")
    normalized = [normalize_embedding(e) for e in embeddings]
    stacked = np.vstack(normalized)
    mean_vec = np.mean(stacked, axis=0, keepdims=True).astype(np.float32)
    return normalize_embedding(mean_vec)


def check_face_quality(frame: np.ndarray, face_row: np.ndarray) -> tuple[bool, str, dict[str, float]]:
    """Reject tiny, dark, overexposed, blurry, or partially cropped faces.

    Returns (ok, message, metrics_dict).
    """
    h, w = frame.shape[:2]
    fx, fy, fw, fh = [float(v) for v in face_row[:4]]
    score = float(face_row[14]) if len(face_row) >= 15 else 1.0

    if score < Config.YUNET_SCORE_THRESHOLD:
        return (
            False,
            f"Face is not clearly visible (confidence {score:.2f}). Face the camera in good lighting.",
            {"score": round(score, 2)},
        )

    if fw < Config.MIN_FACE_SIZE_PX or fh < Config.MIN_FACE_SIZE_PX:
        return (
            False,
            "Move closer to the camera so your face is clearly visible.",
            {"width": round(fw, 1), "height": round(fh, 1)},
        )

    # Ensure all 5 YuNet facial landmarks lie cleanly inside the frame bounds.
    if len(face_row) >= 14:
        margin = 4.0
        for idx in (4, 6, 8, 10, 12):
            lx = float(face_row[idx])
            ly = float(face_row[idx + 1])
            if lx < margin or lx > w - margin or ly < margin or ly > h - margin:
                return (
                    False,
                    "Center your entire face inside the frame (eyes, nose, and mouth must be visible).",
                    {"score": round(score, 2)},
                )

    x1 = max(0, int(fx))
    y1 = max(0, int(fy))
    x2 = min(w, int(fx + fw))
    y2 = min(h, int(fy + fh))
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return False, "Face crop was outside the camera frame. Center your face.", {}

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    brightness = float(np.mean(gray))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    metrics = {
        "score": round(score, 2),
        "brightness": round(brightness, 1),
        "sharpness": round(sharpness, 1),
    }

    if brightness < Config.MIN_BRIGHTNESS:
        return (
            False,
            f"Lighting is too dark (brightness {brightness:.0f}). Turn on a light facing you.",
            metrics,
        )
    if brightness > Config.MAX_BRIGHTNESS:
        return (
            False,
            f"Lighting is too bright / washed out (brightness {brightness:.0f}). Reduce glare.",
            metrics,
        )
    if sharpness < Config.MIN_SHARPNESS_VAR:
        return (
            False,
            f"Face is blurry or obscured (sharpness {sharpness:.0f}). Hold still and clear the lens.",
            metrics,
        )

    return True, "Good quality", metrics


def estimate_head_pose(
    face_row: np.ndarray,
    yaw_threshold: float = Config.HEAD_YAW_THRESHOLD,
    pitch_down_threshold: float = Config.HEAD_PITCH_DOWN_THRESHOLD,
    pitch_up_threshold: float = Config.HEAD_PITCH_UP_THRESHOLD,
) -> tuple[str, float, float]:
    """Estimate head direction ('center', 'left', 'right', 'down', 'up') from YuNet landmarks.

    YuNet row layout:
      [0:4]   = x, y, w, h
      [4:6]   = right_eye (x, y)
      [6:8]   = left_eye  (x, y)
      [8:10]  = nose_tip  (x, y)
      [10:12] = mouth_right (x, y)
      [12:14] = mouth_left  (x, y)
    """
    if face_row is None or len(face_row) < 10:
        return "center", 0.0, 0.5

    right_eye_x, right_eye_y = float(face_row[4]), float(face_row[5])
    left_eye_x, left_eye_y = float(face_row[6]), float(face_row[7])
    nose_x, nose_y = float(face_row[8]), float(face_row[9])

    eye_dist = abs(left_eye_x - right_eye_x)
    if eye_dist < 8.0:
        return "center", 0.0, 0.5

    eye_mid_x = (left_eye_x + right_eye_x) * 0.5
    eye_mid_y = (left_eye_y + right_eye_y) * 0.5
    yaw_ratio = (nose_x - eye_mid_x) / eye_dist

    pitch_ratio = 0.5
    if len(face_row) >= 14:
        mouth_mid_y = (float(face_row[11]) + float(face_row[13])) * 0.5
        eye_to_mouth = mouth_mid_y - eye_mid_y
        if eye_to_mouth > 10.0:
            pitch_ratio = (nose_y - eye_mid_y) / eye_to_mouth

    if yaw_ratio >= yaw_threshold:
        return "right", yaw_ratio, pitch_ratio
    if yaw_ratio <= -yaw_threshold:
        return "left", yaw_ratio, pitch_ratio
    if pitch_ratio >= pitch_down_threshold:
        return "down", yaw_ratio, pitch_ratio
    if pitch_ratio <= pitch_up_threshold:
        return "up", yaw_ratio, pitch_ratio
    return "center", yaw_ratio, pitch_ratio


def estimate_head_yaw(
    face_row: np.ndarray,
    yaw_threshold: float = Config.HEAD_YAW_THRESHOLD,
) -> tuple[str, float]:
    """Backward-compatible wrapper returning (direction, yaw_ratio)."""
    direction, yaw_ratio, _ = estimate_head_pose(face_row, yaw_threshold=yaw_threshold)
    return direction, yaw_ratio


class FaceEngine:
    """Lazy-loaded OpenCV YuNet + SFace wrapper plus YOLOv8n mobile phone detector."""

    def __init__(
        self,
        yunet_path: Path = Config.YUNET_MODEL_PATH,
        sface_path: Path = Config.SFACE_MODEL_PATH,
        phone_model_path: Path = Config.PHONE_MODEL_PATH,
    ) -> None:
        self.yunet_path = Path(yunet_path)
        self.sface_path = Path(sface_path)
        self.phone_model_path = Path(phone_model_path)
        self._detectors: dict[float, Any] = {}
        self._recognizer = None
        self._phone_model = None

    @property
    def models_available(self) -> bool:
        return (
            self.yunet_path.exists()
            and self.yunet_path.stat().st_size > 100_000
            and self.sface_path.exists()
            and self.sface_path.stat().st_size > 10_000_000
        )

    @property
    def phone_model_available(self) -> bool:
        return self.phone_model_path.exists() and self.phone_model_path.stat().st_size > 1_000_000

    def _get_detector(self, score_threshold: float):
        if not self.models_available:
            raise RuntimeError(
                "YuNet/SFace ONNX model files are missing. "
                "Run: python scripts/download_models.py"
            )
        key = round(float(score_threshold), 2)
        if key not in self._detectors:
            self._detectors[key] = cv2.FaceDetectorYN.create(
                str(self.yunet_path),
                "",
                (320, 240),
                score_threshold=key,
                nms_threshold=Config.YUNET_NMS_THRESHOLD,
                top_k=Config.YUNET_TOP_K,
            )
        return self._detectors[key]

    def _ensure_recognizer(self):
        if not self.models_available:
            raise RuntimeError(
                "YuNet/SFace ONNX model files are missing. "
                "Run: python scripts/download_models.py"
            )
        if self._recognizer is None:
            self._recognizer = cv2.FaceRecognizerSF.create(str(self.sface_path), "")
        return self._recognizer

    def _ensure_phone_model(self):
        if not self.phone_model_available:
            return None
        if self._phone_model is None:
            try:
                # Ensure Ultralytics writes config inside a writable project folder
                # instead of failing with PermissionError on restricted AppData paths.
                cfg_dir = Path(Config.YOLO_CONFIG_DIR)
                cfg_dir.mkdir(parents=True, exist_ok=True)
                os.environ["YOLO_CONFIG_DIR"] = str(cfg_dir)

                from ultralytics import YOLO

                self._phone_model = YOLO(str(self.phone_model_path))
                print(f"[proctor] Loaded YOLOv8n phone detector from {self.phone_model_path.name}")
            except Exception as exc:
                print(f"[proctor] Failed to load YOLOv8n phone detector: {exc}")
                return None
        return self._phone_model

    def detect_faces(
        self,
        frame: np.ndarray,
        score_threshold: float = Config.YUNET_MONITOR_SCORE_THRESHOLD,
    ) -> np.ndarray:
        """Return YuNet detection array sorted largest-face first."""
        detector = self._get_detector(score_threshold)
        frame = resize_frame(frame, Config.MAX_FRAME_WIDTH)
        h, w = frame.shape[:2]
        detector.setInputSize((w, h))
        _, faces = detector.detect(frame)
        if faces is None or len(faces) == 0:
            return np.empty((0, 15), dtype=np.float32)
        # Sort by bounding-box area descending so faces[0] is the primary student.
        areas = faces[:, 2] * faces[:, 3]
        order = np.argsort(-areas)
        return faces[order]

    def detect_mobile_phone(self, frame: np.ndarray) -> tuple[bool, float]:
        """Detect COCO class 67 ('cell phone'). Returns (found, max_confidence)."""
        model = self._ensure_phone_model()
        if model is None:
            return False, 0.0
        try:
            frame = resize_frame(frame, Config.MAX_FRAME_WIDTH)
            results = model.predict(
                source=frame,
                imgsz=Config.PHONE_IMAGE_SIZE,
                conf=Config.PHONE_CONF_THRESHOLD,
                classes=[Config.PHONE_COCO_CLASS_ID],
                verbose=False,
                device="cpu",
            )
            max_conf = 0.0
            for res in results:
                if res.boxes is not None and len(res.boxes) > 0:
                    confs = res.boxes.conf.cpu().numpy()
                    max_conf = max(max_conf, float(np.max(confs)))
            return max_conf >= Config.PHONE_CONF_THRESHOLD, max_conf
        except Exception as exc:
            print(f"[proctor] Phone detection error: {exc}")
            return False, 0.0

    def extract_embedding(self, frame: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        """Align the detected face and return an L2-normalized SFace embedding."""
        recognizer = self._ensure_recognizer()
        aligned = recognizer.alignCrop(frame, face_row)
        feature = recognizer.feature(aligned)
        return normalize_embedding(feature)

    def verify_similarity(self, ref_embedding: np.ndarray, live_embedding: np.ndarray) -> float:
        """Compute cosine similarity between two SFace embeddings."""
        recognizer = self._ensure_recognizer()
        ref = normalize_embedding(ref_embedding)
        live = normalize_embedding(live_embedding)
        return float(
            recognizer.match(ref, live, cv2.FaceRecognizerSF_FR_COSINE)
        )

    def analyze_single_face(self, frame: np.ndarray, check_quality: bool = True) -> dict[str, Any]:
        """Use sensitive multi-face check (0.55) + strict primary-face quality gate (0.85)."""
        frame = resize_frame(frame, Config.MAX_FRAME_WIDTH)
        faces = self.detect_faces(frame, score_threshold=Config.YUNET_MONITOR_SCORE_THRESHOLD)
        count = int(len(faces))
        if count == 0:
            return {
                "ok": False,
                "face_count": 0,
                "error": "No clear face detected. Position your face inside the frame with good lighting.",
            }
        if count >= Config.MULTIPLE_FACES_THRESHOLD:
            return {
                "ok": False,
                "face_count": count,
                "error": f"Detected {count} faces. Only the student should be visible in frame.",
            }
        if check_quality:
            q_ok, q_msg, metrics = check_face_quality(frame, faces[0])
            if not q_ok:
                return {"ok": False, "face_count": 1, "error": q_msg, "metrics": metrics}

        embedding = self.extract_embedding(frame, faces[0])
        yaw_dir, yaw_ratio, pitch_ratio = estimate_head_pose(faces[0])
        return {
            "ok": True,
            "face_count": 1,
            "embedding": embedding,
            "yaw_direction": yaw_dir,
            "yaw_ratio": yaw_ratio,
            "pitch_ratio": pitch_ratio,
        }


# Shared singleton instance so models load at most once per Flask process.
face_engine = FaceEngine()


# =====================================================================
# In-memory continuous-incident state tracker (one DB row per incident)
# =====================================================================
@dataclass
class AttemptMonitorState:
    frame_count: int = 0
    absent_since_ts: float | None = None
    consecutive_mismatches: int = 0
    consecutive_sideways: int = 0
    # Maps active event_type -> proctor_events.id row currently open in SQLite
    open_events: dict[str, int] = field(default_factory=dict)


class FlagTracker:
    """Pure, unit-testable state machine for proctoring incident deduplication.

    Logs ONE event row when a continuous condition crosses its threshold,
    and closes that event row (sets ended_at) when the condition clears.
    """

    def __init__(
        self,
        absent_seconds: float = Config.FACE_ABSENT_SECONDS,
        multiple_faces_threshold: int = Config.MULTIPLE_FACES_THRESHOLD,
        mismatch_limit: int = Config.MISMATCH_CONSECUTIVE_LIMIT,
        sideways_limit: int = Config.LOOKING_SIDEWAYS_CONSECUTIVE,
    ) -> None:
        self.absent_seconds = absent_seconds
        self.multiple_faces_threshold = multiple_faces_threshold
        self.mismatch_limit = mismatch_limit
        self.sideways_limit = sideways_limit
        self._states: dict[int, AttemptMonitorState] = {}

    def get_state(self, attempt_id: int) -> AttemptMonitorState:
        if attempt_id not in self._states:
            self._states[attempt_id] = AttemptMonitorState()
        return self._states[attempt_id]

    def clear_attempt(self, attempt_id: int) -> None:
        self._states.pop(attempt_id, None)

    def evaluate_frame(
        self,
        attempt_id: int,
        now_ts: float,
        face_count: int,
        matched: bool | None = None,
        similarity: float | None = None,
        yaw_direction: str = "center",
        phone_detected: bool | None = None,
        phone_conf: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Process one monitored frame and return DB actions ('open' or 'close')."""
        st = self.get_state(attempt_id)
        st.frame_count += 1
        actions: list[dict[str, Any]] = []

        # Frame arrived -> webcam is active again.
        if "camera_off" in st.open_events:
            actions.append({"action": "close", "event_type": "camera_off"})

        # --- Rule 1: face_absent (>= absent_seconds) ---
        if face_count == 0:
            if st.absent_since_ts is None:
                st.absent_since_ts = now_ts
            elif (now_ts - st.absent_since_ts) >= self.absent_seconds:
                if "face_absent" not in st.open_events:
                    elapsed = int(now_ts - st.absent_since_ts)
                    actions.append(
                        {
                            "action": "open",
                            "event_type": "face_absent",
                            "details": f"No face detected for {elapsed}s",
                        }
                    )
        else:
            st.absent_since_ts = None
            if "face_absent" in st.open_events:
                actions.append({"action": "close", "event_type": "face_absent"})

        # --- Rule 2: multiple_faces (>= threshold) ---
        if face_count >= self.multiple_faces_threshold:
            if "multiple_faces" not in st.open_events:
                actions.append(
                    {
                        "action": "open",
                        "event_type": "multiple_faces",
                        "details": f"Detected {face_count} faces in frame",
                    }
                )
        else:
            if "multiple_faces" in st.open_events:
                actions.append({"action": "close", "event_type": "multiple_faces"})

        # --- Rule 3: looking_sideways / looking away (distraction) ---
        if face_count == 1 and yaw_direction in ("left", "right", "down", "up"):
            st.consecutive_sideways += 1
            if (
                st.consecutive_sideways >= self.sideways_limit
                and "looking_sideways" not in st.open_events
            ):
                label = (
                    f"looking {yaw_direction}"
                    if yaw_direction in ("down", "up")
                    else f"looking sideways ({yaw_direction})"
                )
                actions.append(
                    {
                        "action": "open",
                        "event_type": "looking_sideways",
                        "details": f"Distraction: student {label}",
                    }
                )
        elif face_count >= 1:
            st.consecutive_sideways = 0
            if "looking_sideways" in st.open_events:
                actions.append({"action": "close", "event_type": "looking_sideways"})

        # --- Rule 4: face_mismatch (consecutive failed SFace checks) ---
        if face_count == 1 and matched is not None and yaw_direction == "center":
            if matched:
                st.consecutive_mismatches = 0
                if "face_mismatch" in st.open_events:
                    actions.append({"action": "close", "event_type": "face_mismatch"})
            else:
                st.consecutive_mismatches += 1
                if (
                    st.consecutive_mismatches >= self.mismatch_limit
                    and "face_mismatch" not in st.open_events
                ):
                    sim_text = f"{similarity:.2f}" if similarity is not None else "n/a"
                    actions.append(
                        {
                            "action": "open",
                            "event_type": "face_mismatch",
                            "details": (
                                f"Face mismatch {st.consecutive_mismatches}x in a row "
                                f"(similarity {sim_text})"
                            ),
                        }
                    )

        # --- Rule 5: mobile_phone (COCO class 67) ---
        if phone_detected is True:
            if "mobile_phone" not in st.open_events:
                actions.append(
                    {
                        "action": "open",
                        "event_type": "mobile_phone",
                        "details": f"Mobile phone detected in frame (conf {phone_conf:.2f})",
                    }
                )
        elif phone_detected is False:
            if "mobile_phone" in st.open_events:
                actions.append({"action": "close", "event_type": "mobile_phone"})

        return actions

    def evaluate_distraction(self, attempt_id: int, reason: str = "Switched tab or left exam window") -> list[dict[str, Any]]:
        st = self.get_state(attempt_id)
        if "tab_switch" in st.open_events:
            return []
        return [{"action": "open", "event_type": "tab_switch", "details": reason}]

    def evaluate_camera_off(
        self,
        attempt_id: int,
        reason: str = "Webcam stopped or permission revoked",
    ) -> list[dict[str, Any]]:
        st = self.get_state(attempt_id)
        if "camera_off" in st.open_events:
            return []
        return [{"action": "open", "event_type": "camera_off", "details": reason}]

    def apply_actions_to_db(self, db, attempt_id: int, actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Persist open/close actions in proctor_events and update in-memory open_events."""
        st = self.get_state(attempt_id)
        now = utc_now_iso()
        logged = []
        for act in actions:
            etype = act["event_type"]
            if act["action"] == "open":
                cur = db.execute(
                    """
                    INSERT INTO proctor_events (attempt_id, event_type, started_at, details)
                    VALUES (?, ?, ?, ?)
                    """,
                    (attempt_id, etype, now, act.get("details", "")),
                )
                st.open_events[etype] = cur.lastrowid
                logged.append(
                    {"event_type": etype, "started_at": now, "details": act.get("details", "")}
                )
            elif act["action"] == "close":
                event_id = st.open_events.pop(etype, None)
                if event_id is not None:
                    db.execute(
                        "UPDATE proctor_events SET ended_at = ? WHERE id = ?",
                        (now, event_id),
                    )
        if actions:
            db.commit()
        return logged


flag_tracker = FlagTracker()
