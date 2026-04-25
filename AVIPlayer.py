import os
import sys
import time
import math
import json
import socket
import threading
import zlib
from datetime import datetime
from collections import deque
from urllib.parse import unquote
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk

try:
	from tkinterdnd2 import DND_FILES, TkinterDnD
	HAS_DND = True
except Exception:
	DND_FILES = None
	TkinterDnD = None
	HAS_DND = False


SUPPORTED_VIDEO_EXTS = {
	".avi",
	".mp4",
	".mov",
	".mkv",
	".wmv",
	".m4v",
	".mpg",
	".mpeg",
}


def _normalize_input_path(raw_path: str) -> str:
	path = (raw_path or "").strip().strip('"')
	if path.lower().startswith("file://"):
		path = unquote(path[7:])
	return os.path.normpath(path)


def _collect_cli_video_paths(argv):
	paths = []
	for raw in argv:
		path = _normalize_input_path(raw)
		if not path or not os.path.isfile(path):
			continue
		if os.path.splitext(path)[1].lower() in SUPPORTED_VIDEO_EXTS:
			paths.append(path)
	return paths


def _default_pictures_dir() -> str:
	user_profile = os.path.expanduser("~")
	pictures_dir = os.path.join(user_profile, "Pictures")
	os.makedirs(pictures_dir, exist_ok=True)
	return pictures_dir


def _safe_stem(name: str) -> str:
	stem = os.path.splitext(name)[0]
	invalid = '<>:"/\\|?*'
	for ch in invalid:
		stem = stem.replace(ch, "_")
	return stem.strip() or "capture"


def _instance_key_path() -> str:
	if getattr(sys, "frozen", False):
		return os.path.abspath(sys.executable)
	return os.path.abspath(__file__)


def _instance_port() -> int:
	key = _instance_key_path().encode("utf-8", errors="ignore")
	checksum = zlib.crc32(key) & 0xFFFFFFFF
	return 41000 + (checksum % 2000)


def _try_send_to_running_instance(paths) -> bool:
	port = _instance_port()
	payload = json.dumps({"paths": paths}, ensure_ascii=False) + "\n"
	try:
		with socket.create_connection(("127.0.0.1", port), timeout=0.35) as conn:
			conn.sendall(payload.encode("utf-8", errors="ignore"))
		return True
	except Exception:
		return False


def _start_instance_server(on_paths):
	port = _instance_port()
	server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
	try:
		server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
		server.bind(("127.0.0.1", port))
		server.listen(8)
	except Exception:
		try:
			server.close()
		except Exception:
			pass
		return None

	stop_event = threading.Event()

	def _serve():
		server.settimeout(0.5)
		while not stop_event.is_set():
			try:
				conn, _addr = server.accept()
			except socket.timeout:
				continue
			except OSError:
				break
			except Exception:
				continue

			with conn:
				chunks = []
				try:
					while True:
						part = conn.recv(4096)
						if not part:
							break
						chunks.append(part)
				except Exception:
					chunks = []

				if not chunks:
					continue

				try:
					text = b"".join(chunks).decode("utf-8", errors="ignore").strip()
					if not text:
						continue
					msg = json.loads(text)
					paths = msg.get("paths") or []
					if isinstance(paths, list):
						on_paths(paths)
				except Exception:
					continue

	thread = threading.Thread(target=_serve, name="avi-player-ipc", daemon=True)
	thread.start()

	def _close_server():
		stop_event.set()
		try:
			server.close()
		except Exception:
			pass

	return _close_server


