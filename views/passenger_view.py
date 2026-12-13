"""Espace passager : appels externes ▲/▼, cabine (destinations multiples), état des appels."""
import customtkinter as ctk
import numpy as np
from PIL import Image

import config
from models.enums import Direction
from views import theme
from views.dashboard_view import DIR_ICON
from views.elevator_canvas import ElevatorCanvas
from views.emergency_dialog import EmergencyDialog
from views.widgets import Card, cfg, fill_tree, make_tree

STATUS_FR = {"en_attente": "En attente", "traite": "Traité", "annule": "Annulé", "suspendu": "Suspendu"}
TYPE_FR = {"externe": "Externe", "interne": "Interne", "urgence": "Urgence"}
SENS = {"haut": "▲", "bas": "▼"}
ARROW = {Direction.UP: "▲", Direction.DOWN: "▼"}



class PassengerView(ctk.CTkFrame):
    def __init__(self, parent, app, window):
        super().__init__(parent, fg_color="transparent")
        self.app, self.window = app, window
        self.grid_columnconfigure((1, 2), weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._tick = 0
        self._tree_dirty = True

        left = Card(self, "Bâtiment")
        left.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        self.canvas = ElevatorCanvas(left, width=300)
        self.canvas.pack(fill="both", expand=True, padx=8, pady=8)

        # --- appels externes ▲ / ▼ ------------------------------------------------------
        mid = Card(self, "① Appeler l'ascenseur (depuis un étage)")
        mid.grid(row=0, column=1, sticky="nsew", padx=(0, 14))
        ctk.CTkLabel(mid, text="Choisissez le SENS souhaité : ▲ monter ou ▼ descendre. La caméra vérifie\n"
                               "votre présence 2 s avant de valider. Le temps affiché est l'attente estimée.",
                     font=theme.font(11), text_color=theme.MUTED, anchor="w", justify="left"
                     ).pack(fill="x", padx=16, pady=(2, 6))
        grid = ctk.CTkFrame(mid, fg_color="transparent")
        grid.pack(padx=10)
        self.call_buttons: dict[tuple, ctk.CTkButton] = {}
        for r, f in enumerate(range(config.NUM_FLOORS - 1, -1, -1)):          # 9 … 0
            ctk.CTkLabel(grid, text=config.FLOOR_LABELS[f], width=56, anchor="w",
                         font=theme.font(14, True)).grid(row=r, column=0, padx=(4, 8), pady=2)
            for col, (direction, symbol) in enumerate(((Direction.UP, "▲"), (Direction.DOWN, "▼")), start=1):
                if (direction == Direction.UP and f == config.MAX_FLOOR) or (direction == Direction.DOWN and f == 0):
                    continue                                                  # ni ▲ au dernier étage, ni ▼ au RDC
                b = ctk.CTkButton(grid, text=symbol, width=142, height=32, corner_radius=10,
                                  font=theme.font(12, True), fg_color=theme.PANEL2, hover_color=theme.CYAN_DARK,
                                  command=lambda fl=f, d=direction: self._call(fl, d))
                b.grid(row=r, column=col, padx=4, pady=2)
                self.call_buttons[(f, direction)] = b
        self.status = ctk.CTkLabel(mid, text="Prêt.", font=theme.font(13, True), text_color=theme.CYAN,
                                   wraplength=400, justify="left", anchor="w")
        self.status.pack(fill="x", padx=16, pady=(8, 2))
        self.progress = ctk.CTkProgressBar(mid, mode="determinate", height=6, progress_color=theme.CYAN)
        self.progress.pack(fill="x", padx=16)
        self.progress.set(0)
        self._progress_on = False
        frame, self.tree = make_tree(mid, [("id", "N°", 40), ("type", "Type", 65), ("orig", "Départ", 55),
                                           ("sens", "Sens", 40), ("dest", "Dest.", 50), ("status", "Statut", 85),
                                           ("wait", "Attente", 55)], height=4)
        frame.pack(fill="both", expand=True, padx=12, pady=(8, 10))


        
                # --- zone du poids -----------------------------------------------------------
        wz = ctk.CTkFrame(left, fg_color=theme.PANEL2, corner_radius=12)
        wz.pack(fill="x", padx=16, pady=(0, 8))
        self.weight_title = ctk.CTkLabel(wz, text="⚖ Poids : 0 / 300 kg", font=theme.font(13, True), anchor="w")
        self.weight_title.pack(fill="x", padx=12, pady=(8, 2))
        self.weight_bar = ctk.CTkProgressBar(wz, height=10, progress_color=theme.GREEN)
        self.weight_bar.set(0)
        self.weight_bar.pack(fill="x", padx=12)
        self.weight_msg = ctk.CTkLabel(wz, text="", font=theme.font(12, True), text_color=theme.RED,
                                       wraplength=300, justify="left", anchor="w")
        self.weight_msg.pack(fill="x", padx=12, pady=(4, 2))
        self.offload_btn = ctk.CTkButton(wz, text="🚪 Faire sortir un passager", height=30, state="disabled",
                                         fg_color=theme.RED_DARK, hover_color=theme.RED, command=self._offload)
        self.offload_btn.pack(fill="x", padx=12, pady=(2, 10))

        # --- cabine ---------------------------------------------------------------------
        right = Card(self, "② Dans la cabine")
        right.grid(row=0, column=2, sticky="nsew")
        disp = ctk.CTkFrame(right, fg_color="#05080f", corner_radius=14)
        disp.pack(fill="x", padx=16, pady=(6, 8))
        self.big_floor = ctk.CTkLabel(disp, text="RDC", font=theme.font(46, True), text_color=theme.CYAN)
        self.big_floor.pack(pady=(8, 0))
        self.big_info = ctk.CTkLabel(disp, text="", font=theme.font(13), text_color=theme.MUTED)
        self.big_info.pack(pady=(0, 10))
        self.hint = ctk.CTkLabel(right, text="", font=theme.font(12, True), wraplength=330, justify="left",
                                 anchor="w", text_color=theme.AMBER)
        self.hint.pack(fill="x", padx=16, pady=(0, 6))
        pad = ctk.CTkFrame(right, fg_color="transparent")
        pad.pack()
        self.dest_buttons = []
        order = list(range(config.NUM_FLOORS - 1, -1, -1))
        for i, f in enumerate(order):
            b = ctk.CTkButton(pad, text=config.FLOOR_LABELS[f], width=100, height=42, corner_radius=21,
                              font=theme.font(14, True), fg_color=theme.PANEL2, hover_color=theme.GREEN,
                              text_color_disabled="#4b5470", command=lambda fl=f: self._dest(fl))
            b.grid(row=i // 2, column=i % 2, padx=6, pady=3)
            self.dest_buttons.append((f, b))



        self._build_user_camera(right)
        ctk.CTkButton(right, text="⚠  URGENCE", height=42, fg_color=theme.RED_DARK, hover_color=theme.RED,
                      font=theme.font(14, True), command=self._emergency).pack(fill="x", padx=16, pady=(6, 10), side="bottom")

        app.bus.subscribe("data_changed", self._mark_dirty)
        # Démarrer automatiquement la caméra après la création complète de l'interface.
        self.after(300, self._start_user_camera)
    
    def _build_user_camera(self, parent):
        camera_card = Card(parent, "Surveillance caméra")
        camera_card.pack(fill="x", padx=12, pady=4)

        self.user_camera_label = ctk.CTkLabel(
            camera_card,
            text="Démarrage de la caméra...",
            fg_color="#05080f",
            text_color="gray",
            width=180,
            height=75,
            corner_radius=12
        )
        self.user_camera_label.pack(fill="x", padx=8, pady=(6, 3))

        self.user_camera_info = ctk.CTkLabel(
            camera_card,
            text="Initialisation...",
            font=theme.font(11)
        )
        self.user_camera_info.pack(pady=(0, 5))

        self._user_camera_job = None
        self._user_camera_img = None
        self._camera_running = False

    def _start_user_camera(self):
        if self._camera_running:
            return
        self._camera_running = True
        try:
            self.app.admin.set_preview(True)
            self._user_camera_tick()
        except Exception as exc:
            self._camera_running = False
            self.user_camera_label.configure(text="Caméra indisponible", image=None)
            self.user_camera_info.configure(text=str(exc))

    def _user_camera_tick(self):
        self._user_camera_job = None
        if not self._camera_running:
            return

        try:
            frame, info = self.app.admin.camera_preview()
            if frame is not None:
                h, w = frame.shape[:2]
                size = (180, max(1, int(180 * h / w)))
                rgb = np.ascontiguousarray(frame[:, :, ::-1])
                pil_image = Image.fromarray(rgb)
                img = ctk.CTkImage(
                    light_image=pil_image,
                    dark_image=pil_image,
                    size=size
                )
                self._user_camera_img = img
                self.user_camera_label.configure(image=img, text="")

                faces = info.get("faces", 0)
                qr = info.get("qr_valid")
                qr_text = (
                    "QR valide ✔" if qr is True
                    else "QR invalide ✘" if qr is False
                    else "Aucun QR"
                )
                self.user_camera_info.configure(
                    text=f"Visages détectés : {faces} | {qr_text}"
                )
            else:
                self.user_camera_label.configure(
                    image=None,
                    text="En attente de l'image caméra..."
                )
                self.user_camera_info.configure(text="Vérification en cours...")
        except Exception as exc:
            self.user_camera_label.configure(image=None, text="Erreur caméra")
            self.user_camera_info.configure(text=str(exc))

        if self._camera_running:
            self._user_camera_job = self.after(70, self._user_camera_tick)

    def _stop_user_camera(self):
        self._camera_running = False
        if self._user_camera_job is not None:
            try:
                self.after_cancel(self._user_camera_job)
            except Exception:
                pass
            self._user_camera_job = None
        try:
            self.app.admin.set_preview(False)
        except Exception:
            pass

    def destroy(self):
        self._stop_user_camera()
        super().destroy()

    def _mark_dirty(self, **_):
        self._tree_dirty = True

    # --- actions ---------------------------------------------------------------------
    def _call(self, floor: int, direction: Direction) -> None:
        self.app.passenger.call_from_floor(floor, direction, self._set_status)

    def _dest(self, floor: int) -> None:
        ok, msg = self.app.passenger.select_destination(floor)
        self._set_status(msg)
    
    def _offload(self) -> None:
        ok, msg = self.app.passenger.offload_passenger()
        self._set_status(msg)
    def _emergency(self) -> None:
        EmergencyDialog(self.window, self.app, self.app.snapshot()["floor"])

    def _set_status(self, text: str) -> None:
        cfg(self.status, text=text)

    # --- rafraîchissement (~5 Hz) ---------------------------------------------------
    def refresh(self, snap: dict) -> None:
        self._tick += 1
        checking = self.app.passenger.checking
        if checking is not None and not self._progress_on:
            self.progress.configure(mode="indeterminate")
            self.progress.start()
            self._progress_on = True
        elif checking is None and self._progress_on:
            self.progress.stop()
            self.progress.configure(mode="determinate")
            self.progress.set(0)
            self._progress_on = False
        cfg(self.status, text=self.app.passenger.status_text)

        marks = snap["marks"]
        for (f, direction), b in self.call_buttons.items():
            symbol = ARROW[direction]
            kind = (marks.get(f) or {}).get("up" if direction == Direction.UP else "down")
            if checking == (f, direction):
                color, info = theme.CYAN_DARK, "🎥 vérification…"
            elif kind == "pending":
                color, info = "#92400e", "⏳ en attente"
            elif kind == "suspended":
                color, info = "#4b5563", "⏸ suspendu"
            else:
                color = theme.PANEL2
                wait = self.app.estimate_wait(f, direction)
                if wait is None:
                    info = "⏸ urgence"
                elif f == snap["floor"] and snap["doors"].name != "CLOSED" and direction == self.app.engine.cabin.scan_dir:
                    info = "cabine ici"
                else:
                    info = f"≈ {wait:.0f} s"
            cfg(b, text=f"{symbol}   {info}", fg_color=color)

        # cabine
        cfg(self.big_floor, text=snap["floor_label"])
        cfg(self.big_info, text=f"{DIR_ICON[snap['direction']]}   •   Portes : {snap['doors'].value}   •   "
                                f"Passagers : {snap['n_passengers']}")
        valid = snap["valid_dests"]
        if snap["awaiting_destination"]:
            who = "Urgence : " if snap["has_emergency_passenger"] and any(
                p.emergency and p.destination is None for p in snap["passengers"]) else ""
            first = self.app.engine.awaiting()[0]
            way = {Direction.UP: " (vous montez ▲)", Direction.DOWN: " (vous descendez ▼)"}.get(first.direction, "")
            cfg(self.hint, text=f"{who}Choisissez votre étage{way} — {snap['select_timer']:.0f} s",
                text_color=theme.AMBER)
        elif snap["n_passengers"]:
            dests = sorted({p.destination for p in snap["passengers"] if p.destination is not None})
            cfg(self.hint, text="En route vers : " + ", ".join(config.FLOOR_LABELS[d] for d in dests),
                text_color=theme.GREEN)
        else:
            cfg(self.hint, text="Cabine vide : lancez un appel ▲ ou ▼ depuis un étage.", text_color=theme.MUTED)
        for f, b in self.dest_buttons:
            cfg(b, state="normal" if f in valid else "disabled")

        
        
        
        #poid
        total, mx = snap["total_weight"], snap["max_weight"]
        ratio, over = min(total / mx, 1.0), snap["overloaded"]
        cfg(self.weight_title, text=f"⚖ Poids : {total:.0f} / {mx:.0f} kg")
        self.weight_bar.set(ratio)
        cfg(self.weight_bar, progress_color=theme.RED if over else (theme.AMBER if ratio >= 0.8 else theme.GREEN))
        cfg(self.weight_msg, text="⚠ POIDS MAXIMAL ATTEINT — portes maintenues ouvertes. "
                                  "Une personne doit sortir." if over else "")
        cfg(self.offload_btn, state="normal" if over else "disabled")

        if self._tree_dirty and self._tick % 3 == 0:
            self._tree_dirty = False
            rows = [(r["id"], TYPE_FR[r["call_type"]], config.FLOOR_LABELS[r["origin_floor"]],
                     SENS.get(r["direction"], "—"),
                     config.FLOOR_LABELS[r["dest_floor"]] if r["dest_floor"] is not None else "—",
                     STATUS_FR[r["status"]], f"{r['wait_seconds']:.0f} s" if r["wait_seconds"] is not None else "—")
                    for r in self.app.admin.calls_rows(limit=30)]
            fill_tree(self.tree, rows)


