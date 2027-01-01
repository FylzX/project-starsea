from collections import deque
from dataclasses import dataclass
from math import exp, hypot
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic

from .settings import MODEL

PALM_LANDMARKS = (1, 5, 9, 13, 17)
CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (17, 0),
)


def _backend(cv2, name):
    return {"DirectShow": cv2.CAP_DSHOW, "Media Foundation": cv2.CAP_MSMF,
            "系统默认": cv2.CAP_ANY}[name]


def discover(backend, stop):
    import cv2

    for index in range(8):
        if stop.is_set():
            break
        capture = cv2.VideoCapture(index, _backend(cv2, backend))
        try:
            if capture.isOpened():
                yield index
        finally:
            capture.release()


class HandDetector:
    def __init__(self):
        if not MODEL.is_file():
            raise FileNotFoundError("缺少模型，请运行 install.bat")
        import mediapipe as mp

        self.mp = mp
        self.timestamp = -1
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=MODEL.read_bytes()),
            running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
        )
        self.detector = mp.tasks.vision.HandLandmarker.create_from_options(options)

    def detect(self, rgb, timestamp):
        self.timestamp = max(self.timestamp + 1, int(timestamp * 1000))
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        result = self.detector.detect_for_video(image, self.timestamp)
        return tuple(tuple((p.x, p.y) for p in hand) for hand in result.hand_landmarks)

    def close(self):
        self.detector.close()


@dataclass
class Frame:
    timestamp: float
    size: tuple
    preview_size: tuple
    ppm: bytes
    hands: tuple
    capture_fps: float
    detector_fps: float
    warning: str = ""


def _rate(timestamps):
    if len(timestamps) < 2:
        return 0.0
    return (len(timestamps) - 1) / max(1e-6, timestamps[-1] - timestamps[0])


class Camera:
    def __init__(self, settings, undistort=None):
        self.settings = settings
        self.undistort = undistort
        self.stop = Event()
        self.worker = Thread(target=self._process, daemon=True)
        self.reader = Thread(target=self._capture, daemon=True)
        self.frames = Queue(maxsize=1)
        self.latest = None
        self.status = "正在启动摄像头"
        self.worker.start()
        self.reader.start()

    @property
    def alive(self):
        return self.reader.is_alive() or self.worker.is_alive()

    def _capture(self):
        try:
            import cv2

            consecutive_failures = 0
            while not self.stop.is_set():
                capture = cv2.VideoCapture(self.settings.index, _backend(cv2, self.settings.backend))
                times = deque(maxlen=30)
                try:
                    if capture.isOpened():
                        for key, value in ((cv2.CAP_PROP_FRAME_WIDTH, self.settings.width),
                                           (cv2.CAP_PROP_FRAME_HEIGHT, self.settings.height),
                                           (cv2.CAP_PROP_FPS, self.settings.fps)):
                            capture.set(key, value)
                        while not self.stop.is_set():
                            ok, image = capture.read()
                            if not ok:
                                break
                            timestamp = monotonic()
                            consecutive_failures = 0
                            times.append(timestamp)
                            self.status = "摄像头已连接"
                            if self.frames.full():
                                try:
                                    self.frames.get_nowait()
                                except Empty:
                                    pass
                            try:
                                self.frames.put_nowait((image, timestamp, _rate(times)))
                            except Full:
                                pass
                finally:
                    capture.release()
                consecutive_failures += 1
                self.status = "等待摄像头信号，正在重连"
                self.stop.wait(min(consecutive_failures, 5))
        except Exception as exc:
            self.status = f"采集失败：{exc}"
            self.stop.set()

    def _process(self):
        detector = None
        warning = ""
        try:
            import cv2

            try:
                detector = HandDetector()
            except Exception as exc:
                warning = f"手部追踪不可用：{exc}"
            times = deque(maxlen=30)
            while not self.stop.is_set():
                try:
                    image, timestamp, fps = self.frames.get(timeout=0.2)
                except Empty:
                    continue
                if self.undistort:
                    image = self.undistort(image)
                rotations = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
                             270: cv2.ROTATE_90_COUNTERCLOCKWISE}
                if self.settings.rotation:
                    image = cv2.rotate(image, rotations[self.settings.rotation])
                if self.settings.mirror:
                    image = cv2.flip(image, 1)
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                height, width = rgb.shape[:2]
                # Keep preview space and model space normalized to the same oriented frame.
                ratio = min(1, 720 / max(width, height))
                small_width, small_height = max(1, round(width * ratio)), max(1, round(height * ratio))
                small = cv2.resize(rgb, (small_width, small_height), interpolation=cv2.INTER_AREA)
                hands = ()
                if detector:
                    try:
                        if times and timestamp - times[-1] > 0.5:
                            times.clear()
                        hands = detector.detect(small, timestamp)
                        times.append(timestamp)
                    except Exception as exc:
                        warning = f"手部识别失败：{exc}"
                        detector.close()
                        detector = None
                        times.clear()
                ratio = min(1, 330 / width, 215 / height)
                preview_width, preview_height = max(1, round(width * ratio)), max(1, round(height * ratio))
                preview = cv2.resize(rgb, (preview_width, preview_height), interpolation=cv2.INTER_AREA)
                ppm = f"P6\n{preview_width} {preview_height}\n255\n".encode() + preview.tobytes()
                self.latest = Frame(timestamp, (width, height), (preview_width, preview_height),
                                    ppm, hands, fps, _rate(times), warning)
        except Exception as exc:
            if not self.stop.is_set():
                self.status = f"处理失败：{exc}"
                self.stop.set()
        finally:
            if detector:
                detector.close()


