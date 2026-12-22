"""Download official OpenCV Zoo ONNX models (YuNet, SFace) and YOLOv8n for phone detection.

Verifies each downloaded file is a real binary model (not a Git LFS pointer or HTML error).

Usage (from inside online_exam_proctoring/):
    python scripts/download_models.py
"""

import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from config import Config

MODELS = [
    {
        "name": "YuNet Face Detector (2023mar)",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "dest": Config.YUNET_MODEL_PATH,
        "min_bytes": 150_000,  # ~230 KB
    },
    {
        "name": "SFace Face Recognizer (2021dec)",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "dest": Config.SFACE_MODEL_PATH,
        "min_bytes": 20_000_000,  # ~37 MB
    },
    {
        "name": "YOLOv8n Phone Detector (COCO class 67)",
        "url": "https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n.pt",
        "dest": Config.PHONE_MODEL_PATH,
        "min_bytes": 5_000_000,  # ~6.2 MB
    },
]


def is_valid_onnx(path: Path, min_bytes: int) -> tuple[bool, str]:
    """Check that path exists, is big enough, and is not a Git LFS pointer or HTML page."""
    if not path.exists():
        return False, "File does not exist."

    size = path.stat().st_size
    if size < min_bytes:
        head = path.read_bytes()[:200]
        if b"git-lfs.github.com/spec/v1" in head:
            return False, "File is a Git LFS pointer, not a real ONNX model."
        return False, f"File is too small ({size} bytes; expected >= {min_bytes})."

    head = path.read_bytes()[:256]
    if head.startswith(b"version https://git-lfs"):
        return False, "File is a Git LFS pointer, not a real ONNX model."
    if head.lstrip().lower().startswith((b"<!doctype", b"<html")):
        return False, "File looks like an HTML error page, not a model file."

    return True, f"Valid model ({size / (1024 * 1024):.2f} MB)"


def download_model(entry: dict) -> bool:
    dest: Path = entry["dest"]
    dest.parent.mkdir(parents=True, exist_ok=True)

    valid, msg = is_valid_onnx(dest, entry["min_bytes"])
    if valid:
        print(f"[ok]       {entry['name']} -> {dest.name} ({msg})")
        return True

    print(f"[download] {entry['name']} ...")
    tmp_path = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(
        entry["url"],
        headers={"User-Agent": "Mozilla/5.0 (OnlineExamProctoring ModelDownloader)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp_path, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        tmp_path.replace(dest)
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink()
        print(f"[error]    Failed to download {entry['name']}: {exc}")
        return False

    valid, msg = is_valid_onnx(dest, entry["min_bytes"])
    if not valid:
        print(f"[error]    Validation failed for {entry['name']}: {msg}")
        dest.unlink(missing_ok=True)
        return False

    print(f"[ok]       {entry['name']} -> {dest.name} ({msg})")
    return True


def main() -> int:
    all_ok = True
    for entry in MODELS:
        if not download_model(entry):
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
