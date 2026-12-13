"""Fenêtre principale : navigation, bannière d'urgence, boucle de simulation."""
import logging
import time
import tkinter as tk

import customtkinter as ctk

import config
from core.event_bus import Events
from views import theme
from views.admin_view import AdminView
from views.passenger_view import PassengerView
from views.widgets import apply_tree_style, cfg

log = logging.getLogger(__name__)


class MainWindow(ctk.CTk):
    def __init__(self, app):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.app = app
        self.title(f"{config.APP_NAME} — Simulation d'un ascenseur intelligent")
        self.geometry("1380x820")
        self.minsize(1200, 740)
        self.configure(fg_color=theme.BG)
        apply_tree_style()

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()

        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=0, column=1, sticky="nsew", padx=18, pady=14)
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)

        self.banner = ctk.CTkLabel(self.content, text="⚠  MODE URGENCE ACTIVÉ — appels normaux suspendus  ⚠",
                                   font=theme.font(15, True), fg_color=theme.RED, text_color="white",
                                   corner_radius=10, height=36)
        self._banner_shown = False

        self.views = {
            "passenger": PassengerView(self.content, app, self),
            "admin": AdminView(self.content, app),
        }
        self.current = None
        self.show("passenger")
        for msg in app.startup_messages:
            self.after(500, lambda m=msg: self._on_message(text=m, level="warning"))
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._last = time.monotonic()
        self._frame = 0
        self.after(config.TICK_MS, self._tick)

    # --- construction ------------------------------------------------------------
    def _build_sidebar(self) -> None:
        sb = ctk.CTkFrame(self, width=230, fg_color=theme.SIDEBAR, corner_radius=0)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)
        logo = tk.Canvas(sb, width=190, height=64, bg=theme.SIDEBAR, highlightthickness=0)
        logo.pack(pady=(22, 4))
        logo.create_rectangle(6, 6, 46, 58, fill=theme.PANEL2, outline=theme.CYAN, width=2)
        logo.create_rectangle(10, 12, 26, 54, fill=theme.CYAN_DARK, outline="")
        logo.create_rectangle(27, 12, 42, 54, fill=theme.CYAN_DARK, outline="")
        logo.create_polygon(26, 22, 20, 30, 32, 30, fill="white", outline="")
        logo.create_text(58, 22, text="SMART", anchor="w", fill=theme.TEXT, font=(theme.FONT_FAMILY, 15, "bold"))
        logo.create_text(58, 44, text="ELEVATOR", anchor="w", fill=theme.CYAN, font=(theme.FONT_FAMILY, 15, "bold"))
        ctk.CTkLabel(sb, text="Simulation intelligente", font=theme.font(10), text_color=theme.MUTED).pack(pady=(0, 20))

        self.nav = {}
        for key, text in (("passenger", "🧍   Espace passager"),
                          ("admin", "🛠   Administrateur")):
            b = ctk.CTkButton(sb, text=text, anchor="w", height=44, corner_radius=10, font=theme.font(14),
                              fg_color="transparent", hover_color=theme.PANEL2, text_color=theme.TEXT,
                              command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=14, pady=3)
            self.nav[key] = b

        self.sim_btn = ctk.CTkButton(sb, text="⏸  Arrêter la simulation", height=42, corner_radius=10,
                                     font=theme.font(13, True), fg_color=theme.PANEL2, hover_color=theme.GRID,
                                     command=self._toggle_sim)
        self.sim_btn.pack(side="bottom", fill="x", padx=14, pady=(6, 18))
        self.mode_badge = ctk.CTkLabel(sb, text="MODE NORMAL", height=34, corner_radius=10, fg_color="#0d3b2e",
                                       text_color=theme.GREEN, font=theme.font(12, True))
        self.mode_badge.pack(side="bottom", fill="x", padx=14)
        self.clock_label = ctk.CTkLabel(sb, text="", font=theme.font(11), text_color=theme.MUTED)
        self.clock_label.pack(side="bottom", pady=(0, 10))

    # --- navigation ---------------------------------------------------------------
    def show(self, name: str) -> None:
        if self.current:
            self.views[self.current].grid_remove()
        self.current = name
        self.views[name].grid(row=1, column=0, sticky="nsew")
        for k, b in self.nav.items():
            b.configure(fg_color=theme.PANEL2 if k == name else "transparent")
        if hasattr(self.views[name], "on_show"):
            self.views[name].on_show()

    def _toggle_sim(self) -> None:
        self.app.toggle_simulation()

    
    # --- boucle de simulation ------------------------------------------------------------
    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(now - self._last, 0.1)
        self._last = now
        try:
            self.app.step(dt)
            snap = self.app.snapshot()
            view = self.views[self.current]
            if hasattr(view, "canvas"):
                view.canvas.update_state(snap)
            self._frame += 1
            if self._frame % 6 == 0:
                view.refresh(snap)
                self._refresh_chrome(snap)
        except Exception:  # noqa: BLE001 - la boucle ne doit jamais s'arrêter
            log.exception("Erreur dans la boucle de simulation")
        self.after(config.TICK_MS, self._tick)

    def _refresh_chrome(self, snap: dict) -> None:
        emergency = snap["mode"].name == "EMERGENCY"
        if emergency and not self._banner_shown:
            self.banner.grid(row=0, column=0, sticky="ew", pady=(0, 10))
            self._banner_shown = True
        elif not emergency and self._banner_shown:
            self.banner.grid_remove()
            self._banner_shown = False
        if emergency:
            cfg(self.banner, fg_color=theme.RED if int(time.monotonic() * 2) % 2 == 0 else "#991b1b")
        cfg(self.mode_badge, text="⚠ MODE URGENCE" if emergency else "MODE NORMAL",
            fg_color="#7f1d1d" if emergency else "#0d3b2e", text_color="white" if emergency else theme.GREEN)
        cfg(self.sim_btn, text="⏸  Arrêter la simulation" if snap["running"] else "▶  Démarrer la simulation")
        cfg(self.clock_label, text=f"{config.WEEKDAYS_FR[snap['clock'].weekday()][:3]} {snap['clock'].strftime('%d/%m  %H:%M:%S')}")

    def _on_close(self) -> None:
        self.app.shutdown()
        self.destroy()