def palm_anchors(hand):
    wrist_x, wrist_y = hand[0]
    index_x, index_y = hand[5]
    pinky_x, pinky_y = hand[17]
    dx = 0.23 * (index_x - pinky_x)
    dy = 0.23 * (index_y - pinky_y)
    return ((wrist_x - dx, wrist_y - dy), (wrist_x + dx, wrist_y + dy),
            *(hand[index] for index in PALM_LANDMARKS))


def palm_outline(points):
    ordered = sorted(set(points))
    if len(ordered) < 3:
        return ()

    def half_hull(vertices):
        hull = []
        for x, y in vertices:
            while len(hull) >= 2:
                (ax, ay), (bx, by) = hull[-2:]
                if (bx - ax) * (y - ay) > (by - ay) * (x - ax):
                    break
                hull.pop()
            hull.append((x, y))
        return hull[:-1]

    return tuple(half_hull(ordered) + half_hull(reversed(ordered)))


class PalmTracker:
    def __init__(self):
        self.tracks = {}
        self.history = {}
        self.next_id = 0

    def update(self, hands, now, transform, smoothing):
        self.tracks = {key: track for key, track in self.tracks.items() if now - track[0] < 0.25}
        self.history = {key: path for key, path in self.history.items() if now - path[-1][0] < 3}
        pairs = sorted((hypot(hand[0][0] - wrist[0], hand[0][1] - wrist[1]), i, key)
                       for i, hand in enumerate(hands) for key, (_, wrist, _) in self.tracks.items())
        assigned, used = {}, set()
        for distance, i, key in pairs:
            if distance < 0.18 and i not in assigned and key not in used:
                assigned[i] = key
                used.add(key)
        result = {}
        for i, hand in enumerate(hands):
            key = assigned.get(i)
            if key is None:
                key = self.next_id
                self.next_id += 1
            projected = tuple(transform.map(*point) for point in palm_anchors(hand))
            if any(point is None for point in projected):
                continue
            last, _, previous = self.tracks.get(key, (now, hand[0], projected))
            alpha = 1.0 if smoothing == 0 else 1 - exp(-(now - last) / (0.18 * smoothing))
            points = tuple((ax + alpha * (bx - ax), ay + alpha * (by - ay))
                           for (ax, ay), (bx, by) in zip(previous, projected))
            outline = palm_outline(points)
            self.tracks[key] = (now, hand[0], points)
            if len(outline) >= 3:
                result[key] = outline
                x, y = (sum(axis) / len(outline) for axis in zip(*outline))
                self.history.setdefault(key, deque(maxlen=180)).append((now, x, y))
        return result
