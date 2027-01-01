import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from .calibration import Homography
from .geometry import Geometry

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "models" / "hand_landmarker.task"
DEFAULT_CONFIG = ROOT / "config" / "starsea.json"
PALETTES = ("Starsea", "Aurora", "Nebula", "Rainbow")


@dataclass
class Effects:
    palette: str = "Starsea"
    radius: float = 85
    afterglow: float = 0.8
    diffusion: float = 0.42
    brightness: float = 0.95
    smoothing: float = 0.45

    def __post_init__(self):
        if self.palette not in PALETTES:
            raise ValueError("未知配色")
        for name, low, high in (("radius", 20, 220), ("afterglow", 0.1, 5),
                                ("diffusion", 0, 1), ("brightness", 0, 1), ("smoothing", 0, 1)):
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"参数超出范围：{name}")


@dataclass(frozen=True)
class CameraSettings:
    index: int | None = None
    backend: str = "DirectShow"
    width: int = 1280
    height: int = 720
    fps: int = 30
    rotation: int = 0
    mirror: bool = False

    def __post_init__(self):
        if self.index is not None and (type(self.index) is not int or not 0 <= self.index <= 99):
            raise ValueError("设备编号须为 0–99")
        if self.backend not in ("DirectShow", "Media Foundation", "系统默认"):
            raise ValueError("未知摄像头后端")
        if not (160 <= self.width <= 3840 and 120 <= self.height <= 2160 and 1 <= self.fps <= 120):
            raise ValueError("摄像头分辨率或帧率超出范围")
        if self.rotation not in (0, 90, 180, 270) or type(self.mirror) is not bool:
            raise ValueError("无效的摄像头旋转或镜像值")

    def signature(self, size):
        return (self.backend, self.index, self.rotation, self.mirror, *size)


@dataclass
class Calibration:
    image: list
    table: list
    camera_signature: list

    def transforms(self, geometry):
        if (len(self.camera_signature) != 6 or
                any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in self.image) or
                any(not geometry.contains(x, y) for x, y in self.table)):
            raise ValueError("校准点超出摄像头画面或桌面范围")
        return Homography(self.image, self.table), Homography(self.table, self.image)


@dataclass
class Settings:
    geometry: Geometry = field(default_factory=Geometry)
    effects: Effects = field(default_factory=Effects)
    camera: CameraSettings = field(default_factory=CameraSettings)
    calibration: Calibration | None = None

    @classmethod
    def load(cls, path):
        with Path(path).open(encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("不支持的配置版本")
        calibration = Calibration(**data["calibration"]) if data.get("calibration") else None
        geometry = Geometry(**data["geometry"])
        if calibration:
            calibration.transforms(geometry)
        return cls(geometry, Effects(**data["effects"]), CameraSettings(**data["camera"]), calibration)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps({"version": 1, **asdict(self)}, indent=2, ensure_ascii=False, allow_nan=False)
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
                temporary = Path(file.name)
                file.write(data + "\n")
            temporary.replace(path)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
