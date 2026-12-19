"""Interactive live control panel for ambient sync, color picker, and lighting effects."""

from __future__ import annotations

import colorsys
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.tray_app import AppState


class ControlPanel:
    """Live interactive control window with instant hover color picker, sliders, and effects."""

    _instance: Optional["ControlPanel"] = None

    def __init__(self, state: "AppState") -> None:
        self.state = state
        self.root: Optional[tk.Tk] = None
        self._is_open = False
        self._updating_sliders = False

    @classmethod
    def open_panel(cls, state: "AppState") -> "ControlPanel":
        if cls._instance is None:
            cls._instance = cls(state)
        cls._instance.show()
        return cls._instance

    def show(self) -> None:
        if self._is_open and self.root:
            try:
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
                return
            except Exception:
                pass

        threading.Thread(target=self._run_ui, daemon=True).start()

    def _run_ui(self) -> None:
        self._is_open = True
        root = tk.Tk()
        self.root = root
        root.title("DeskSync Controller")
        root.geometry("490x810")
        root.resizable(False, False)
        root.configure(bg="#18181b")

        # Set window icon if available
        for p in (
            os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "icon.ico"),
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "icon.ico"),
        ):
            if os.path.exists(p):
                try:
                    root.iconbitmap(p)
                    break
                except Exception:
                    pass

        # Header Title & Status
        hdr_frame = tk.Frame(root, bg="#18181b")
        hdr_frame.pack(fill="x", padx=16, pady=(10, 4))

        tk.Label(
            hdr_frame,
            text="DeskSync Controller",
            font=("Segoe UI", 13, "bold"),
            bg="#18181b",
            fg="#ffffff",
        ).pack(side="left")

        conn_lbl = tk.Label(
            hdr_frame,
            text="● Connected" if self.state.is_connected else "○ Searching...",
            font=("Segoe UI", 9, "bold"),
            bg="#18181b",
            fg="#22c55e" if self.state.is_connected else "#eab308",
        )
        conn_lbl.pack(side="right")

        def refresh_conn_status():
            if not self._is_open or not self.root:
                return
            try:
                conn_lbl.configure(
                    text="● Connected" if self.state.is_connected else "○ Disconnected",
                    fg="#22c55e" if self.state.is_connected else "#ef4444",
                )
                root.after(1000, refresh_conn_status)
            except Exception:
                pass

        root.after(1000, refresh_conn_status)

        # --- Section 1: Color Palette & Instant Hover Picker ---
        sec1 = tk.LabelFrame(
            root,
            text=" Live Color Palette (Instant Hover & Sliders) ",
            bg="#18181b",
            fg="#60a5fa",
            font=("Segoe UI", 9, "bold"),
        )
        sec1.pack(fill="x", padx=14, pady=3)

        canvas_w, canvas_h = 450, 56
        canvas = tk.Canvas(
            sec1,
            width=canvas_w,
            height=canvas_h,
            bg="#000000",
            highlightthickness=0,
            cursor="crosshair",
        )
        canvas.pack(padx=8, pady=(4, 3))

        # Draw smooth horizontal HSV rainbow with vertical value gradient
        for x in range(canvas_w):
            hue = x / float(canvas_w)
            for y_band in range(3):
                val = 1.0 if y_band == 0 else (0.80 if y_band == 1 else 0.55)
                r, g, b = colorsys.hsv_to_rgb(hue, 1.0, val)
                color_hex = f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
                y1 = y_band * (canvas_h // 3)
                y2 = (y_band + 1) * (canvas_h // 3) if y_band < 2 else canvas_h
                canvas.create_rectangle(x, y1, x + 1, y2, fill=color_hex, outline=color_hex)

        preview_frame = tk.Frame(sec1, bg="#18181b")
        preview_frame.pack(fill="x", padx=8, pady=2)

        curr_c = self.state.static_color
        preview_box = tk.Label(
            preview_frame,
            bg=f"#{curr_c[0]:02x}{curr_c[1]:02x}{curr_c[2]:02x}",
            width=6,
            height=1,
            relief="ridge",
        )
        preview_box.pack(side="left", padx=4)

        color_val_lbl = tk.Label(
            preview_frame,
            text=f"R: {curr_c[0]}  G: {curr_c[1]}  B: {curr_c[2]}",
            bg="#18181b",
            fg="#e4e4e7",
            font=("Consolas", 9, "bold"),
        )
        color_val_lbl.pack(side="left", padx=8)

        def set_color_direct(r: int, g: int, b: int, update_sliders: bool = True) -> None:
            r = max(0, min(255, int(r)))
            g = max(0, min(255, int(g)))
            b = max(0, min(255, int(b)))
            self.state.static_color = (r, g, b)
            self.state.sync_mode = "static"
            self.state.active = True
            preview_box.configure(bg=f"#{r:02x}{g:02x}{b:02x}")
            color_val_lbl.configure(text=f"R: {r}  G: {g}  B: {b}")
            if update_sliders and not self._updating_sliders:
                self._updating_sliders = True
                try:
                    r_slider.set(r)
                    g_slider.set(g)
                    b_slider.set(b)
                finally:
                    self._updating_sliders = False

        def apply_color_from_coord(x: int, y: int) -> None:
            x_clamped = max(0, min(canvas_w - 1, x))
            y_clamped = max(0, min(canvas_h - 1, y))
            hue = x_clamped / float(canvas_w)
            val = 1.0 - (y_clamped / float(canvas_h)) * 0.45
            r, g, b = colorsys.hsv_to_rgb(hue, 1.0, val)
            set_color_direct(int(r * 255), int(g * 255), int(b * 255))

        # Instant live streaming on hover & drag
        canvas.bind("<Motion>", lambda e: apply_color_from_coord(e.x, e.y))
        canvas.bind("<B1-Motion>", lambda e: apply_color_from_coord(e.x, e.y))
        canvas.bind("<Button-1>", lambda e: apply_color_from_coord(e.x, e.y))

        # Precision RGB Sliders
        sliders_frame = tk.Frame(sec1, bg="#18181b")
        sliders_frame.pack(fill="x", padx=8, pady=(2, 3))

        def on_slider_change(_=None):
            if self._updating_sliders:
                return
            set_color_direct(r_slider.get(), g_slider.get(), b_slider.get(), update_sliders=False)

        def make_slider(parent, label, color_code, initial_val):
            row = tk.Frame(parent, bg="#18181b")
            row.pack(fill="x", pady=1)
            tk.Label(row, text=label, bg="#18181b", fg=color_code, font=("Segoe UI", 8, "bold"), width=2).pack(side="left")
            slider = tk.Scale(
                row, from_=0, to=255, orient="horizontal",
                bg="#18181b", fg="#ffffff", highlightthickness=0, troughcolor="#27272a",
                activebackground=color_code, command=on_slider_change, showvalue=False
            )
            slider.set(initial_val)
            slider.pack(side="left", fill="x", expand=True, padx=4)
            return slider

        r_slider = make_slider(sliders_frame, "R", "#ef4444", curr_c[0])
        g_slider = make_slider(sliders_frame, "G", "#22c55e", curr_c[1])
        b_slider = make_slider(sliders_frame, "B", "#3b82f6", curr_c[2])

        # Quick preset buttons (including User's Hardware Calibrated Codes)
        presets_frame = tk.Frame(sec1, bg="#18181b")
        presets_frame.pack(fill="x", padx=6, pady=(2, 5))

        presets = [
            ("True White", (255, 58, 48), "#ffffff"),
            ("Pink", (205, 0, 25), "#ec4899"),
            ("Yellow", (207, 48, 0), "#eab308"),
            ("Violet", (203, 0, 72), "#a855f7"),
            ("Warm White", (255, 38, 12), "#fed7aa"),
            ("Red", (255, 0, 0), "#ef4444"),
            ("Green", (0, 255, 0), "#22c55e"),
            ("Blue", (0, 0, 255), "#3b82f6"),
            ("Cyan", (0, 180, 255), "#06b6d4"),
        ]
        for name, rgb, hex_c in presets:
            btn = tk.Button(
                presets_frame,
                text=name,
                font=("Segoe UI", 7, "bold"),
                bg=hex_c,
                fg="#000000" if name in ["True White", "Warm White", "Green", "Cyan", "Yellow"] else "#ffffff",
                relief="flat",
                padx=2,
                pady=2,
                command=lambda c=rgb: set_color_direct(*c),
            )
            btn.pack(side="left", padx=1, expand=True, fill="x")

        # --- Section 2: Lighting Modes & Effects ---
        sec2 = tk.LabelFrame(
            root,
            text=" Lighting Source & Effects ",
            bg="#18181b",
            fg="#a855f7",
            font=("Segoe UI", 9, "bold"),
        )
        sec2.pack(fill="x", padx=14, pady=3)

        mode_var = tk.StringVar(value=self.state.sync_mode)

        def on_sync_mode_change(m: str):
            self.state.sync_mode = m
            self.state.active = True
            mode_var.set(m)

        effects_grid = tk.Frame(sec2, bg="#18181b")
        effects_grid.pack(fill="x", padx=8, pady=2)

        effects_list = [
            ("screen", "🖥️ Screen Sync"),
            ("cycle", "🌈 Rainbow"),
            ("pulse", "💓 Pulse"),
            ("strobe", "⚡ Strobe"),
            ("candle", "🕯️ Candle"),
            ("police", "🚨 Police"),
            ("party", "🎉 Party"),
        ]
        for idx, (m_id, label) in enumerate(effects_list):
            row = idx // 4
            col = idx % 4
            rb = tk.Radiobutton(
                effects_grid,
                text=label,
                value=m_id,
                variable=mode_var,
                bg="#18181b",
                fg="#ffffff",
                selectcolor="#27272a",
                activebackground="#18181b",
                activeforeground="#ffffff",
                command=lambda m=m_id: on_sync_mode_change(m),
            )
            rb.grid(row=row, column=col, sticky="w", padx=2, pady=1)

        # Effect Speed Slider
        speed_frame = tk.Frame(sec2, bg="#18181b")
        speed_frame.pack(fill="x", padx=8, pady=2)
        tk.Label(speed_frame, text="Effect Speed:", bg="#18181b", fg="#d4d4d8", font=("Segoe UI", 8)).pack(side="left")

        speed_slider = tk.Scale(
            speed_frame,
            from_=0.2,
            to=3.0,
            resolution=0.1,
            orient="horizontal",
            bg="#18181b",
            fg="#ffffff",
            highlightthickness=0,
            troughcolor="#27272a",
            command=lambda v: setattr(self.state, "effect_speed", float(v)),
        )
        speed_slider.set(getattr(self.state, "effect_speed", 1.0))
        speed_slider.pack(side="left", fill="x", expand=True, padx=8)

        # Screen Sync Tuning (Vibrant vs Cinema vs Balanced)
        sync_tune_frame = tk.Frame(sec2, bg="#18181b")
        sync_tune_frame.pack(fill="x", padx=8, pady=2)
        tk.Label(sync_tune_frame, text="Ambilight Mode:", bg="#18181b", fg="#d4d4d8", font=("Segoe UI", 8)).pack(side="left")

        prof_var = tk.StringVar(value=self.state.mode)
        profiles = [
            ("vibrant", "💥 Vibrant (Pop)"),
            ("balanced", "⚖️ Balanced"),
            ("cinema", "🎬 Cinema (Warm)"),
        ]
        for p_id, p_label in profiles:
            rb = tk.Radiobutton(
                sync_tune_frame,
                text=p_label,
                value=p_id,
                variable=prof_var,
                bg="#18181b",
                fg="#ffffff",
                selectcolor="#27272a",
                activebackground="#18181b",
                activeforeground="#ffffff",
                command=lambda p=p_id: setattr(self.state, "mode", p),
            )
            rb.pack(side="left", padx=4)

        # --- Section 3: Performance Rate ---
        sec3 = tk.LabelFrame(
            root,
            text=" Capture Rate (Latency vs CPU) ",
            bg="#18181b",
            fg="#22c55e",
            font=("Segoe UI", 9, "bold"),
        )
        sec3.pack(fill="x", padx=14, pady=3)

        fps_frame = tk.Frame(sec3, bg="#18181b")
        fps_frame.pack(fill="x", padx=8, pady=2)

        curr_fps = self.state.fps_mode
        if curr_fps in ("30fps", "30"):
            curr_fps = "quality"
        elif curr_fps in ("10fps", "10"):
            curr_fps = "balanced"
        elif curr_fps in ("5fps", "5"):
            curr_fps = "performance"
        fps_var = tk.StringVar(value=curr_fps)
        fps_options = [
            ("quality", "30 FPS"),
            ("15fps", "15 FPS"),
            ("balanced", "10 FPS"),
            ("performance", "5 FPS"),
            ("1fps", "1 FPS"),
        ]
        for f_id, f_label in fps_options:
            rb = tk.Radiobutton(
                fps_frame,
                text=f_label,
                value=f_id,
                variable=fps_var,
                bg="#18181b",
                fg="#ffffff",
                selectcolor="#27272a",
                activebackground="#18181b",
                activeforeground="#ffffff",
                command=lambda f=f_id: setattr(self.state, "fps_mode", f),
            )
            rb.pack(side="left", padx=4)

        from src.screen_grabber import get_monitors
        mon_frame = tk.Frame(sec3, bg="#18181b")
        mon_frame.pack(fill="x", padx=8, pady=(2, 4))
        tk.Label(mon_frame, text="Display:", bg="#18181b", fg="#d4d4d8", font=("Segoe UI", 8)).pack(side="left")

        mon_var = tk.IntVar(value=getattr(self.state, "monitor_index", 1))
        for m_idx, m_label in get_monitors():
            short_label = "All" if m_idx == 0 else f"Screen {m_idx}"
            rb = tk.Radiobutton(
                mon_frame,
                text=short_label,
                value=m_idx,
                variable=mon_var,
                bg="#18181b",
                fg="#ffffff",
                selectcolor="#27272a",
                activebackground="#18181b",
                activeforeground="#ffffff",
                command=lambda idx=m_idx: setattr(self.state, "monitor_index", idx),
            )
            rb.pack(side="left", padx=4)

        # --- Section 4: Hardware Color Calibration ---
        sec4 = tk.LabelFrame(
            root,
            text=" Hardware Color Calibration (Fix White, Yellow, Pink, Violet) ",
            bg="#18181b",
            fg="#f59e0b",
            font=("Segoe UI", 9, "bold"),
        )
        sec4.pack(fill="x", padx=14, pady=3)

        calib_cb_var = tk.BooleanVar(value=getattr(self.state, "color_calibration", True))
        calib_cb = tk.Checkbutton(
            sec4,
            text="Enable Color Calibration (prevents White turning Blue-Cyan)",
            variable=calib_cb_var,
            bg="#18181b",
            fg="#38bdf8",
            font=("Segoe UI", 8, "bold"),
            selectcolor="#27272a",
            activebackground="#18181b",
            activeforeground="#38bdf8",
            command=lambda: setattr(self.state, "color_calibration", calib_cb_var.get()),
        )
        calib_cb.pack(anchor="w", padx=8, pady=1)

        # Green & Blue Balance Tuning Sliders
        gain_frame = tk.Frame(sec4, bg="#18181b")
        gain_frame.pack(fill="x", padx=8, pady=2)

        tk.Label(gain_frame, text="Green Gain (Yellow):", bg="#18181b", fg="#22c55e", font=("Segoe UI", 8)).grid(row=0, column=0, sticky="w")
        g_gain_slider = tk.Scale(
            gain_frame, from_=0.10, to=0.50, resolution=0.01, orient="horizontal",
            bg="#18181b", fg="#ffffff", highlightthickness=0, troughcolor="#27272a",
            command=lambda v: setattr(self.state, "calibration_green_gain", float(v)),
        )
        g_gain_slider.set(getattr(self.state, "calibration_green_gain", 0.232))
        g_gain_slider.grid(row=0, column=1, sticky="ew", padx=6)

        tk.Label(gain_frame, text="Blue Gain (White/Violet):", bg="#18181b", fg="#3b82f6", font=("Segoe UI", 8)).grid(row=1, column=0, sticky="w")
        b_gain_slider = tk.Scale(
            gain_frame, from_=0.15, to=0.70, resolution=0.01, orient="horizontal",
            bg="#18181b", fg="#ffffff", highlightthickness=0, troughcolor="#27272a",
            command=lambda v: setattr(self.state, "calibration_blue_gain", float(v)),
        )
        b_gain_slider.set(getattr(self.state, "calibration_blue_gain", 0.355))
        b_gain_slider.grid(row=1, column=1, sticky="ew", padx=6)
        gain_frame.columnconfigure(1, weight=1)

        # Quick Calibrated Test Buttons
        test_lbl = tk.Label(
            sec4,
            text="1-Click Hardware Test (Your Calibrated Colors):",
            font=("Segoe UI", 8),
            bg="#18181b",
            fg="#a1a1aa",
        )
        test_lbl.pack(pady=(2, 1))

        calib_btns_row = tk.Frame(sec4, bg="#18181b")
        calib_btns_row.pack(fill="x", padx=6, pady=2)

        tk.Button(
            calib_btns_row, text="True White", bg="#ffffff", fg="#000000", font=("Segoe UI", 8, "bold"),
            relief="flat", command=lambda: set_color_direct(255, 58, 48),
        ).pack(side="left", padx=2, expand=True, fill="x")

        tk.Button(
            calib_btns_row, text="Pink (User)", bg="#ec4899", fg="#ffffff", font=("Segoe UI", 8, "bold"),
            relief="flat", command=lambda: set_color_direct(205, 0, 25),
        ).pack(side="left", padx=2, expand=True, fill="x")

        tk.Button(
            calib_btns_row, text="Yellow (User)", bg="#eab308", fg="#000000", font=("Segoe UI", 8, "bold"),
            relief="flat", command=lambda: set_color_direct(207, 48, 0),
        ).pack(side="left", padx=2, expand=True, fill="x")

        tk.Button(
            calib_btns_row, text="Violet (User)", bg="#a855f7", fg="#ffffff", font=("Segoe UI", 8, "bold"),
            relief="flat", command=lambda: set_color_direct(203, 0, 72),
        ).pack(side="left", padx=2, expand=True, fill="x")

        # Primary Pinout sequence
        order_row = tk.Frame(sec4, bg="#18181b")
        order_row.pack(fill="x", padx=8, pady=(4, 6))

        tk.Label(order_row, text="Pinout:", bg="#18181b", fg="#d4d4d8", font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 4))
        order_var = tk.StringVar(value=self.state.color_order)
        for o_id in ["RGB", "BGR", "GRB", "RBG", "BRG"]:
            rb = tk.Radiobutton(
                order_row,
                text=o_id,
                value=o_id,
                variable=order_var,
                bg="#18181b",
                fg="#ffffff",
                selectcolor="#27272a",
                activebackground="#18181b",
                activeforeground="#ffffff",
                command=lambda o=o_id: setattr(self.state, "color_order", o),
            )
            rb.pack(side="left", padx=3)

        root.protocol("WM_DELETE_WINDOW", lambda: root.withdraw())
        root.mainloop()
        self._is_open = False
