"""Install the official Hand Landmarker model for offline use."""

import shutil
from pathlib import Path
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "hand_landmarker.task"
URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
       "hand_landmarker/float16/1/hand_landmarker.task")
PART = MODEL.with_suffix(".part")


def valid(path):
    try:
        with ZipFile(path) as model:
            return {"hand_detector.tflite", "hand_landmarks_detector.tflite"} <= set(model.namelist()) and (
                model.testzip() is None)
    except (OSError, BadZipFile, ValueError):
        return False


def main():
    if valid(MODEL):
        print("Hand Landmarker model is already installed.")
        return
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(URL, timeout=25) as response, PART.open("wb") as file:
            shutil.copyfileobj(response, file)
        if not valid(PART):
            raise ValueError("The downloaded model archive is invalid.")
        PART.replace(MODEL)
        print(f"Installed {MODEL.relative_to(ROOT)}")
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Model download failed: {exc}\nOfficial model URL: {URL}") from None
    finally:
        PART.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
