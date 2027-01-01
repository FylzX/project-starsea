import tkinter as tk
from math import hypot
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic
from tkinter import filedialog, messagebox, ttk

from .camera import CONNECTIONS, Camera, PalmTracker, discover
from .geometry import Geometry, Grid
from .lighting import Lighting, VirtualLedOutput
from .settings import Calibration, CameraSettings, DEFAULT_CONFIG, PALETTES, Settings

BG = "#0c111d"
PANEL = "#141d2c"
STAGE = "#080e19"
TEXT = "#e0ecf0"
MUTED = "#9faec3"
MINT = "#89e7cc"
LILAC = "#c0a7f7"
UNLIT = "#142436"


class Fields(tk.Toplevel):
    def __init__(self, parent, title, fields, submit, note=""):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=BG, padx=20, pady=16)
        self.values = {}
        offset = int(bool(note))
        if note:
            ttk.Label(self, text=note, wraplength=470).grid(row=0, columnspan=2, pady=(0, 10))
        for row, (key, label, value, options) in enumerate(fields, offset):
            ttk.Label(self, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=4)
            var = tk.StringVar(self, value=value)
            self.values[key] = var
            if options:
                widget = ttk.Combobox(self, textvariable=var, values=options, state="readonly", width=23)
            else:
                widget = ttk.Entry(self, textvariable=var, width=26)
            widget.grid(row=row, column=1, sticky="ew", pady=4)
        ttk.Button(self, text="应用", command=lambda: self.apply(submit)).grid(
            row=len(fields) + offset, column=1, sticky="e", pady=(10, 0))
        self.bind("<Return>", lambda _event: self.apply(submit))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()
        self.focus_set()

    def apply(self, submit):
        try:
            submit({key: var.get() for key, var in self.values.items()})
        except (TypeError, ValueError) as exc:
            messagebox.showerror("参数有误", str(exc), parent=self)
        else:
            self.destroy()


class Desktop(tk.Canvas):
    def __init__(self, parent, grid):
        super().__init__(parent, bg=STAGE, highlightthickness=0)
        self.grid_model = grid
        self.scale, self.x0, self.y0 = 1, 0, 0
        self.ids = False
        self.items = []
        self.last_colors = []
        self.pins = {}
        self.references = []
        self.bind("<Configure>", lambda _event: self.build())

    def screen(self, x, y):
        return self.x0 + x * self.scale, self.y0 + y * self.scale

    def physical(self, x, y):
        return (x - self.x0) / self.scale, (y - self.y0) / self.scale

    def build(self):
        self.delete("all")
        geometry = self.grid_model.geometry
        width, height = self.winfo_width(), self.winfo_height()
        self.scale = max(0.001, min((width - 56) / geometry.width, (height - 56) / geometry.left_depth))
        self.x0 = (width - geometry.width * self.scale) / 2
        self.y0 = (height - geometry.left_depth * self.scale) / 2
        self.create_polygon([self.screen(x, y) for x, y in geometry.outline()],
                            fill="#101a29", outline="#3b6473", width=2)
        self.items = []
        self.last_colors = []
        for cell in self.grid_model.cells:
            coords = [self.screen(cell.x + (x - cell.x) * 0.91, cell.y + (y - cell.y) * 0.91)
                      for x, y in cell.vertices]
            self.items.append(self.create_polygon(coords, fill=UNLIT))
            self.last_colors.append((0, 0, 0))
            if self.ids and self.scale * geometry.pitch >= 8:
                self.create_text(*self.screen(cell.x, cell.y), text=cell.id,
                                 fill=MUTED, font=("Consolas", 7))
        for x, y in self.pins.values():
            u, v = self.screen(x, y)
            self.create_oval(u - 4, v - 4, u + 4, v + 4, outline=LILAC, tags="markers")
        for index, (x, y) in enumerate(self.references, 1):
            u, v = self.screen(x, y)
            self.create_oval(u - 9, v - 9, u + 9, v + 9, fill=MINT, tags="markers")
            self.create_text(u, v, text=index, fill=STAGE, tags="markers")

    def draw(self, frame):
        for index, (item, rgb) in enumerate(zip(self.items, frame)):
            if self.last_colors[index] != rgb:
                self.last_colors[index] = rgb
                color = "#%02x%02x%02x" % tuple(max(a, b) for a, b in zip((20, 36, 54), rgb))
                self.itemconfigure(item, fill=color)


