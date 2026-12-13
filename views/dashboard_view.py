"""Écran principal : tableau de bord + visualisation de l'ascenseur."""
from datetime import datetime

import customtkinter as ctk

import config
from models.enums import Direction
from views import theme
from views.elevator_canvas import ElevatorCanvas
from views.widgets import Card, StatCard, cfg

DIR_ICON = {Direction.UP: "▲ Montée", Direction.DOWN: "▼ Descente", Direction.IDLE: "■ Arrêt"}


class DashboardView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- visualisation ---------------------------------------------------
        left = Card(self, "Visualisation en temps réel")
        left.grid(row=0, column=0, sticky="ns", padx=(0, 14), pady=0)
        self.canvas = ElevatorCanvas(left, width=330)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=10)

        # --- colonne de droite ---------------------------------------------------
        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure((0, 1, 2), weight=1, uniform="c")
        right.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(right, text="Tableau de bord", font=theme.font(26, True), anchor="w").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        self.c_floor = StatCard(right, "Étage actuel")
        self.c_dir = StatCard(right, "Direction")
        self.c_doors = StatCard(right, "Portes")
        self.c_pending = StatCard(right, "Appels en attente")
        self.c_mode = StatCard(right, "Mode")
        self.c_sim = StatCard(right, "Simulation")
        for i, card in enumerate((self.c_floor, self.c_dir, self.c_doors,
                                  self.c_pending, self.c_mode, self.c_sim)):
            card.grid(row=1 + i // 3, column=i % 3, sticky="nsew", padx=5, pady=5)

        # état détaillé
        self.state_card = Card(right, "État de la cabine")
        self.state_card.grid(row=3, column=0, columnspan=3, sticky="nsew", padx=5, pady=5)
        self.state_card.grid_rowconfigure(2, weight=1)
        self.state_label = ctk.CTkLabel(self.state_card, text="", font=theme.font(14), anchor="w",
                                        justify="left", text_color=theme.TEXT)
        self.state_label.pack(fill="x", padx=16, pady=(4, 6))
        ctk.CTkLabel(self.state_card, text="Journal des événements", font=theme.font(11, True),
                     text_color=theme.MUTED, anchor="w").pack(fill="x", padx=16)
        self.log = ctk.CTkTextbox(self.state_card, fg_color=theme.PANEL2, font=theme.font(12),
                                  corner_radius=10, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        for level, color in theme.LEVEL_COLORS.items():
            self.log._textbox.tag_configure(level, foreground=color)

    def append_log(self, text: str, level: str = "info") -> None:
        stamp = self.app.clock.now().strftime("%H:%M:%S")
        box = self.log._textbox
        self.log.configure(state="normal")
        box.insert("end", f"{stamp}  {text}\n", level)
        if int(box.index("end-1c").split(".")[0]) > 300:
            box.delete("1.0", "50.0")
        self.log.configure(state="disabled")
        box.see("end")

    def refresh(self, snap: dict) -> None:
        emergency = snap["mode"].name == "EMERGENCY"
        self.c_floor.set(snap["floor_label"], theme.CYAN)
        self.c_dir.set(DIR_ICON[snap["direction"]], theme.GREEN if snap["direction"] != Direction.IDLE else theme.TEXT)
        self.c_doors.set(snap["doors"].value, theme.AMBER if snap["doors"].name != "CLOSED" else theme.TEXT)
        self.c_pending.set(str(snap["pending"]), theme.AMBER if snap["pending"] else theme.TEXT)
        self.c_mode.set("URGENCE" if emergency else "Normal", theme.RED if emergency else theme.GREEN)
        self.c_sim.set("En marche" if snap["running"] else "Arrêtée", theme.GREEN if snap["running"] else theme.AMBER)
        lines = [f"Cabine : {snap['state'].value}"]
        n = snap["n_passengers"]
        if n:
            dests = sorted(p.destination for p in snap["passengers"] if p.destination is not None)
            dest_txt = ", ".join(config.FLOOR_LABELS[d] for d in dests) or "aucune"
            waiting = snap["n_awaiting"]
            lines.append(f"Passagers à bord : {n}" + (f" ({waiting} en attente de choix)" if waiting else "")
                         + f" — destinations : {dest_txt}")
        else:
            lines.append("Passagers à bord : aucun")
        if snap["auto_target"] is not None:
            lines.append(f"Repositionnement automatique vers : {config.FLOOR_LABELS[snap['auto_target']]}")
        lines.append(f"Heure simulée : {config.WEEKDAYS_FR[snap['clock'].weekday()]} {snap['clock'].strftime('%d/%m/%Y %H:%M:%S')}  (×{snap['clock_speed']:g})")
        cfg(self.state_label, text="\n".join(lines))