class VideoPlayerWidget:
	"""Single AVI player in its own top-level window."""
	DEFAULT_SCREEN_WIDTH_RATIO = 0.30

	def __init__(self, owner: tk.Widget, file_path: str, on_close=None, on_activate=None, on_layout_change=None, window_index: int = 0):
		self.owner = owner
		self.on_close = on_close
		self.on_activate = on_activate
		self.on_layout_change = on_layout_change
		self.file_path = file_path
		self.filename = os.path.basename(file_path)
		self.scale_ratio = 1.0
		self.layout_slot = None
		self.layout_x = 80
		self.layout_y = 80
		self.layout_width = 0
		self.layout_height = 0
		self.closed = False
		self._resize_job = None
		self._drag_resize_state = None
		self._timeline_height = 34
		self._context_menu = None
		self._toast_label = None
		self._toast_job = None

		self.cap = cv2.VideoCapture(file_path)
		if not self.cap.isOpened():
			raise RuntimeError(f"无法打开视频: {file_path}")

		self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
		self.fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 0.0)
		self.src_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
		self.src_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
		if self.src_width <= 0 or self.src_height <= 0:
			self.src_width = 640
			self.src_height = 480
		if self.fps <= 0:
			self.fps = 30.0

		self.current_frame = -1
		self.playing = False
		self._last_tick = 0.0
		self._last_info_update = 0.0
		self.playback_fps_limit = None
		frame_bytes = max(1, self.src_width * self.src_height * 3)
		cache_target_bytes = 64 * 1024 * 1024
		cache_len = max(1, min(60, cache_target_bytes // frame_bytes))
		self._frame_cache = deque(maxlen=int(cache_len))
		self._decoder_needs_resync = False
		self._backward_hold_render_every = 6
		self._last_backward_hold_render_time = 0.0
		self._backward_hold_render_min_interval = 0.16
		self._backward_hold_sparse_count = 0
		self._backward_visual_dirty = False
		self._extreme_sync_backward_mode = True
		self._seeking = False
		self._seek_was_playing = False
		self._seek_internal_update = False
		self._tk_img = None
		self._last_frame_bgr = None

		self.window = tk.Toplevel(owner)
		self.window.title(self.filename)
		self.window.protocol("WM_DELETE_WINDOW", self.close)

		self.video_label = tk.Label(self.window, bg="black")
		self.video_label.pack(fill=tk.BOTH, expand=True)

		self.progress_var = tk.DoubleVar(value=0.0)
		self.progress_max = max(1, self.total_frames - 1)
		self.progress = ttk.Scale(
			self.window,
			orient=tk.HORIZONTAL,
			from_=0,
			to=self.progress_max,
			variable=self.progress_var,
			command=self._on_seek_change,
		)
		self.progress.bind("<ButtonPress-1>", self._on_seek_press)
		self.progress.bind("<ButtonRelease-1>", self._on_seek_release)
		self.progress.pack(fill=tk.X, padx=6, pady=(0, 6))

		self.window.bind("<FocusIn>", self._on_window_activated, add="+")
		self.window.bind("<Button-1>", self._on_window_activated, add="+")
		self.video_label.bind("<Button-1>", self._on_window_activated, add="+")
		self.progress.bind("<Button-1>", self._on_window_activated, add="+")
		self._setup_context_menu()

		self._set_locked_aspect_ratio()
		self._set_initial_geometry(window_index)
		self._create_corner_resize_handles()
		self.window.bind("<Configure>", self._on_window_configure)

		self._draw_frame(0)

	def _on_window_activated(self, _event=None):
		if self.on_activate is not None:
			self.on_activate(self)

	def _set_locked_aspect_ratio(self):
		total_h = self.src_height + self._timeline_height
		g = math.gcd(self.src_width, total_h)
		num = max(1, self.src_width // g)
		den = max(1, total_h // g)
		self.window.wm_aspect(num, num, den, den)

	def _set_initial_geometry(self, window_index: int):
		_ = window_index
		base_w, base_h = self.get_default_window_size()
		self.window.geometry(f"{base_w}x{base_h}+80+80")
		min_video_h = max(144, int(192 * self.src_height / self.src_width))
		self.window.minsize(192, min_video_h + self._timeline_height)

	def get_default_window_size(self):
		screen_w = max(1, self.window.winfo_screenwidth())
		base_w = max(192, int(screen_w * self.DEFAULT_SCREEN_WIDTH_RATIO))
		video_h = int(base_w * self.src_height / self.src_width)
		base_h = video_h + self._timeline_height
		return base_w, base_h

	def get_scaled_window_size(self):
		base_w, base_h = self.get_default_window_size()
		scaled_w = max(192, int(base_w * self.scale_ratio))
		scaled_h = max(self._timeline_height + 120, int(base_h * self.scale_ratio))
		return scaled_w, scaled_h

	def apply_layout_geometry(self, width: int, x: int, y: int):
		screen_w = max(1, self.window.winfo_screenwidth())
		screen_h = max(1, self.window.winfo_screenheight())
		max_total_h = max(self._timeline_height + 120, screen_h - 20)
		max_w_by_screen = max(192, screen_w - 20)
		max_video_h = max(1, max_total_h - self._timeline_height)
		max_w_by_h = max(192, int(max_video_h * self.src_width / float(self.src_height)))
		max_allowed_w = max(192, min(max_w_by_screen, max_w_by_h))

		width = max(192, min(int(width), max_allowed_w))
		video_h = int(width * self.src_height / self.src_width)
		total_h = max(self._timeline_height + 120, video_h + self._timeline_height)
		total_h = min(total_h, max_total_h)

		x = max(0, min(int(x), max(0, screen_w - width)))
		y = max(0, min(int(y), max(0, screen_h - total_h)))

		self.layout_x = int(x)
		self.layout_y = int(y)
		self.layout_width = width
		self.layout_height = total_h
		self.window.geometry(f"{width}x{total_h}+{int(x)}+{int(y)}")

	def _setup_context_menu(self):
		self._context_menu = tk.Menu(self.window, tearoff=0)
		self._context_menu.add_command(label="150%", command=lambda: self.set_scale_ratio(1.5))
		self._context_menu.add_command(label="125%", command=lambda: self.set_scale_ratio(1.25))
		self._context_menu.add_command(label="75%", command=lambda: self.set_scale_ratio(0.75))
		self._context_menu.add_command(label="50%", command=lambda: self.set_scale_ratio(0.5))
		self._context_menu.add_separator()
		self._context_menu.add_command(label="截图", command=self.capture_current_frame)

		self.window.bind("<Button-3>", self._show_context_menu, add="+")
		self.video_label.bind("<Button-3>", self._show_context_menu, add="+")
		self.progress.bind("<Button-3>", self._show_context_menu, add="+")

	def _show_context_menu(self, event):
		if self._context_menu is None:
			return
		try:
			self._context_menu.tk_popup(event.x_root, event.y_root)
		finally:
			self._context_menu.grab_release()

	def set_scale_ratio(self, ratio: float):
		ratio = max(0.5, min(1.5, float(ratio)))
		self.window.update_idletasks()
		x = self.window.winfo_x()
		y = self.window.winfo_y()
		current_w = max(192, int(self.window.winfo_width()))
		target_w = max(192, int(current_w * ratio))
		base_w, _base_h = self.get_default_window_size()
		self.scale_ratio = max(0.1, target_w / float(max(1, base_w)))
		self.apply_layout_geometry(target_w, x, y)

	def _clear_toast(self):
		if self._toast_job is not None:
			self.window.after_cancel(self._toast_job)
			self._toast_job = None
		if self._toast_label is not None:
			self._toast_label.destroy()
			self._toast_label = None

	def _show_toast(self, text: str):
		self._clear_toast()
		self._toast_label = tk.Label(
			self.window,
			text=text,
			bg="#1f1f1f",
			fg="white",
			anchor="w",
			justify=tk.LEFT,
			padx=10,
			pady=6,
			font=("Microsoft YaHei UI", 8),
		)
		self._toast_label.place(relx=0.5, rely=1.0, anchor="s", y=-8)
		self._toast_job = self.window.after(3000, self._clear_toast)

	def capture_current_frame(self, notify: bool = True):
		if self._last_frame_bgr is None:
			if notify:
				messagebox.showwarning("截图失败", f"{self.filename} 当前没有可截图画面")
			return False, ""

		pictures_dir = os.path.dirname(self.file_path) or _default_pictures_dir()
		os.makedirs(pictures_dir, exist_ok=True)
		timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
		file_name = f"{_safe_stem(self.filename)}_{timestamp}.png"
		out_path = os.path.join(pictures_dir, file_name)
		ok = cv2.imwrite(out_path, self._last_frame_bgr)
		if ok:
			if notify:
				self._show_toast(out_path)
			return True, out_path

		if notify:
			messagebox.showerror("截图失败", f"无法保存截图: {out_path}")
		return False, out_path

	def _create_corner_resize_handles(self):
		# Larger corner handles improve hit area for resize operations.
		handle_size = 24
		self._resize_handles = {}
		handle_defs = {
			"nw": {"relx": 0.0, "rely": 0.0, "anchor": "nw", "cursor": "size_nw_se"},
			"ne": {"relx": 1.0, "rely": 0.0, "anchor": "ne", "cursor": "size_ne_sw"},
			"sw": {"relx": 0.0, "rely": 1.0, "anchor": "sw", "cursor": "size_ne_sw"},
			"se": {"relx": 1.0, "rely": 1.0, "anchor": "se", "cursor": "size_nw_se"},
		}

		for corner, cfg in handle_defs.items():
			handle = tk.Frame(self.window, width=handle_size, height=handle_size, bg="#8a8a8a")
			handle.place(relx=cfg["relx"], rely=cfg["rely"], anchor=cfg["anchor"])
			handle.configure(cursor=cfg["cursor"])
			handle.bind("<ButtonPress-1>", lambda event, c=corner: self._on_resize_press(event, c))
			handle.bind("<B1-Motion>", self._on_resize_drag)
			handle.bind("<ButtonRelease-1>", self._on_resize_release)
			self._resize_handles[corner] = handle

	def _on_resize_press(self, event, corner: str):
		self._drag_resize_state = {
			"corner": corner,
			"start_x": event.x_root,
			"start_y": event.y_root,
			"start_w": self.window.winfo_width(),
			"start_h": self.window.winfo_height(),
			"start_win_x": self.window.winfo_x(),
			"start_win_y": self.window.winfo_y(),
		}

	def _on_resize_drag(self, event):
		if self._drag_resize_state is None or not self.is_alive():
			return

		state = self._drag_resize_state
		corner = state["corner"]
		dx = event.x_root - state["start_x"]
		dy = event.y_root - state["start_y"]

		sx = -1 if "w" in corner else 1
		sy = -1 if "n" in corner else 1
		aspect = self.src_width / float(self.src_height + self._timeline_height)

		delta_w_from_dx = sx * dx
		delta_w_from_dy = sy * dy * aspect
		if abs(delta_w_from_dx) >= abs(delta_w_from_dy):
			delta_w = delta_w_from_dx
		else:
			delta_w = delta_w_from_dy

		min_w = 240
		new_w = max(min_w, int(state["start_w"] + delta_w))
		new_h = max(180, int(new_w / aspect))

		new_x = state["start_win_x"]
		new_y = state["start_win_y"]
		if "w" in corner:
			new_x = state["start_win_x"] + (state["start_w"] - new_w)
		if "n" in corner:
			new_y = state["start_win_y"] + (state["start_h"] - new_h)

		self.apply_layout_geometry(new_w, new_x, new_y)

	def _on_resize_release(self, _event):
		self._drag_resize_state = None

	def _on_window_configure(self, _event):
		if self._resize_job is not None:
			self.window.after_cancel(self._resize_job)
		self._resize_job = self.window.after(50, self._refresh_current_frame)

	def _refresh_current_frame(self):
		self._resize_job = None
		if self.closed or self._last_frame_bgr is None:
			return
		self._blit_frame(self._last_frame_bgr)

	def close(self):
		if self.closed:
			return
		self.closed = True
		self.playing = False
		self.cap.release()
		if self.window.winfo_exists():
			self.window.destroy()
		if self.on_close is not None:
			self.on_close(self)

	def is_alive(self) -> bool:
		return (not self.closed) and self.window.winfo_exists()

	def _format_info(self) -> str:
		frame_pos = self.current_frame + 1 if self.current_frame >= 0 else 0
		return f"帧: {frame_pos}/{self.total_frames} | FPS: {self.fps:.2f}"

	def _update_title(self):
		if self.is_alive():
			self.window.title(f"{self.filename} | {self._format_info()}")

	def _fit_frame(self, frame_bgr, target_w: int, target_h: int):
		target_w = max(1, target_w)
		target_h = max(1, target_h)
		h, w = frame_bgr.shape[:2]
		scale = min(target_w / float(w), target_h / float(h))
		if abs(scale - 1.0) < 0.001:
			return frame_bgr
		new_w = max(1, int(w * scale))
		new_h = max(1, int(h * scale))
		if scale < 1.0:
			interp = cv2.INTER_AREA
		else:
			interp = cv2.INTER_LINEAR
		return cv2.resize(frame_bgr, (new_w, new_h), interpolation=interp)

	def _blit_frame(self, frame_bgr):
		if not self.is_alive():
			return False

		target_w = self.video_label.winfo_width()
		target_h = self.video_label.winfo_height()
		if target_w < 10 or target_h < 10:
			target_w = self.window.winfo_width()
			target_h = self.window.winfo_height()

		frame_bgr = self._fit_frame(frame_bgr, target_w, target_h)
		frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
		image = Image.fromarray(frame_rgb)
		self._tk_img = ImageTk.PhotoImage(image=image)
		self.video_label.configure(image=self._tk_img)
		return True

	def _set_progress_value(self, frame_index: int):
		frame_index = max(0, min(frame_index, self.progress_max))
		self._seek_internal_update = True
		self.progress_var.set(float(frame_index))
		self._seek_internal_update = False

	def _on_seek_press(self, _event):
		if not self.is_alive():
			return
		self._seeking = True
		self._seek_was_playing = self.playing
		self.pause()

	def _on_seek_change(self, value):
		if self._seek_internal_update:
			return
		if not self.is_alive() or self.total_frames <= 0:
			return
		try:
			target = int(round(float(value)))
		except Exception:
			return
		target = max(0, min(target, self.total_frames - 1))
		if target == self.current_frame:
			return
		self._draw_frame(target)

	def _on_seek_release(self, _event):
		if not self.is_alive():
			return
		self._seeking = False
		if self._seek_was_playing:
			self.play()
		self._seek_was_playing = False

	def _render_frame(self, frame_bgr, frame_index: int) -> bool:
		self._last_frame_bgr = frame_bgr
		if not self._blit_frame(frame_bgr):
			return False
		self.current_frame = frame_index
		self._set_progress_value(frame_index)
		self._cache_frame(frame_index, frame_bgr)
		now = time.perf_counter()
		if now - self._last_info_update >= 0.12 or frame_index <= 0 or frame_index >= self.total_frames - 1:
			self._update_title()
			self._last_info_update = now
		return True

	def _cache_frame(self, frame_index: int, frame_bgr):
		if not self._frame_cache:
			self._frame_cache.append((frame_index, frame_bgr.copy()))
			return

		last_idx = self._frame_cache[-1][0]
		if last_idx == frame_index:
			self._frame_cache[-1] = (frame_index, frame_bgr.copy())
			return

		self._frame_cache.append((frame_index, frame_bgr.copy()))

	def _get_cached_frame(self, frame_index: int):
		for idx, frame in reversed(self._frame_cache):
			if idx == frame_index:
				return frame
		return None

	def _ensure_decoder_position(self):
		if not self._decoder_needs_resync:
			return
		next_index = max(0, self.current_frame + 1)
		self.cap.set(cv2.CAP_PROP_POS_FRAMES, next_index)
		self._decoder_needs_resync = False

	def _effective_fps(self) -> float:
		if self.playback_fps_limit is None:
			return self.fps
		return min(self.fps, float(self.playback_fps_limit))

	def set_playback_fps_limit(self, fps_limit):
		self.playback_fps_limit = fps_limit

	def _advance_to(self, target_frame: int) -> bool:
		target_frame = max(0, min(target_frame, self.total_frames - 1))
		delta = target_frame - self.current_frame

		if delta <= 0:
			return self._draw_frame(target_frame)

		# For small forward jumps, sequential decode is cheaper than random seek.
		if delta <= 6:
			for _ in range(delta - 1):
				if not self.cap.grab():
					return False
			ok, frame_bgr = self.cap.read()
			if not ok:
				return False
			return self._render_frame(frame_bgr, target_frame)

		return self._draw_frame(target_frame)

	def _draw_frame(self, frame_index: int) -> bool:
		if not self.is_alive():
			return False
		if self.total_frames <= 0:
			self.window.title(f"{self.filename} | 帧: 0/0 | FPS: 0")
			return False

		frame_index = max(0, min(frame_index, self.total_frames - 1))
		self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
		ok, frame_bgr = self.cap.read()
		if not ok:
			return False
		self._decoder_needs_resync = False
		return self._render_frame(frame_bgr, frame_index)

	def _read_next_frame(self) -> bool:
		if not self.is_alive():
			return False
		self._ensure_decoder_position()
		next_index = self.current_frame + 1
		if next_index >= self.total_frames:
			return False

		ok, frame_bgr = self.cap.read()
		if not ok:
			return False
		return self._render_frame(frame_bgr, next_index)

	def _make_backward_feedback_frame(self, frame_bgr, frame_index: int):
		if frame_bgr is None:
			return None
		canvas = frame_bgr.copy()
		h, w = canvas.shape[:2]
		if h <= 2 or w <= 2:
			return canvas

		text = f"{frame_index + 1}/{self.total_frames}"
		font = cv2.FONT_HERSHEY_SIMPLEX
		scale = max(1.1, min(w, h) / 340.0)
		thickness = max(2, int(scale * 2.2))
		(text_w, text_h), baseline = cv2.getTextSize(text, font, scale, thickness)
		x = max(6, (w - text_w) // 2)
		y = max(text_h + 6, (h + text_h) // 2)

		pad_x = max(12, int(22 * scale))
		pad_y = max(8, int(12 * scale))
		x1 = max(0, x - pad_x)
		y1 = max(0, y - text_h - pad_y)
		x2 = min(w, x + text_w + pad_x)
		y2 = min(h, y + baseline + pad_y)
		overlay = canvas.copy()
		cv2.rectangle(overlay, (x1, y1), (x2, y2), (0, 0, 0), -1)
		cv2.addWeighted(overlay, 0.46, canvas, 0.54, 0.0, canvas)

		cv2.putText(canvas, text, (x, y), font, scale, (0, 0, 0), thickness + 3, cv2.LINE_AA)
		cv2.putText(canvas, text, (x, y), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)
		return canvas

	def _show_backward_feedback(self, frame_index: int, base_frame_bgr=None):
		if not self.is_alive():
			return
		base = base_frame_bgr if base_frame_bgr is not None else self._last_frame_bgr
		feedback = self._make_backward_feedback_frame(base, frame_index)
		if feedback is None:
			return
		self._blit_frame(feedback)

	def play(self):
		if not self.is_alive():
			return
		self.playing = True
		self._last_tick = time.perf_counter()

	def pause(self):
		self.playing = False

	def reset(self):
		if not self.is_alive():
			return
		self._backward_hold_sparse_count = 0
		self._backward_visual_dirty = False
		self.pause()
		self._draw_frame(0)

	def step_forward(self):
		if not self.is_alive():
			return
		self._backward_hold_sparse_count = 0
		self._backward_visual_dirty = False
		if self.total_frames <= 0:
			return
		if self.current_frame + 1 >= self.total_frames:
			self.pause()
			return
		# Single-step forward should be sequential decode to avoid expensive seek.
		if not self._read_next_frame():
			self.pause()

	def step_backward(self, hold_mode: bool = False, now_override: float | None = None, force_render: bool = False):
		if not self.is_alive():
			return
		if self.total_frames <= 0:
			return
		now = now_override if now_override is not None else time.perf_counter()

		target = self.current_frame - 1
		target = max(0, target)

		cached = self._get_cached_frame(target)
		if hold_mode:
			# Performance-priority hold mode: logical stepping first, app-level synchronized rendering.
			self.current_frame = target
			self._set_progress_value(target)
			self._decoder_needs_resync = True
			self._backward_visual_dirty = True
			self._show_backward_feedback(target, cached)
			if now - self._last_info_update >= 0.08 or target <= 0:
				self._update_title()
				self._last_info_update = now

			if not force_render:
				return

			self._backward_hold_sparse_count = 0
			self._last_backward_hold_render_time = now
			if cached is not None:
				self._render_frame(cached, target)
				self._show_backward_feedback(target, cached)
				self._backward_visual_dirty = False
			elif not self._extreme_sync_backward_mode:
				self._draw_frame(target)
				self._show_backward_feedback(target)
				self._backward_visual_dirty = False
			return

		if cached is not None:
			self._backward_hold_sparse_count = 0
			self._backward_visual_dirty = False
			self._render_frame(cached, target)
			self._show_backward_feedback(target, cached)
			# Delay decoder seek until next forward/read operation.
			self._decoder_needs_resync = True
			return

		if self._draw_frame(target):
			self._show_backward_feedback(target)

	def finalize_backward_visual(self):
		if not self.is_alive():
			return
		if not self._backward_visual_dirty:
			return
		self._backward_hold_sparse_count = 0
		self._backward_visual_dirty = False
		self._draw_frame(self.current_frame)

	def update_playback(self, now: float):
		if not self.is_alive():
			self.pause()
			return
		if not self.playing:
			return
		effective_fps = self._effective_fps()
		frame_interval = 1.0 / effective_fps
		elapsed = now - self._last_tick
		if elapsed < frame_interval:
			return

		# Advance based on elapsed time. If lagging, skip to target frame directly.
		steps = max(1, int(elapsed / frame_interval))
		self._last_tick += steps * frame_interval

		target_frame = self.current_frame + steps
		if target_frame >= self.total_frames:
			target_frame = self.total_frames - 1

		if steps == 1:
			if not self._read_next_frame():
				self.pause()
				return
		else:
			if not self._advance_to(target_frame):
				self.pause()
				return

		if self.current_frame >= self.total_frames - 1:
			self.pause()


class AVIPlayerApp:
	def __init__(self, root: tk.Tk):
		self.root = root
		self.root.title("点爆视频播放器 by Santiago")
		panel_w = 300
		panel_h = 60
		self._panel_w = panel_w
		self._panel_h = panel_h
		offset_x = 30
		offset_y = 80
		screen_w = self.root.winfo_screenwidth()
		screen_h = self.root.winfo_screenheight()
		pos_x = max(0, screen_w - panel_w - offset_x)
		pos_y = max(0, screen_h - panel_h - offset_y)
		self.root.geometry(f"{panel_w}x{panel_h}+{pos_x}+{pos_y}")
		self.root.resizable(False, False)
		self.root.minsize(panel_w, panel_h)
		self.root.maxsize(panel_w, panel_h)
		self.root.bind("<Configure>", self._on_panel_configure_lock_size, add="+")
		self.dnd_enabled = HAS_DND and hasattr(self.root, "drop_target_register")
		self._dnd_widgets = []

		self.players = []
		self._rr_index = 0
		self._step_cycle_queue = []
		self._step_pending_cycles = 0
		self._step_direction = 1
		self._step_job_active = False
		self._sync_playing = False
		self._sync_start_time = 0.0
		self._sync_fps = 24.0
		self._sync_base_frames = {}
		self._key_hold_direction = 0
		self._key_hold_job = None
		self._space_pressed = False
		self._key_repeat_delay_ms = 260
		self._key_repeat_interval_ms = 35
		self._mouse_hold_direction = 0
		self._mouse_hold_job = None
		self._mouse_repeat_delay_ms = 260
		self._mouse_repeat_interval_ms = 40
		self._step_process_interval_ms = 8
		self._step_process_interval_hold_backward_ms = 14
		self._hold_backward_render_interval_ms = 120
		self._last_hold_backward_render_time = 0.0
		self._total_seek_internal_update = False
		self._total_seeking = False
		self._total_seek_was_playing = False
		self._active_player = None
		self._key_hold_player = None
		self._suspend_player_activation = False
		self._panel_focus_guard = False
		self._next_layout_slot = 0
		self._panel_toast_label = None
		self._panel_toast_job = None
		self._external_path_queue = deque()
		self._ipc_server_close = None
		self._build_ui()
		self._setup_drag_drop()
		self._setup_key_bindings()
		self._setup_panel_behavior()
		self._tick_loop()

		self.root.protocol("WM_DELETE_WINDOW", self._on_close)

	def _build_ui(self):
		controls = ttk.Frame(self.root)
		controls.pack(fill=tk.X, padx=1, pady=2)
		self._dnd_widgets.append(controls)

		def add_icon_btn(icon: str, command, side=tk.LEFT):
			btn = ttk.Button(
				controls,
				text=icon,
				width=4,
				command=command,
				style="Tiny.TButton",
			)
			btn.pack(side=side, padx=1)
			btn.bind("<Button-1>", self._on_panel_click_raise_all, add="+")
			return btn

		add_icon_btn("📂", self.open_files)
		add_icon_btn("⏯", self.toggle_all_play_pause)
		step_forward_btn = add_icon_btn("⏭", self.step_all_forward)
		step_backward_btn = add_icon_btn("⏮", self.step_all_backward)
		step_forward_btn.bind("<ButtonPress-1>", lambda _e: self._on_mouse_step_press(1), add="+")
		step_forward_btn.bind("<ButtonRelease-1>", self._on_mouse_step_release, add="+")
		step_backward_btn.bind("<ButtonPress-1>", lambda _e: self._on_mouse_step_press(-1), add="+")
		step_backward_btn.bind("<ButtonRelease-1>", self._on_mouse_step_release, add="+")
		add_icon_btn("⏮⏮", self.reset_all)
		add_icon_btn("📸", self.capture_all_screenshots)
		add_icon_btn("✖", self.clear_all, side=tk.RIGHT)

		timeline = ttk.Frame(self.root)
		timeline.pack(fill=tk.X, padx=1, pady=(0, 1))
		self._dnd_widgets.append(timeline)
		ttk.Label(timeline, text="⏱", style="Compact.TLabel").pack(side=tk.LEFT, padx=(0, 1))
		self.total_progress_var = tk.DoubleVar(value=0.0)
		self.total_progress = ttk.Scale(
			timeline,
			orient=tk.HORIZONTAL,
			from_=0,
			to=1,
			variable=self.total_progress_var,
			command=self._on_total_seek_change,
		)
		self.total_progress.bind("<ButtonPress-1>", self._on_total_seek_press)
		self.total_progress.bind("<ButtonRelease-1>", self._on_total_seek_release)
		self.total_progress.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=0)
		self._dnd_widgets.append(self.total_progress)

	def _setup_drag_drop(self):
		if not self.dnd_enabled:
			return
		widgets = [self.root] + self._dnd_widgets
		for widget in widgets:
			try:
				widget.drop_target_register(DND_FILES)
				widget.dnd_bind("<<Drop>>", self._on_drop_files)
			except Exception:
				pass

	def _setup_panel_behavior(self):
		# Keep control panel in front and let click raise all video windows.
		try:
			self.root.attributes("-topmost", True)
		except Exception:
			pass

		self.root.bind("<FocusIn>", self._on_panel_focus_in, add="+")

		widgets = [self.root] + self._dnd_widgets
		for widget in widgets:
			widget.bind("<Button-1>", self._on_panel_click_raise_all, add="+")

	def _on_panel_configure_lock_size(self, event):
		if event.widget is not self.root:
			return
		current_w = self.root.winfo_width()
		current_h = self.root.winfo_height()
		if current_w == self._panel_w and current_h == self._panel_h:
			return
		x = self.root.winfo_x()
		y = self.root.winfo_y()
		self.root.geometry(f"{self._panel_w}x{self._panel_h}+{x}+{y}")

	def _on_panel_focus_in(self, _event=None):
		if self._panel_focus_guard:
			return
		self._panel_focus_guard = True
		self._on_panel_click_raise_all()
		self.root.after(80, self._release_panel_focus_guard)

	def _release_panel_focus_guard(self):
		self._panel_focus_guard = False

	def _on_panel_click_raise_all(self, _event=None):
		self._suspend_player_activation = True
		self._active_player = None
		self._key_hold_player = None
		self.root.lift()
		try:
			self.root.focus_force()
		except Exception:
			pass
		for player in self._alive_players():
			self._raise_window_no_focus(player.window)
		try:
			self.root.focus_force()
		except Exception:
			pass

		def _finish_panel_focus_mode():
			self._active_player = None
			self._suspend_player_activation = False

		self.root.after(220, _finish_panel_focus_mode)

	def _setup_key_bindings(self):
		self.root.bind_all("<KeyPress-Left>", self._on_key_left_press)
		self.root.bind_all("<KeyRelease-Left>", self._on_key_left_release)
		self.root.bind_all("<KeyPress-Right>", self._on_key_right_press)
		self.root.bind_all("<KeyRelease-Right>", self._on_key_right_release)
		self.root.bind_all("<KeyPress-Up>", self._on_key_up_press)
		self.root.bind_all("<KeyPress-space>", self._on_key_space_press)
		self.root.bind_all("<KeyRelease-space>", self._on_key_space_release)

	def _get_active_player(self):
		focused = self._get_focused_player()
		self._active_player = focused
		return focused

	def _get_focused_player(self):
		focus_widget = self.root.focus_get()
		if focus_widget is None:
			return None
		try:
			focused_top = focus_widget.winfo_toplevel()
		except Exception:
			return None
		for player in self._alive_players():
			if player.window == focused_top:
				return player
		return None

	def _keyboard_target_players(self):
		active = self._get_active_player()
		if active is not None:
			return [active]
		return self._alive_players()

	def _on_player_activated(self, player: VideoPlayerWidget):
		if self._suspend_player_activation:
			return
		if player is not None and player.is_alive():
			self._active_player = player

	def _cancel_key_hold_job(self):
		if self._key_hold_job is not None:
			self.root.after_cancel(self._key_hold_job)
			self._key_hold_job = None

	def _cancel_mouse_hold_job(self):
		if self._mouse_hold_job is not None:
			self.root.after_cancel(self._mouse_hold_job)
			self._mouse_hold_job = None

	def _on_mouse_step_press(self, direction: int):
		self._cancel_mouse_hold_job()
		self._mouse_hold_direction = direction
		self._mouse_hold_job = self.root.after(self._mouse_repeat_delay_ms, self._mouse_hold_tick)

	def _on_mouse_step_release(self, _event=None):
		self._mouse_hold_direction = 0
		self._cancel_mouse_hold_job()
		for player in self.players:
			player.finalize_backward_visual()

	def _mouse_hold_tick(self):
		if self._mouse_hold_direction == 0:
			self._mouse_hold_job = None
			return
		if self._mouse_hold_direction > 0:
			self.step_all_forward()
		else:
			self._hold_step_backward_all()
		self._mouse_hold_job = self.root.after(self._mouse_repeat_interval_ms, self._mouse_hold_tick)

	def _on_key_left_press(self, _event):
		# Left arrow: single step backward; hold for continuous backward stepping.
		if self._key_hold_direction != -1:
			self._cancel_key_hold_job()
			self._key_hold_direction = -1
			self._key_hold_player = self._get_active_player()
			self._last_hold_backward_render_time = 0.0
			if self._key_hold_player is not None:
				self._sync_playing = False
				self._key_hold_player.pause()
				self._key_hold_player.step_backward()
			else:
				self.step_all_backward()
			self._key_hold_job = self.root.after(self._key_repeat_delay_ms, self._key_hold_tick)

	def _on_key_right_press(self, _event):
		# Right arrow: single step forward; hold for continuous forward stepping.
		if self._key_hold_direction != 1:
			self._cancel_key_hold_job()
			self._key_hold_direction = 1
			self._key_hold_player = self._get_active_player()
			if self._key_hold_player is not None:
				self._sync_playing = False
				self._key_hold_player.pause()
				self._key_hold_player.step_forward()
			else:
				self.step_all_forward()
			self._key_hold_job = self.root.after(self._key_repeat_delay_ms, self._key_hold_tick)

	def _on_key_left_release(self, _event):
		if self._key_hold_direction == -1:
			self._key_hold_direction = 0
			self._cancel_key_hold_job()
			if self._key_hold_player is not None:
				self._key_hold_player.finalize_backward_visual()
			else:
				for player in self.players:
					player.finalize_backward_visual()
			self._key_hold_player = None

	def _on_key_right_release(self, _event):
		if self._key_hold_direction == 1:
			self._key_hold_direction = 0
			self._cancel_key_hold_job()
			self._key_hold_player = None

	def _on_key_up_press(self, _event):
		active = self._get_active_player()
		if active is not None:
			self._sync_playing = False
			active.pause()
			active.reset()
			return
		self.reset_all()

	def _on_key_space_press(self, _event):
		if self._space_pressed:
			return
		self._space_pressed = True
		active = self._get_active_player()
		if active is not None:
			if active.playing:
				active.pause()
			else:
				active.play()
			return
		self.toggle_all_play_pause()

	def _on_key_space_release(self, _event):
		self._space_pressed = False

	def _key_hold_tick(self):
		if self._key_hold_direction == 0:
			self._key_hold_job = None
			return

		if self._key_hold_direction > 0:
			if self._key_hold_player is not None and self._key_hold_player.is_alive():
				self._sync_playing = False
				self._key_hold_player.pause()
				self._key_hold_player.step_forward()
			else:
				self._key_hold_player = None
				self.step_all_forward()
		else:
			if self._key_hold_player is not None and self._key_hold_player.is_alive():
				self._sync_playing = False
				self._key_hold_player.pause()
				self._key_hold_player.step_backward(hold_mode=True, force_render=True)
			else:
				self._key_hold_player = None
				self._hold_step_backward_all()

		self._key_hold_job = self.root.after(self._key_repeat_interval_ms, self._key_hold_tick)

	def _parse_dropped_paths(self, raw_data: str):
		if not raw_data:
			return []
		paths = []
		for item in self.root.tk.splitlist(raw_data):
			path = _normalize_input_path(item)
			if os.path.isfile(path):
				paths.append(path)
		return paths

	def _on_drop_files(self, event):
		paths = self._parse_dropped_paths(event.data)
		self._open_paths(paths)

	def _update_summary(self):
		if not self.players:
			self._update_total_slider_bounds()
			return

		self._update_total_slider_bounds()

	def set_ipc_server_close(self, close_fn):
		self._ipc_server_close = close_fn

	def enqueue_external_paths(self, paths):
		normalized = []
		for raw in (paths or []):
			path = _normalize_input_path(str(raw))
			if os.path.isfile(path):
				normalized.append(path)
		self._external_path_queue.append(normalized)

	def _get_adaptive_fps_limit(self):
		count = len(self.players)
		if count <= 4:
			return None
		if count <= 6:
			return 24
		if count <= 9:
			return 18
		return 12

	def _apply_adaptive_limits(self):
		fps_limit = self._get_adaptive_fps_limit()
		for player in self.players:
			player.set_playback_fps_limit(fps_limit)

	def _place_new_player(self, player: VideoPlayerWidget, mode: str = "tile", batch_index: int = 0):
		self.root.update_idletasks()
		player.window.update_idletasks()

		if mode == "cascade":
			self._place_new_player_cascade(player, batch_index)
			return

		left_margin = 50
		h_gap = 10
		v_gap = 10
		max_per_row = 3
		slot = self._next_layout_slot
		self._next_layout_slot += 1
		player.layout_slot = slot
		row_index, col_index = divmod(slot, max_per_row)
		width, height = player.get_scaled_window_size()

		if col_index == 0:
			x = left_margin
		else:
			row_players = [
				p for p in self._alive_players()
				if p is not player and p.layout_slot is not None and p.layout_slot // max_per_row == row_index
			]
			if row_players:
				row_players.sort(key=lambda item: item.layout_slot)
				last_player = row_players[-1]
				x = int(last_player.layout_x) + int(last_player.layout_width) + h_gap
			else:
				x = left_margin + col_index * (width + h_gap)

		if row_index == 0:
			first_row_players = [
				p for p in self._alive_players()
				if p is not player and p.layout_slot is not None and p.layout_slot // max_per_row == 0
			]
			if first_row_players:
				y = min(p.layout_y for p in first_row_players)
			else:
				screen_h = self.root.winfo_screenheight()
				y = max(0, int((screen_h - height) / 2))
		else:
			prev_row_players = [
				p for p in self._alive_players()
				if p is not player and p.layout_slot is not None and p.layout_slot // max_per_row == row_index - 1
			]
			if prev_row_players:
				y = max(int(p.layout_y) + int(p.layout_height) for p in prev_row_players) + v_gap
			else:
				anchor_h = self.root.winfo_screenheight()
				y = max(0, int((anchor_h - height) / 2))

		player.apply_layout_geometry(width, x, y)

	def _place_new_player_cascade(self, player: VideoPlayerWidget, batch_index: int):
		screen_w = self.root.winfo_screenwidth()
		anchor_top = 100
		anchor_right = 100
		delta = 50
		width, _height = player.get_scaled_window_size()
		x0 = max(0, screen_w - width - anchor_right)
		x = max(0, x0 - batch_index * delta)
		y = max(0, anchor_top + batch_index * delta)
		player.layout_slot = None
		player.apply_layout_geometry(width, x, y)

	def _apply_saved_layouts(self):
		players = [p for p in self._alive_players() if p.layout_slot is not None]
		players.sort(key=lambda item: item.layout_slot)
		for player in players:
			width = player.layout_width
			x = player.layout_x
			y = player.layout_y
			if width <= 0:
				width, _ = player.get_scaled_window_size()
			player.apply_layout_geometry(width, x, y)

	def _relayout_players(self):
		alive = self._alive_players()
		if not alive:
			return

		screen_w = self.root.winfo_screenwidth()
		screen_h = self.root.winfo_screenheight()
		left_margin = 50
		max_per_row = 3
		row_count = (len(alive) + max_per_row - 1) // max_per_row

		layout_items = []
		row_heights = []
		for row_index in range(row_count):
			row_players = alive[row_index * max_per_row:(row_index + 1) * max_per_row]
			row_max_h = 0
			for player in row_players:
				width, height = player.get_scaled_window_size()
				layout_items.append((player, row_index, width, height))
				row_max_h = max(row_max_h, height)
			row_heights.append(row_max_h)

		total_h = sum(row_heights)
		start_y = max(0, int((screen_h - total_h) / 2))
		row_y = []
		current_y = start_y
		for row_height in row_heights:
			row_y.append(current_y)
			current_y += row_height

		current_x_by_row = {row_index: left_margin for row_index in range(row_count)}
		for player, row_index, width, _height in layout_items:
			x = current_x_by_row[row_index]
			y = row_y[row_index]
			player.apply_layout_geometry(width, x, y)
			current_x_by_row[row_index] += width

	def _on_player_closed(self, player: VideoPlayerWidget):
		if player in self.players:
			self.players.remove(player)
		if player is self._active_player:
			self._active_player = None
		if player is self._key_hold_player:
			self._key_hold_player = None
		if player in self._sync_base_frames:
			del self._sync_base_frames[player]
		self._apply_adaptive_limits()
		self._update_summary()
		if not self._alive_players():
			self._next_layout_slot = 0

	def _clear_panel_toast(self):
		if self._panel_toast_job is not None:
			self.root.after_cancel(self._panel_toast_job)
			self._panel_toast_job = None
		if self._panel_toast_label is not None:
			self._panel_toast_label.destroy()
			self._panel_toast_label = None

	def _show_panel_toast(self, text: str):
		self._clear_panel_toast()
		self._panel_toast_label = tk.Label(
			self.root,
			text=text,
			bg="#1f1f1f",
			fg="white",
			anchor="w",
			justify=tk.LEFT,
			padx=8,
			pady=4,
			font=("Microsoft YaHei UI", 8),
		)
		self._panel_toast_label.place(relx=0.5, rely=1.0, anchor="s", y=-2)
		self._panel_toast_job = self.root.after(3000, self._clear_panel_toast)

	def capture_all_screenshots(self):
		alive = self._alive_players()
		if not alive:
			self._show_panel_toast("当前没有打开的视频窗口")
			return

		success = []
		failed = []
		for player in alive:
			ok, path = player.capture_current_frame(notify=False)
			if ok:
				success.append(path)
			else:
				failed.append(player.filename)

		if success:
			preview = success[0]
			if len(success) > 1:
				preview = f"{preview} (+{len(success) - 1})"
			message = f"已保存 {len(success)} 张: {preview}"
			if failed:
				message = f"{message} | 失败: {', '.join(failed)}"
			self._show_panel_toast(message)
		else:
			self._show_panel_toast("没有窗口成功保存截图")

	def _update_total_slider_bounds(self):
		alive = self._alive_players()
		max_frame = 1
		if alive:
			max_frame = max(1, max(p.total_frames - 1 for p in alive))
		self.total_progress.configure(to=max_frame)

	def _set_total_progress_value(self, frame_index: int):
		self._total_seek_internal_update = True
		self.total_progress_var.set(float(max(0, frame_index)))
		self._total_seek_internal_update = False

	def _current_global_frame(self) -> int:
		alive = self._alive_players()
		if not alive:
			return 0
		frames = [max(0, p.current_frame) for p in alive]
		return min(frames)

	def _seek_all_to_frame(self, target_frame: int):
		alive = self._alive_players()
		if not alive:
			return
		for player in alive:
			clamped = max(0, min(target_frame, player.total_frames - 1))
			player.pause()
			player._draw_frame(clamped)
		self._set_total_progress_value(target_frame)

	def _on_total_seek_press(self, _event):
		self._total_seeking = True
		self._total_seek_was_playing = self._any_player_playing()
		self.pause_all()

	def _on_total_seek_change(self, value):
		if self._total_seek_internal_update:
			return
		alive = self._alive_players()
		if not alive:
			return
		try:
			target = int(round(float(value)))
		except Exception:
			return
		self._seek_all_to_frame(target)

	def _on_total_seek_release(self, _event):
		self._total_seeking = False
		if self._total_seek_was_playing:
			self.play_all()
		self._total_seek_was_playing = False

	def _alive_players(self):
		return [p for p in self.players if p.is_alive()]

	def _cancel_step_queue(self):
		self._step_cycle_queue.clear()
		self._step_pending_cycles = 0
		self._step_job_active = False

	def _hold_step_backward_all(self):
		self._sync_playing = False
		self._cancel_step_queue()
		alive_players = self._alive_players()
		if not alive_players:
			return

		shared_now = time.perf_counter()
		should_render = False
		if self._last_hold_backward_render_time == 0.0:
			should_render = True
		elif (shared_now - self._last_hold_backward_render_time) * 1000.0 >= self._hold_backward_render_interval_ms:
			should_render = True

		if should_render:
			self._last_hold_backward_render_time = shared_now

		for player in alive_players:
			player.pause()
			player.step_backward(hold_mode=True, now_override=shared_now, force_render=should_render)

	def _status_mode_text(self):
		if self._sync_playing:
			return f"同步播放 @{self._sync_fps:.1f}fps"
		if self._step_job_active or self._step_pending_cycles > 0:
			return "逐帧执行中"
		if self._any_player_playing():
			return "播放中"
		return "暂停/待机"

	def _status_hold_text(self):
		if self._key_hold_direction > 0:
			return "右键按住(持续前进)"
		if self._key_hold_direction < 0:
			return "左键按住(持续后退)"
		return "无"

	def _update_status_bar(self):
		if not self._total_seeking:
			self._set_total_progress_value(self._current_global_frame())

	def _start_sync_playback(self):
		alive_players = self._alive_players()
		if not alive_players:
			return

		self._sync_playing = True
		self._sync_start_time = time.perf_counter()
		self._sync_base_frames = {p: max(0, p.current_frame) for p in alive_players}

		eff_fps_values = [p._effective_fps() for p in alive_players]
		if eff_fps_values:
			self._sync_fps = max(1.0, min(eff_fps_values))
		else:
			self._sync_fps = 24.0

		for player in alive_players:
			player.playing = True

	def _stop_sync_playback(self):
		self._sync_playing = False
		for player in self.players:
			player.pause()

	def _sync_tick(self, now: float):
		if not self._sync_playing:
			return

		alive_players = self._alive_players()
		if not alive_players:
			self._sync_playing = False
			return

		steps = int((now - self._sync_start_time) * self._sync_fps)
		all_finished = True
		for player in alive_players:
			base = self._sync_base_frames.get(player, max(0, player.current_frame))
			target = min(player.total_frames - 1, base + steps)
			if target < player.total_frames - 1:
				all_finished = False

			if target > player.current_frame:
				if target == player.current_frame + 1:
					player._read_next_frame()
				else:
					player._advance_to(target)
			elif target < player.current_frame:
				player._draw_frame(target)

		if all_finished:
			self._stop_sync_playback()

	def open_files(self):
		paths = filedialog.askopenfilenames(
			title="选择视频文件",
			filetypes=[
				("Video Files", "*.avi *.mp4 *.mov *.mkv *.wmv *.m4v *.mpg *.mpeg"),
				("AVI Files", "*.avi"),
				("All Files", "*.*"),
			],
		)
		self._open_paths(paths)

	def _bring_window_to_front(self, window: tk.Toplevel):
		if not window.winfo_exists():
			return
		try:
			window.attributes("-topmost", True)
		except Exception:
			pass
		window.lift()
		try:
			window.focus_force()
		except Exception:
			pass

		def _reset_topmost_flag():
			if not window.winfo_exists():
				return
			try:
				window.attributes("-topmost", False)
			except Exception:
				pass

		window.after(120, _reset_topmost_flag)

	def _bring_windows_to_front_once(self, windows):
		alive = [w for w in windows if w.winfo_exists()]
		if not alive:
			return

		for win in alive:
			try:
				win.attributes("-topmost", True)
			except Exception:
				pass
			win.lift()

		try:
			alive[-1].focus_force()
		except Exception:
			pass

		def _reset_all_topmost():
			for win in alive:
				if not win.winfo_exists():
					continue
				try:
					win.attributes("-topmost", False)
				except Exception:
					pass

		self.root.after(160, _reset_all_topmost)

	def _raise_window_no_focus(self, window: tk.Toplevel):
		if not window.winfo_exists():
			return
		try:
			window.attributes("-topmost", True)
		except Exception:
			pass
		window.lift()

		def _reset_topmost_flag():
			if not window.winfo_exists():
				return
			try:
				window.attributes("-topmost", False)
			except Exception:
				pass

		window.after(120, _reset_topmost_flag)

	def _open_paths(self, paths):
		if not paths:
			return

		valid_paths = [p for p in paths if os.path.splitext(p)[1].lower() in SUPPORTED_VIDEO_EXTS]
		placement_mode = "tile" if len(valid_paths) <= 3 else "cascade"

		input_count = len(paths)
		opened_count = 0
		new_players = []
		errors = []
		for idx, path in enumerate(valid_paths):
			try:
				player = VideoPlayerWidget(
					self.root,
					path,
					on_close=self._on_player_closed,
					on_activate=self._on_player_activated,
					window_index=len(self.players),
				)
				self.players.append(player)
				self._place_new_player(player, mode=placement_mode, batch_index=idx)
				new_players.append(player)
				opened_count += 1
			except Exception as exc:
				errors.append(f"{path}\n{exc}")

		if opened_count == 0 and input_count > 0 and not errors:
			messagebox.showwarning("未检测到可播放视频", "选择或拖入的文件中没有支持的视频格式")
			return

		self._apply_adaptive_limits()
		self._update_summary()
		if new_players:
			self.root.after_idle(self._apply_saved_layouts)
			self._bring_windows_to_front_once([p.window for p in new_players])

		if errors:
			messagebox.showerror("部分文件打开失败", "\n\n".join(errors))

	def play_all(self):
		self._apply_adaptive_limits()
		self._start_sync_playback()

	def pause_all(self):
		self._stop_sync_playback()

	def step_all_forward(self):
		self._sync_playing = False
		for player in self.players:
			player.pause()
		self._schedule_step_all(direction=1)

	def step_all_backward(self):
		self._sync_playing = False
		for player in self.players:
			player.pause()
		self._schedule_step_all(direction=-1)

	def _schedule_step_all(self, direction: int):
		if self._step_direction != direction:
			self._step_pending_cycles = 0
			self._step_cycle_queue.clear()
		self._step_direction = direction
		# If a cycle is already running, append one extra cycle (bounded).
		if self._step_job_active:
			self._step_pending_cycles = min(self._step_pending_cycles + 1, 1)
			return
		self._step_job_active = True
		self._step_pending_cycles = 0
		self._prepare_next_step_cycle()
		self.root.after(self._step_process_interval_ms, self._process_step_queue)

	def _prepare_next_step_cycle(self):
		alive_players = [p for p in self.players if p.is_alive()]
		if not alive_players:
			self._step_cycle_queue = []
			return

		start = self._rr_index % len(alive_players)
		self._step_cycle_queue = alive_players[start:] + alive_players[:start]
		self._rr_index = (start + 1) % len(alive_players)

	def _process_step_queue(self):
		if not self._step_cycle_queue:
			if self._step_pending_cycles <= 0:
				self._step_job_active = False
				return
			self._step_pending_cycles -= 1
			self._prepare_next_step_cycle()
			if not self._step_cycle_queue:
				self._step_job_active = False
				return

		# Keep hold-to-step responsive by processing smaller batches under key hold.
		if self._key_hold_direction != 0:
			batch_size = 1
		else:
			batch_size = min(len(self._step_cycle_queue), max(2, len(self.players) // 2))
		batch = self._step_cycle_queue[:batch_size]
		del self._step_cycle_queue[:batch_size]

		for player in batch:
			if not player.is_alive():
				continue
			if self._step_direction > 0:
				player.step_forward()
			else:
				player.step_backward(hold_mode=self._key_hold_direction < 0)

		next_interval = self._step_process_interval_ms
		if self._key_hold_direction < 0:
			next_interval = self._step_process_interval_hold_backward_ms
		self.root.after(next_interval, self._process_step_queue)

	def reset_all(self):
		self._sync_playing = False
		self._sync_base_frames.clear()
		self._cancel_step_queue()
		for player in self.players:
			player.pause()
			player.reset()

	def _any_player_playing(self) -> bool:
		if self._sync_playing:
			return True
		for player in self.players:
			if player.playing and player.is_alive():
				return True
		return False

	def toggle_all_play_pause(self):
		if self._any_player_playing():
			self.pause_all()
		else:
			self.play_all()

	def clear_all(self):
		self._sync_playing = False
		self._sync_base_frames.clear()
		self._cancel_step_queue()
		for player in list(self.players):
			player.close()
		self.players.clear()
		self._rr_index = 0
		self._next_layout_slot = 0
		self._update_summary()

	def _tick_loop(self):
		while self._external_path_queue:
			paths = self._external_path_queue.popleft()
			if paths:
				self._open_paths(paths)

		now = time.perf_counter()
		if self._sync_playing:
			self._sync_tick(now)
			self._update_status_bar()
			self.root.after(16, self._tick_loop)
			return

		count = len(self.players)
		if count <= 4:
			for player in self.players:
				player.update_playback(now)
		elif count > 0:
			# Batch updates with round-robin to avoid UI stalls when many streams are open.
			budget = max(2, count // 2)
			for i in range(budget):
				idx = (self._rr_index + i) % count
				self.players[idx].update_playback(now)
			self._rr_index = (self._rr_index + budget) % count
		self._update_status_bar()
		self.root.after(16, self._tick_loop)

	def _on_close(self):
		self._cancel_key_hold_job()
		self._cancel_mouse_hold_job()
		if self._ipc_server_close is not None:
			self._ipc_server_close()
			self._ipc_server_close = None
		self.clear_all()
		self.root.destroy()


def main(argv=None):
	if argv is None:
		argv = sys.argv
	startup_paths = _collect_cli_video_paths(argv[1:])

	if _try_send_to_running_instance(startup_paths):
		return

	if HAS_DND:
		root = TkinterDnD.Tk()
	else:
		root = tk.Tk()
	# Improve default ttk look and keep control panel compact.
	style = ttk.Style(root)
	if "clam" in style.theme_names():
		style.theme_use("clam")

	style.configure("Tiny.TButton", font=("Segoe UI Symbol", 10), padding=(3, 1))
	style.configure("Compact.TLabel", font=("Microsoft YaHei UI", 8))
	style.configure("CompactHint.TLabel", font=("Microsoft YaHei UI", 7), foreground="#666666")

	app = AVIPlayerApp(root)
	close_server = _start_instance_server(app.enqueue_external_paths)
	if close_server is not None:
		app.set_ipc_server_close(close_server)
	if startup_paths:
		root.after(80, lambda: app._open_paths(startup_paths))
	root.mainloop()


if __name__ == "__main__":
	main()