class App:
    def __init__(self, root):
        self.root = root
        root.title("Project Starsea · 星海")
        root.geometry("1260x800")
        root.minsize(990, 680)
        root.configure(bg=BG)
        self.style()
        self.settings = Settings()
        self.startup_error = ""
        if DEFAULT_CONFIG.is_file():
            try:
                self.settings = Settings.load(DEFAULT_CONFIG)
                Grid(self.settings.geometry)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self.settings = Settings()
                self.startup_error = f"配置加载失败，已使用默认值：{exc}"
        self.mode = tk.StringVar(value="鼠标")
        self.device = tk.StringVar()
        self.message = tk.StringVar(value=self.startup_error or "移动鼠标点亮桌面，右键固定或取消一个光点。")
        self.camera_status = tk.StringVar(value="摄像头未连接")
        self.metrics = tk.StringVar(value="手 0  ·  采集 —  ·  识别 —")
        self.show_landmarks = tk.BooleanVar(value=True)
        self.show_outline = tk.BooleanVar(value=True)
        self.show_ids = tk.BooleanVar(value=False)
        self.scanning = False
        self.scan_stop = Event()
        self.scan_events = Queue()
        self.camera = None
        self.frame = None
        self.photo = None
        self.photo_rect = None
        self.tracker = PalmTracker()
        self.hand_palms = {}
        self.mouse = None
        self.pin_number = 0
        self.calibration_clicks = None
        self.calibration_table = None
        self.calibration_signature = None
        self.transforms = None
        self.full = False
        self.build()
        self.refresh_settings()
        root.bind("<F11>", lambda _event: self.fullscreen())
        root.bind("<Escape>", self.escape)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(16, self.tick)

    def style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, font=("Microsoft YaHei UI", 10))
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("Panel.TLabel", background=PANEL)
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 21, "bold"), foreground=MINT)
        style.configure("Section.TLabel", background=PANEL, font=("Microsoft YaHei UI", 11, "bold"))
        style.configure("TButton", background="#26364a", bordercolor="#334a60", padding=(8, 4))
        style.configure("TCheckbutton", background=PANEL, indicatorbackground="#23344a")
        style.configure("TRadiobutton", background=BG, indicatorbackground="#23344a")
        style.configure("TScale", background=PANEL, troughcolor=STAGE)
        style.configure("TCombobox", fieldbackground="#23344a", foreground=TEXT, arrowcolor=MINT)
        style.map("TCombobox", fieldbackground=[("readonly", "#23344a")],
                  foreground=[("readonly", TEXT)])
        style.configure("TEntry", fieldbackground="#23344a", foreground=TEXT, insertcolor=TEXT)
        style.map("TButton", background=[("active", "#374f63")], foreground=[("disabled", "#7c899c")])
        self.root.option_add("*TCombobox*Listbox.background", "#23344a")
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)

    def build(self):
        self.header = ttk.Frame(self.root, padding=(18, 10))
        self.header.pack(fill="x")
        ttk.Label(self.header, text="星海  /  Project Starsea", style="Title.TLabel").pack(side="left")
        ttk.Button(self.header, text="全屏  F11", command=self.fullscreen).pack(side="right")
        for mode in ("摄像头", "鼠标"):
            ttk.Radiobutton(self.header, text=mode, value=mode, variable=self.mode,
                            command=self.switch_mode).pack(side="right", padx=7)
        self.footer = ttk.Label(self.root, textvariable=self.message, padding=(18, 8), anchor="w")
        self.footer.pack(side="bottom", fill="x")
        self.body = ttk.Frame(self.root, padding=(16, 0, 16, 0))
        self.body.pack(expand=True, fill="both")
        self.sidebar_shell = ttk.Frame(self.body, style="Panel.TFrame")
        self.sidebar_shell.pack(side="right", fill="y", padx=(12, 0))
        self.side_scroll = tk.Canvas(self.sidebar_shell, width=354, bg=PANEL, highlightthickness=0,
                                     yscrollincrement=18)
        scrollbar = ttk.Scrollbar(self.sidebar_shell, orient="vertical", command=self.side_scroll.yview)
        self.side_scroll.configure(yscrollcommand=scrollbar.set)
        self.side_scroll.pack(side="left", fill="y")
        scrollbar.pack(side="right", fill="y")
        self.sidebar = ttk.Frame(self.side_scroll, style="Panel.TFrame", padding=11)
        self.side_scroll.create_window(0, 0, window=self.sidebar, anchor="nw", width=354)
        self.sidebar.bind("<Configure>",
                          lambda _event: self.side_scroll.configure(scrollregion=self.side_scroll.bbox("all")))
        self.root.bind("<MouseWheel>", self.scroll_sidebar)
        self.stage = Desktop(self.body, Grid(self.settings.geometry))
        self.stage.pack(side="left", expand=True, fill="both")
        self.stage.bind("<Motion>", self.motion)
        self.stage.bind("<Leave>", lambda _event: setattr(self, "mouse", None))
        self.stage.bind("<Button-3>", self.pin)
        self.stage.bind("<Button-1>", self.calibrate_table_click)
        self.output = VirtualLedOutput(self.stage.draw)
        self.lighting = Lighting(self.stage.grid_model, self.settings.effects)

        self.section("摄像头")
        self.preview = tk.Canvas(self.sidebar, width=330, height=215, bg=STAGE, highlightthickness=0)
        self.preview.pack(fill="x", pady=(4, 4))
        self.preview.bind("<Button-1>", self.calibrate_image_click)
        self.preview.bind("<Configure>", lambda _event: self.draw_preview())
        ttk.Label(self.sidebar, textvariable=self.camera_status, style="Muted.TLabel",
                  wraplength=330).pack(anchor="w")
        ttk.Label(self.sidebar, textvariable=self.metrics, style="Panel.TLabel").pack(anchor="w")
        row = self.row()
        self.devices = ttk.Combobox(row, textvariable=self.device, width=7)
        self.devices.pack(side="left")
        self.scan_button = self.button(row, "枚举", self.scan)
        self.connect_button = self.button(row, "连接", self.connect)
        self.button(row, "设置", self.camera_settings)
        row = self.row()
        ttk.Checkbutton(row, text="关键点", variable=self.show_landmarks,
                        command=self.draw_preview).pack(side="left")
        ttk.Checkbutton(row, text="桌面轮廓", variable=self.show_outline,
                        command=self.draw_preview).pack(side="left")
        self.button(row, "四点校准", self.start_calibration)

        self.section("灯光")
        row = self.row()
        self.palette = tk.StringVar()
        combo = ttk.Combobox(row, values=PALETTES, state="readonly", textvariable=self.palette, width=12)
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", lambda _event: setattr(self.settings.effects, "palette", self.palette.get()))
        self.button(row, "清除光点", self.clear_pins)
        self.sliders = {}
        for key, label, low, high, suffix in (
            ("radius", "半径", 20, 220, "mm"), ("afterglow", "余辉", 0.1, 5, "s"),
            ("diffusion", "扩散", 0, 1, "%"), ("brightness", "亮度", 0, 1, "%"),
            ("smoothing", "平滑", 0, 1, "%"),
        ):
            row = self.row()
            ttk.Label(row, text=label, style="Panel.TLabel", width=6).pack(side="left")
            value = ttk.Label(row, style="Muted.TLabel", width=8, anchor="e")
            value.pack(side="right")
            scale = ttk.Scale(row, from_=low, to=high,
                              command=lambda value, k=key: self.set_effect(k, float(value)))
            scale.pack(side="left", expand=True, fill="x")
            self.sliders[key] = (scale, value, suffix)

        self.section("桌面与配置")
        row = self.row()
        self.button(row, "几何尺寸", self.geometry_settings)
        ttk.Checkbutton(row, text="单元编号", variable=self.show_ids, command=self.toggle_ids).pack(side="left")
        row = self.row()
        self.button(row, "保存", self.save)
        self.button(row, "载入", self.load)
        self.button(row, "默认值", self.restore_defaults)

    def section(self, text):
        ttk.Label(self.sidebar, text=text, style="Section.TLabel").pack(anchor="w", pady=(7, 0))

    def row(self):
        row = ttk.Frame(self.sidebar, style="Panel.TFrame")
        row.pack(fill="x", pady=2)
        return row

    @staticmethod
    def button(row, text, callback):
        button = ttk.Button(row, text=text, command=callback)
        button.pack(side="left", padx=(0, 5))
        return button

    def scroll_sidebar(self, event):
        if str(event.widget).startswith(str(self.side_scroll)) and not isinstance(event.widget, ttk.Combobox):
            self.side_scroll.yview_scroll(-int(event.delta / 120) * 3, "units")

    def set_effect(self, key, value):
        setattr(self.settings.effects, key, value)
        if key in self.sliders:
            _scale, label, suffix = self.sliders[key]
            text = {"%": f"{value:.0%}", "mm": f"{value:.0f} mm", "s": f"{value:.2f} s"}[suffix]
            label.configure(text=text)

    def refresh_settings(self):
        index = self.settings.camera.index
        self.device.set("" if index is None else str(index))
        self.palette.set(self.settings.effects.palette)
        for key, (scale, _label, _suffix) in self.sliders.items():
            value = getattr(self.settings.effects, key)
            scale.set(value)
            self.set_effect(key, value)
        self.transforms = (self.settings.calibration.transforms(self.settings.geometry)
                           if self.settings.calibration else None)
        self.stage.build()
        self.draw_preview()

    def switch_mode(self):
        self.mouse = None
        if self.mode.get() == "鼠标":
            self.cancel_calibration()
            self.message.set("移动鼠标点亮桌面，右键固定或取消一个光点。")
        else:
            self.message.set("连接摄像头并完成四点校准后，手掌悬停即可点亮覆盖区域。")

    def motion(self, event):
        self.mouse = self.stage.physical(event.x, event.y)

    def pin(self, event):
        if self.mode.get() != "鼠标" or self.calibration_clicks is not None:
            return
        point = self.stage.physical(event.x, event.y)
        if not self.settings.geometry.contains(*point):
            return
        for key, old in self.stage.pins.items():
            if hypot(point[0] - old[0], point[1] - old[1]) < self.settings.geometry.pitch:
                del self.stage.pins[key]
                break
        else:
            self.pin_number += 1
            self.stage.pins[self.pin_number] = point
        self.stage.build()

    def clear_pins(self):
        self.stage.pins.clear()
        self.stage.build()

    def toggle_ids(self):
        self.stage.ids = self.show_ids.get()
        self.stage.build()

    def fullscreen(self):
        if self.calibration_clicks is not None:
            self.cancel_calibration()
        self.full = not self.full
        self.root.attributes("-fullscreen", self.full)
        if self.full:
            for widget in (self.header, self.footer, self.sidebar_shell):
                widget.pack_forget()
        else:
            self.header.pack(before=self.body, fill="x")
            self.footer.pack(before=self.body, side="bottom", fill="x")
            self.sidebar_shell.pack(before=self.stage, side="right", fill="y", padx=(12, 0))

    def escape(self, _event):
        if self.calibration_clicks is not None:
            self.cancel_calibration()
        elif self.full:
            self.fullscreen()

    def scan(self):
        if self.scanning or (self.camera and self.camera.alive):
            self.message.set("请先断开摄像头，再枚举设备。")
            return
        backend = self.settings.camera.backend
        self.scanning = True
        self.devices.configure(values=())
        self.camera_status.set(f"正在枚举 {backend} 设备 0–7")
        self.scan_button.state(["disabled"])
        self.connect_button.state(["disabled"])

        def scan_devices():
            try:
                self.scan_events.put((tuple(discover(backend, self.scan_stop)), None))
            except Exception as exc:
                self.scan_events.put(((), str(exc)))

        Thread(target=scan_devices, daemon=True).start()

    def read_scan(self):
        try:
            indices, error = self.scan_events.get_nowait()
        except Empty:
            return
        self.scanning = False
        self.scan_button.state(["!disabled"])
        self.connect_button.state(["!disabled"])
        self.devices.configure(values=indices)
        if indices and self.device.get() not in {str(index) for index in indices}:
            self.device.set(str(indices[0]))
        if error:
            self.camera_status.set(f"枚举失败：{error}")
        elif indices:
            self.camera_status.set("请选择设备编号，连接后用预览确认来源。")
        else:
            self.camera_status.set("未发现设备。可换后端，或手动输入设备编号。")

    def connect(self):
        if self.camera and self.camera.alive:
            self.disconnect()
            return
        try:
            index = int(self.device.get())
            old = self.settings.camera
            self.settings.camera = CameraSettings(**{**vars(old), "index": index})
        except ValueError:
            self.message.set("请先枚举并选择摄像头，或手动输入 0–99 的设备编号。")
            return
        self.camera = Camera(self.settings.camera)
        self.connect_button.configure(text="断开")
        self.scan_button.state(["disabled"])
        self.mode.set("摄像头")
        self.switch_mode()

    def disconnect(self):
        if self.camera:
            self.camera.stop.set()
        self.drop_frame()
        self.cancel_calibration()
        self.connect_button.configure(text="连接")
        if self.camera and self.camera.alive:
            self.connect_button.state(["disabled"])
        self.camera_status.set("摄像头已断开")

    def drop_frame(self):
        if self.frame:
            self.frame = None
            self.draw_preview()
        self.hand_palms = {}
        self.tracker = PalmTracker()
        self.metrics.set("手 0  ·  采集 —  ·  识别 —")

    def poll_camera(self, now):
        if not self.camera:
            return
        camera = self.camera
        if camera.stop.is_set():
            self.drop_frame()
            self.cancel_calibration()
            if not camera.alive:
                self.camera = None
                if "失败" in camera.status:
                    self.camera_status.set(camera.status)
                self.scan_button.state(["!disabled"])
                self.connect_button.state(["!disabled"])
                self.connect_button.configure(text="连接")
            return
        frame = camera.latest
        if frame is None or now - frame.timestamp > 0.6:
            self.drop_frame()
            if self.calibration_clicks is not None:
                self.cancel_calibration()
                self.message.set("摄像头画面已中断，恢复后可继续使用已完成的校准，或重新校准。")
            self.camera_status.set(camera.status if "已连接" not in camera.status else "等待新画面")
            return
        if frame is self.frame:
            return
        self.frame = frame
        signature = camera.settings.signature(frame.size)
        if self.calibration_clicks is not None and signature != self.calibration_signature:
            self.cancel_calibration()
            self.message.set("摄像头画面尺寸或方向有变，请重新校准。")
        matching = self.calibrated()
        warning = frame.warning or (" · 未校准" if not matching else " · 已校准")
        self.camera_status.set(f"{frame.size[0]} × {frame.size[1]}   {warning}")
        self.metrics.set(f"手 {len(frame.hands)}  ·  采集 {frame.capture_fps:.1f}  ·  识别 {frame.detector_fps:.1f} FPS")
        if matching and self.calibration_clicks is None:
            self.hand_palms = self.tracker.update(frame.hands, frame.timestamp, self.transforms[0],
                                                   self.settings.effects.smoothing)
        else:
            self.hand_palms = {}
        self.draw_preview()

    def calibrated(self):
        calibration = self.settings.calibration
        return (self.frame and self.camera and self.transforms and calibration and
                tuple(calibration.camera_signature) == self.camera.settings.signature(self.frame.size))

    def draw_preview(self):
        canvas = self.preview
        canvas.delete("all")
        self.photo_rect = None
        if not self.frame:
            canvas.create_text(canvas.winfo_width() / 2, canvas.winfo_height() / 2,
                               text="摄像头预览", fill=MUTED)
            return
        self.photo = tk.PhotoImage(data=self.frame.ppm, format="PPM")
        width, height = self.frame.preview_size
        left = (canvas.winfo_width() - width) / 2
        top = (canvas.winfo_height() - height) / 2
        self.photo_rect = (left, top, width, height)
        canvas.create_image(left, top, image=self.photo, anchor="nw")

        def screen(point):
            return left + width * point[0], top + height * point[1]

        if self.show_outline.get() and self.calibrated():
            projected = [self.transforms[1].map(*point) for point in self.settings.geometry.outline()]
            if all(projected):
                coords = [screen(point) for point in projected]
                canvas.create_line([coordinate for point in (*coords, coords[0]) for coordinate in point],
                                   fill=LILAC, width=2)
        if self.show_landmarks.get():
            for hand in self.frame.hands:
                for i, j in CONNECTIONS:
                    canvas.create_line(*screen(hand[i]), *screen(hand[j]), fill=MINT, width=2)
                for point in hand:
                    x, y = screen(point)
                    canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=LILAC, outline="")
        for index, point in enumerate(self.calibration_clicks or (), 1):
            x, y = screen(point)
            canvas.create_oval(x - 8, y - 8, x + 8, y + 8, fill=MINT, outline="")
            canvas.create_text(x, y, text=index, fill=STAGE)

    def start_calibration(self):
        if not self.frame or not self.camera or monotonic() - self.frame.timestamp > 0.6:
            self.message.set("校准前请先连接摄像头并确认画面可用。")
            return
        if self.calibration_clicks is not None:
            self.cancel_calibration()
            return
        preset = messagebox.askyesnocancel(
            "四点校准", "使用主桌面的四个预设角点？\n\n选择“是”使用预设。\n选择“否”在模拟桌面上自选四个对应点。",
            parent=self.root)
        if preset is None or not self.frame:
            return
        self.mode.set("摄像头")
        self.switch_mode()
        self.calibration_clicks = []
        self.calibration_table = self.settings.geometry.reference_points() if preset else []
        self.calibration_signature = self.camera.settings.signature(self.frame.size)
        self.stage.references = self.calibration_table
        self.stage.build()
        self.calibration_prompt()

    def calibration_prompt(self):
        if len(self.calibration_table) < 4:
            self.message.set(f"在模拟桌面依次标记四个角点，当前第 {len(self.calibration_table) + 1} 点 · Esc 取消")
        else:
            self.message.set(f"在摄像头预览中选择与桌面标记对应的第 {len(self.calibration_clicks) + 1} 点 · Esc 取消")

    def calibrate_table_click(self, event):
        if self.calibration_clicks is None or len(self.calibration_table) >= 4:
            return
        point = self.stage.physical(event.x, event.y)
        if self.settings.geometry.contains(*point):
            self.calibration_table.append(point)
            self.stage.build()
            self.calibration_prompt()

    def calibrate_image_click(self, event):
        if self.calibration_clicks is None or len(self.calibration_table) != 4 or not self.photo_rect:
            return
        left, top, width, height = self.photo_rect
        x, y = (event.x - left) / width, (event.y - top) / height
        if not (0 <= x <= 1 and 0 <= y <= 1):
            return
        self.calibration_clicks.append((x, y))
        if len(self.calibration_clicks) == 4:
            calibration = Calibration(list(self.calibration_clicks), list(self.calibration_table),
                                      list(self.calibration_signature))
            try:
                self.transforms = calibration.transforms(self.settings.geometry)
                self.settings.calibration = calibration
                self.tracker = PalmTracker()
                self.mode.set("摄像头")
                self.cancel_calibration()
                self.message.set("校准完成。使用「保存」保留校准。")
            except ValueError as exc:
                self.cancel_calibration()
                messagebox.showerror("校准失败", str(exc), parent=self.root)
        else:
            self.calibration_prompt()
            self.draw_preview()

    def cancel_calibration(self):
        if self.calibration_clicks is not None:
            self.stage.references = []
            self.calibration_clicks = None
            self.calibration_table = None
            self.calibration_signature = None
            self.stage.build()
            self.draw_preview()
            self.message.set("已退出校准。")

    def camera_settings(self):
        if self.scanning:
            return
        camera = self.settings.camera
        fields = [
            ("backend", "摄像头后端", camera.backend, ("DirectShow", "Media Foundation", "系统默认")),
            ("width", "宽度（像素）", camera.width, ()), ("height", "高度（像素）", camera.height, ()),
            ("fps", "目标 FPS", camera.fps, ()), ("rotation", "顺时针旋转", camera.rotation, (0, 90, 180, 270)),
            ("mirror", "水平镜像", "开启" if camera.mirror else "关闭", ("关闭", "开启")),
        ]

        def submit(values):
            index = camera.index if values["backend"] == camera.backend else None
            new = CameraSettings(index=index, backend=values["backend"],
                                 mirror=values["mirror"] == "开启",
                                 **{key: int(values[key]) for key in ("width", "height", "fps", "rotation")})
            if new != camera:
                self.disconnect()
                self.settings.camera = new
                self.devices.configure(values=())
                if new.backend != camera.backend:
                    self.device.set("")
                self.message.set("摄像头设置已更新。请重新连接，并核对画面上的桌面轮廓。")

        Fields(self.root, "摄像头设置", fields, submit, "实际分辨率和帧率由设备决定，连接后可在预览下方查看。")

    def geometry_settings(self):
        geometry = self.settings.geometry
        labels = {"width": "A · 总宽度", "main_depth": "B · 主桌面深度", "right_edge": "C · 右侧前边缘",
                  "left_depth": "D · 左侧总深度", "left_end": "E · 左侧末端宽度", "pitch": "六边形对边距"}
        fields = [(key, label, getattr(geometry, key), ()) for key, label in labels.items()]

        def submit(values):
            new = Geometry(**{key: float(value) for key, value in values.items()})
            grid = Grid(new)
            self.cancel_calibration()
            if new != geometry:
                self.settings.geometry = new
                if any(getattr(new, key) != getattr(geometry, key) for key in labels if key != "pitch"):
                    self.settings.calibration = self.transforms = None
                self.replace_grid(grid)
                self.draw_preview()
            self.message.set(f"桌面包含 {len(grid.cells)} 个完整发光单元。")

        Fields(self.root, "桌面几何尺寸", fields, submit, "单位为毫米。内凹圆弧半径由 A − C − E 决定。")

    def replace_grid(self, grid):
        self.stage.grid_model = grid
        self.stage.pins.clear()
        self.mouse = None
        self.hand_palms = {}
        self.tracker = PalmTracker()
        self.lighting = Lighting(grid, self.settings.effects)
        self.stage.build()

    def save(self):
        path = filedialog.asksaveasfilename(parent=self.root, title="保存配置",
                                            initialdir=DEFAULT_CONFIG.parent, initialfile=DEFAULT_CONFIG.name,
                                            defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path:
            try:
                self.settings.save(path)
                self.message.set(f"已保存配置到 {path}")
            except (OSError, ValueError) as exc:
                messagebox.showerror("保存失败", str(exc), parent=self.root)

    def load(self):
        path = filedialog.askopenfilename(parent=self.root, title="载入配置",
                                          initialdir=DEFAULT_CONFIG.parent, filetypes=[("JSON", "*.json")])
        if path:
            try:
                settings = Settings.load(path)
                grid = Grid(settings.geometry)
                self.apply_settings(settings, grid)
                self.message.set("配置已载入，可按需重新连接摄像头。")
            except (OSError, ValueError, TypeError, KeyError) as exc:
                messagebox.showerror("载入失败", str(exc), parent=self.root)

    def restore_defaults(self):
        settings = Settings()
        self.apply_settings(settings, Grid(settings.geometry))
        self.message.set("已恢复默认参数。")

    def apply_settings(self, settings, grid):
        self.disconnect()
        self.settings = settings
        self.replace_grid(grid)
        self.mode.set("鼠标")
        self.devices.configure(values=())
        self.refresh_settings()

    def tick(self):
        now = monotonic()
        self.read_scan()
        self.poll_camera(now)
        points, palms = {}, {}
        if self.calibration_clicks is None:
            if self.mode.get() == "摄像头":
                palms = self.hand_palms
            else:
                points = dict(self.stage.pins)
                if self.mouse:
                    points["mouse"] = self.mouse
        self.output.write(self.lighting.step(now, points, palms=palms))
        self.root.after(16, self.tick)

    def close(self):
        self.scan_stop.set()
        if self.camera:
            self.camera.stop.set()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
