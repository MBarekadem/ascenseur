"""Espace administrateur : surveillance, appels, historique, statistiques, ML, caméra/urgence."""
import time
from datetime import datetime

import customtkinter as ctk
import numpy as np
from PIL import Image
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

import config
from statistics.charts import draw_probabilities, draw_statistics
from views import theme
from views.dashboard_view import DIR_ICON
from views.widgets import Card, StatCard, cfg, fill_tree, make_tree

STATUS_FR = {"en_attente": "En attente", "traite": "Traité", "annule": "Annulé", "suspendu": "Suspendu"}
TYPE_FR = {"externe": "Externe", "interne": "Interne", "urgence": "Urgence"}
SENS = {"haut": "▲ Haut", "bas": "▼ Bas"}
TABS = ["Surveillance", "Appels",  "Statistiques", "Machine Learning", "Caméra & Urgence", "Aperçu caméra"]


def fl(floor):
    return config.FLOOR_LABELS[floor] if floor is not None else "—"


class AdminView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.admin, self.ml = app.admin, app.ml
        self._dirty = True
        self._last_load: dict[str, float] = {}
        self._frame = 0
        self._preview_job = None
        self._preview_img = None
        app.bus.subscribe("data_changed", lambda **_: setattr(self, "_dirty", True))

        ctk.CTkLabel(self, text="Espace administrateur", font=theme.font(26, True), anchor="w").pack(fill="x", pady=(0, 6))
        self.tabs = ctk.CTkTabview(self, fg_color=theme.PANEL, segmented_button_selected_color=theme.CYAN_DARK,
                                   segmented_button_unselected_color=theme.PANEL2, corner_radius=14,
                                   command=self._on_tab)
        self.tabs.pack(fill="both", expand=True)
        for t in TABS:
            self.tabs.add(t)
        self._build_monitor(self.tabs.tab("Surveillance"))
        self._build_calls(self.tabs.tab("Appels"))
        self._build_stats(self.tabs.tab("Statistiques"))
        self._build_camera(self.tabs.tab("Caméra & Urgence"))
        self._build_preview(self.tabs.tab("Aperçu caméra"))

    # ==========================================================================
    # Construction des onglets
    # ==========================================================================
    def _build_monitor(self, tab):
        tab.grid_columnconfigure((0, 1, 2), weight=1, uniform="m")
        self.m_cards = {}
        for i, key in enumerate(("Étage", "Direction", "Portes", "Appels en attente", "Mode", "État cabine")):
            card = StatCard(tab, key)
            card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=6, pady=6)
            self.m_cards[key] = card

        clk = Card(tab, "Horloge simulée (démonstration du ML et de l'analyse quotidienne)")
        clk.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)
        row = ctk.CTkFrame(clk, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=8)
        self.wd_var = ctk.StringVar(value=config.WEEKDAYS_FR[datetime.now().weekday()])
        ctk.CTkOptionMenu(row, values=config.WEEKDAYS_FR, variable=self.wd_var, width=120).pack(side="left", padx=4)
        self.time_entry = ctk.CTkEntry(row, width=80, placeholder_text="HH:MM")
        self.time_entry.insert(0, "08:00")
        self.time_entry.pack(side="left", padx=4)
        ctk.CTkButton(row, text="Appliquer", width=90, command=self._apply_clock).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Heure réelle", width=100, fg_color=theme.PANEL2, command=self._reset_clock).pack(side="left", padx=4)
        row2 = ctk.CTkFrame(clk, fg_color="transparent")
        row2.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkLabel(row2, text="Vitesse du temps :", text_color=theme.MUTED).pack(side="left", padx=4)
        self.speed_seg = ctk.CTkSegmentedButton(row2, values=["×1", "×60", "×600", "×3600"],
                                                command=lambda v: self.admin.set_speed(float(v[1:])))
        self.speed_seg.set("×1")
        self.speed_seg.pack(side="left", padx=6)
        self.clock_msg = ctk.CTkLabel(clk, text="", font=theme.font(12), text_color=theme.AMBER, anchor="w")
        self.clock_msg.pack(fill="x", padx=18, pady=(0, 10))

        info = Card(tab, "Passager & caméra")
        info.grid(row=2, column=2, sticky="nsew", padx=6, pady=6)
        self.m_info = ctk.CTkLabel(info, text="", font=theme.font(13), justify="left", anchor="nw", text_color=theme.TEXT)
        self.m_info.pack(fill="both", padx=16, pady=10)

    def _build_calls(self, tab):
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.pack(fill="x", pady=(2, 6))
        ctk.CTkLabel(bar, text="Filtrer par statut :", text_color=theme.MUTED).pack(side="left", padx=6)
        self.call_filter = ctk.CTkOptionMenu(bar, values=["Tous", "En attente", "Traité", "Annulé", "Suspendu"],
                                             width=130, command=lambda _: self._load_calls())
        self.call_filter.pack(side="left")
        ctk.CTkButton(bar, text="Actualiser", width=100, command=self._load_calls).pack(side="right", padx=6)
        frame, self.calls_tree = make_tree(tab, [
            ("id", "N°", 50), ("type", "Type", 80), ("orig", "Départ", 70), ("sens", "Sens", 70), ("dest", "Destination", 90),
            ("date", "Date et heure", 150), ("status", "Statut", 100), ("wait", "Attente (s)", 90),
            ("presence", "Présence", 80), ("src", "Source", 70)], height=14)
        frame.pack(fill="both", expand=True)

    def _build_history(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="h")
        tab.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(tab, text="Déplacements", font=theme.font(13, True), text_color=theme.MUTED).grid(row=0, column=0, sticky="w", padx=8)
        ctk.CTkLabel(tab, text="Journal des événements", font=theme.font(13, True), text_color=theme.MUTED).grid(row=0, column=1, sticky="w", padx=8)
        f1, self.moves_tree = make_tree(tab, [("id", "N°", 40), ("from", "Départ", 60), ("to", "Arrivée", 60),
                                              ("date", "Date et heure", 140), ("dur", "Durée (s)", 70),
                                              ("dir", "Sens", 80), ("kind", "Type", 70)], height=14)
        f1.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
        f2, self.hist_tree = make_tree(tab, [("ts", "Date et heure", 140), ("details", "Événement", 320)], height=14)
        f2.grid(row=1, column=1, sticky="nsew", padx=6, pady=4)

    def _build_stats(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        kp = ctk.CTkFrame(tab, fg_color="transparent")
        kp.grid(row=0, column=0, sticky="ew")
        kp.grid_columnconfigure((0, 1, 2, 3, 4), weight=1, uniform="k")
        self.kpis = {}
        for i, k in enumerate(("Appels totaux", "Traités", "Annulés", "Attente moyenne", "Déplacements")):
            c = StatCard(kp, k)
            c.grid(row=0, column=i, sticky="nsew", padx=4, pady=4)
            self.kpis[k] = c
        ctk.CTkButton(kp, text="↻", width=36, command=self._load_stats).grid(row=0, column=5, padx=4)
        self.stats_fig = Figure(figsize=(10, 5), dpi=100)
        self.stats_canvas = FigureCanvasTkAgg(self.stats_fig, master=tab)
        self.stats_canvas.get_tk_widget().grid(row=1, column=0, sticky="nsew", pady=(6, 0))

    def _build_ml(self, tab):
        tab.grid_columnconfigure(0, weight=0)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(tab, fg_color="transparent", width=360)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        pc = Card(left, "Prédiction actuelle")
        pc.pack(fill="x", pady=4)
        self.ml_floor = ctk.CTkLabel(pc, text="—", font=theme.font(40, True), text_color=theme.CYAN)
        self.ml_floor.pack(pady=(4, 0))
        self.ml_detail = ctk.CTkLabel(pc, text="", font=theme.font(12), text_color=theme.MUTED, justify="center")
        self.ml_detail.pack(pady=(0, 10))
        sc = Card(left, "Statistiques d'apprentissage")
        sc.pack(fill="x", pady=4)
        self.ml_stats = ctk.CTkLabel(sc, text="", font=theme.font(12), justify="left", anchor="w", wraplength=330)
        self.ml_stats.pack(fill="x", padx=16, pady=(4, 12))
        ac = Card(left, "Positionnement automatique")
        ac.pack(fill="x", pady=4)
        self.auto_var = ctk.BooleanVar(value=self.ml.auto_enabled)
        ctk.CTkSwitch(ac, text="Activé", variable=self.auto_var,
                      command=lambda: self.ml.set_auto_enabled(self.auto_var.get())).pack(anchor="w", padx=16, pady=(6, 2))
        self.ml_auto = ctk.CTkLabel(ac, text="", font=theme.font(12), text_color=theme.MUTED, justify="left",
                                    anchor="w", wraplength=330)
        self.ml_auto.pack(fill="x", padx=16, pady=(0, 12))
        bc = Card(left, "Actions")
        bc.pack(fill="x", pady=4)
        for text, cmd in (("Réentraîner le modèle maintenant", self._train),
                          (f"Charger des données de test (21 jours)", self._load_test),
                          ("Supprimer les données de test", self._clear_test)):
            ctk.CTkButton(bc, text=text, command=cmd, fg_color=theme.PANEL2, hover_color=theme.CYAN_DARK).pack(fill="x", padx=14, pady=4)
        self.ml_msg = ctk.CTkLabel(bc, text="", font=theme.font(12), text_color=theme.AMBER, wraplength=330, justify="left")
        self.ml_msg.pack(fill="x", padx=14, pady=(2, 10))

        right = ctk.CTkFrame(tab, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure((0, 2), weight=1)
        self.ml_fig = Figure(figsize=(6, 3), dpi=100)
        self.ml_canvas = FigureCanvasTkAgg(self.ml_fig, master=right)
        self.ml_canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
        ctk.CTkLabel(right, text="Étages les plus fréquentés par jour et période", font=theme.font(12, True),
                     text_color=theme.MUTED, anchor="w").grid(row=1, column=0, sticky="w", padx=6, pady=(6, 0))
        f, self.top_tree = make_tree(right, [("d", "Jour", 100), ("p", "Période", 100), ("f", "Étage", 70),
                                             ("n", "Demandes", 80)], height=7)
        f.grid(row=2, column=0, sticky="nsew")

    def _build_camera(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="c")
        tab.grid_rowconfigure(1, weight=1)
        cam = Card(tab, "Caméra")
        cam.grid(row=0, column=0, sticky="nsew", padx=6, pady=4)
        self.cam_label = ctk.CTkLabel(cam, text="", font=theme.font(13), justify="left", anchor="w", wraplength=380)
        self.cam_label.pack(fill="x", padx=16, pady=(4, 6))
        r = ctk.CTkFrame(cam, fg_color="transparent")
        r.pack(padx=12, pady=(0, 6))
        ctk.CTkButton(r, text="Caméra réelle", width=140, command=self._use_real).pack(side="left", padx=4)
        ctk.CTkButton(r, text="Mode simulation", width=140, fg_color=theme.PANEL2, command=self._use_sim).pack(side="left", padx=4)
        ctk.CTkLabel(cam, text="Aucune image n'est enregistrée : analyse en mémoire uniquement.",
                     font=theme.font(10), text_color=theme.MUTED).pack(pady=(0, 10))

        sim = Card(tab, "Simulation de la caméra")
        sim.grid(row=0, column=1, sticky="nsew", padx=6, pady=4)
        self.sim_present = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(sim, text="Personne présente devant la caméra", variable=self.sim_present,
                      command=lambda: self.admin.set_simulated_presence(self.sim_present.get())).pack(anchor="w", padx=16, pady=(6, 6))
        r2 = ctk.CTkFrame(sim, fg_color="transparent")
        r2.pack(padx=12, pady=(0, 12), anchor="w")
        ctk.CTkButton(r2, text="Présenter le QR valide", width=170, fg_color=theme.GREEN, text_color="#032b1d",
                      hover_color="#10b981", command=lambda: self.admin.inject_qr(True)).pack(side="left", padx=4)
        ctk.CTkButton(r2, text="QR invalide", width=110, fg_color=theme.PANEL2,
                      command=lambda: self.admin.inject_qr(False)).pack(side="left", padx=4)

        box = ctk.CTkFrame(tab, fg_color="transparent")
        box.grid(row=1, column=0, columnspan=2, sticky="nsew")
        box.grid_columnconfigure((0, 1), weight=1, uniform="e")
        box.grid_rowconfigure(1, weight=1)
        self.emerg_status = ctk.CTkLabel(box, text="", font=theme.font(13, True), anchor="w")
        self.emerg_status.grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        f1, self.emerg_tree = make_tree(box, [("ts", "Date", 130), ("floor", "Étage", 55), ("qr", "QR", 50),
                                              ("status", "Statut", 80), ("dest", "Dest.", 55), ("det", "Détails", 170)], height=8)
        f1.grid(row=1, column=0, sticky="nsew", padx=6)
        f2, self.pres_tree = make_tree(box, [("ts", "Date", 130), ("floor", "Étage", 55), ("ratio", "Ratio", 60),
                                             ("ok", "Présence", 75), ("src", "Source", 80)], height=8)
        f2.grid(row=1, column=1, sticky="nsew", padx=6)

    def _build_preview(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=0)
        tab.grid_rowconfigure(0, weight=1)
        box = Card(tab, "Aperçu en direct")
        box.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=4)
        self.preview_label = ctk.CTkLabel(box, text="Aperçu désactivé.\nActivez l'interrupteur à droite.",
                                          font=theme.font(14), text_color=theme.MUTED, fg_color="#05080f",
                                          corner_radius=12, width=580, height=440)
        self.preview_label.pack(padx=16, pady=14)
        side = ctk.CTkFrame(tab, fg_color="transparent", width=330)
        side.grid(row=0, column=1, sticky="ns", pady=4)
        side.grid_propagate(False)
        c1 = Card(side, "Aperçu")
        c1.pack(fill="x", pady=(0, 8))
        self.preview_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(c1, text="Afficher l'aperçu caméra", variable=self.preview_var,
                      command=self._sync_preview).pack(anchor="w", padx=16, pady=(8, 4))
        ctk.CTkLabel(c1, text="Confidentialité : l'image reste en mémoire, jamais enregistrée.\n"
                              "L'analyse (visages, QR) ne tourne que lorsque l'aperçu est affiché.",
                     font=theme.font(10), text_color=theme.MUTED, justify="left", wraplength=290,
                     anchor="w").pack(fill="x", padx=16, pady=(0, 10))
        c2 = Card(side, "Détection")
        c2.pack(fill="x", pady=8)
        self.pv_mode = ctk.CTkLabel(c2, text="", font=theme.font(12), justify="left", anchor="w", wraplength=290)
        self.pv_mode.pack(fill="x", padx=16, pady=(4, 2))
        self.pv_info = ctk.CTkLabel(c2, text="—", font=theme.font(13, True), justify="left", anchor="w",
                                    wraplength=290)
        self.pv_info.pack(fill="x", padx=16, pady=(0, 10))
        c3 = Card(side, "Source")
        c3.pack(fill="x", pady=8)
        r = ctk.CTkFrame(c3, fg_color="transparent")
        r.pack(padx=12, pady=(6, 4))
        ctk.CTkButton(r, text="Caméra réelle", width=130, command=self._use_real).pack(side="left", padx=4)
        ctk.CTkButton(r, text="Simulation", width=110, fg_color=theme.PANEL2, command=self._use_sim).pack(side="left", padx=4)
        self.pv_sim_present = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(c3, text="(simulation) personne présente", variable=self.pv_sim_present,
                      command=lambda: self.admin.set_simulated_presence(self.pv_sim_present.get())
                      ).pack(anchor="w", padx=16, pady=4)
        r2 = ctk.CTkFrame(c3, fg_color="transparent")
        r2.pack(padx=12, pady=(2, 10), anchor="w")
        ctk.CTkButton(r2, text="QR valide", width=110, fg_color=theme.GREEN, text_color="#032b1d",
                      hover_color="#10b981", command=lambda: self.admin.inject_qr(True)).pack(side="left", padx=4)
        ctk.CTkButton(r2, text="QR invalide", width=110, fg_color=theme.PANEL2,
                      command=lambda: self.admin.inject_qr(False)).pack(side="left", padx=4)

    # ----- aperçu caméra ------------------------------------------------------------
    def _sync_preview(self):
        """Démarre/arrête l'aperçu selon l'onglet visible et l'interrupteur."""
        want = (self.preview_var.get() and self.tabs.get() == "Aperçu caméra" and self.winfo_ismapped())
        self.admin.set_preview(want)
        if want and self._preview_job is None:
            self._preview_tick()
        elif not want:
            if self._preview_job is not None:
                self.after_cancel(self._preview_job)
                self._preview_job = None
            self._preview_img = None
            self.preview_label.configure(image=None, text="Aperçu désactivé.\nActivez l'interrupteur à droite.")

    def _preview_tick(self):
        self._preview_job = None
        if not (self.preview_var.get() and self.tabs.get() == "Aperçu caméra" and self.winfo_ismapped()):
            self._sync_preview()
            return
        frame, info = self.admin.camera_preview()
        if frame is not None:
            h, w = frame.shape[:2]
            size = (560, int(560 * h / w))
            rgb = np.ascontiguousarray(frame[:, :, ::-1])
            img = ctk.CTkImage(light_image=Image.fromarray(rgb), dark_image=Image.fromarray(rgb), size=size)
            self._preview_img = img                      # on garde une référence
            self.preview_label.configure(image=img, text="")
            qr = info.get("qr_valid")
            qr_txt = "QR valide ✔" if qr else ("QR invalide ✘" if qr is False else "aucun QR")
            self.pv_info.configure(text=f"Visages détectés : {info.get('faces', 0)}\n{qr_txt}")
        else:
            self.preview_label.configure(image=None, text="Aucune image disponible…")
        self._preview_job = self.after(70, self._preview_tick)

    # ==========================================================================
    # Actions
    # ==========================================================================
    def _apply_clock(self):
        try:
            hh, mm = self.time_entry.get().strip().split(":")
            hh, mm = int(hh), int(mm)
            if not (0 <= hh < 24 and 0 <= mm < 60):
                raise ValueError
        except ValueError:
            self.clock_msg.configure(text="Format invalide : utilisez HH:MM (ex. 08:00)")
            return
        self.admin.set_clock(config.WEEKDAYS_FR.index(self.wd_var.get()), hh, mm)
        self.clock_msg.configure(text=f"Horloge réglée sur {self.wd_var.get()} {hh:02d}:{mm:02d}")

    def _reset_clock(self):
        self.admin.reset_clock()
        self.speed_seg.set("×1")
        self.clock_msg.configure(text="Horloge remise à l'heure réelle")

    def _train(self):
        r = self.ml.train()
        self.ml_msg.configure(text=r.message + (f" — précision {r.accuracy:.0%}" if r.accuracy is not None else ""))
        self._load_ml()

    def _load_test(self):
        n = self.admin.load_test_data(21)
        self.ml_msg.configure(text=f"{n} appels de test générés. Cliquez sur « Réentraîner ».")

    def _clear_test(self):
        n = self.admin.clear_test_data()
        self.ml_msg.configure(text=f"{n} appels de test supprimés.")

    def _use_real(self):
        self.cam_label.configure(text=self.admin.use_real_camera())

    def _use_sim(self):
        self.cam_label.configure(text=self.admin.use_simulated_camera())

    # ==========================================================================
    # Chargement des données
    # ==========================================================================
    def _due(self, key: str, interval: float) -> bool:
        now = time.monotonic()
        if now - self._last_load.get(key, 0) >= interval:
            self._last_load[key] = now
            return True
        return False

    def _load_calls(self):
        label = self.call_filter.get()
        status = {v: k for k, v in STATUS_FR.items()}.get(label)
        rows = [(r["id"], TYPE_FR[r["call_type"]], fl(r["origin_floor"]), SENS.get(r["direction"], "—"),
                 fl(r["dest_floor"]), r["created_at"],
                 STATUS_FR[r["status"]], "—" if r["wait_seconds"] is None else f"{r['wait_seconds']:.1f}",
                 "oui" if r["presence_verified"] else "non", "test" if r["source"] == "test" else "réel")
                for r in self.admin.calls_rows(status=status)]
        fill_tree(self.calls_tree, rows)

    def _load_history(self):
        fill_tree(self.moves_tree, [(r["id"], fl(r["from_floor"]), fl(r["to_floor"]), r["started_at"],
                                     f"{r['duration_s']:.1f}", "Montée" if r["direction"] == "montee" else "Descente",
                                     r["kind"]) for r in self.admin.movements_rows()])
        fill_tree(self.hist_tree, [(r["ts"], r["details"]) for r in self.admin.history_rows()])

    def _load_stats(self):
        s = self.admin.stats()
        self.kpis["Appels totaux"].set(str(s.total_calls))
        self.kpis["Traités"].set(str(s.done_calls), theme.GREEN)
        self.kpis["Annulés"].set(str(s.cancelled_calls), theme.RED if s.cancelled_calls else theme.TEXT)
        self.kpis["Attente moyenne"].set("—" if s.avg_wait != s.avg_wait else f"{s.avg_wait:.1f} s", theme.AMBER)
        self.kpis["Déplacements"].set(str(s.movements), theme.CYAN)
        draw_statistics(self.stats_fig, s)
        self.stats_canvas.draw_idle()

    def _load_ml(self):
        a = self.ml.data_status()
        r = self.ml.last_report
        meta = self.ml.predictor.meta
        lines = [f"Opérations collectées : {a.n_samples}", f"Jours distincts : {a.n_days}",
                 f"Étages observés : {a.n_floors}", f"Statut des données : {a.message}"]
        if self.ml.predictor.is_ready:
            acc = meta.get("accuracy")
            lines += ["", "Modèle : Random Forest (entraîné)",
                      f"Dernier entraînement : {meta.get('trained_at').strftime('%d/%m/%Y %H:%M') if meta.get('trained_at') else '—'}",
                      f"Échantillons utilisés : {meta.get('n_samples', '—')}",
                      f"Précision (test 20 %) : {acc:.0%}" if acc is not None else "Précision : non évaluée"]
        else:
            lines += ["", "Modèle : non entraîné — aucune prédiction n'est produite."]
        self.ml_stats.configure(text="\n".join(lines))
        self.ml.refresh_prediction()
        draw_probabilities(self.ml_fig, self.ml.prediction)
        self.ml_canvas.draw_idle()
        t = self.ml.top_floors_table()
        fill_tree(self.top_tree, [tuple(x) for x in t.itertuples(index=False)])

    def _load_camera(self):
        fill_tree(self.emerg_tree, [(r["ts"], fl(r["floor"]), "✔" if r["qr_valid"] else "✘", r["status"],
                                     fl(r["dest_floor"]), r["details"] or "") for r in self.admin.emergency_rows()])
        fill_tree(self.pres_tree, [(r["ts"], fl(r["floor"]), f"{r['ratio']:.0%}", "oui" if r["detected"] else "non",
                                    r["source"]) for r in self.admin.presence_rows()])

    def _on_tab(self):
        self._load_current(force=True)
        self._sync_preview()

    def on_show(self):
        self._load_current(force=True)
        self.after(100, self._sync_preview)

    def _load_current(self, force: bool = False):
        tab = self.tabs.get()
        interval = 0 if force else {"Appels": 1.0, "Historique": 1.5, "Statistiques": 4.0,
                                    "Machine Learning": 4.0, "Caméra & Urgence": 1.5}.get(tab, 99)
        if not force and not self._dirty:
            return
        if not self._due(tab, interval):
            return
        loader = {"Appels": self._load_calls, "Historique": self._load_history, "Statistiques": self._load_stats,
                  "Machine Learning": self._load_ml, "Caméra & Urgence": self._load_camera}.get(tab)
        if loader:
            loader()

    # ==========================================================================
    # Rafraîchissement (~5 Hz)
    # ==========================================================================
    def refresh(self, snap: dict):
        self._frame += 1
        tab = self.tabs.get()
        if tab == "Surveillance":
            emergency = snap["mode"].name == "EMERGENCY"
            self.m_cards["Étage"].set(snap["floor_label"], theme.CYAN)
            self.m_cards["Direction"].set(DIR_ICON[snap["direction"]])
            self.m_cards["Portes"].set(snap["doors"].value)
            self.m_cards["Appels en attente"].set(str(snap["pending"]), theme.AMBER if snap["pending"] else theme.TEXT)
            self.m_cards["Mode"].set("URGENCE" if emergency else "Normal", theme.RED if emergency else theme.GREEN)
            self.m_cards["État cabine"].set(snap["state"].value)
            cam = self.admin.camera_info()
            dests = sorted(p.destination for p in snap["passengers"] if p.destination is not None)
            lines = [f"Passagers : {snap['n_passengers']}" + (f" → {', '.join(fl(d) for d in dests)}" if dests else "")]
            lines.append(f"Caméra : {cam['mode']}  ({cam['status']})")
            lines.append(f"Urgence : {'ACTIVE' if emergency else 'inactive'}")
            if snap["auto_target"] is not None:
                lines.append(f"Repositionnement auto → {fl(snap['auto_target'])}")
            cfg(self.m_info, text="\n".join(lines))
        elif tab == "Machine Learning":
            self._refresh_ml_labels()
            self._load_current()
        elif tab == "Aperçu caméra":
            cam = self.admin.camera_info()
            cfg(self.pv_mode, text=f"Mode : {cam['mode']}\n{cam['status']}")
        elif tab == "Caméra & Urgence":
            cam = self.admin.camera_info()
            cfg(self.cam_label, text=f"Mode : {cam['mode']}\n{cam['status']}")
            emergency = snap["mode"].name == "EMERGENCY"
            cfg(self.emerg_status, text="⚠ MODE URGENCE ACTIF" if emergency else "Mode urgence : inactif",
                text_color=theme.RED if emergency else theme.GREEN)
            self._load_current()
        else:
            self._load_current()
        self._dirty = False if self._frame % 5 == 0 else self._dirty

    def _refresh_ml_labels(self):
        pr = self.ml.prediction
        if pr is None:
            cfg(self.ml_floor, text="—", text_color=theme.MUTED)
            cfg(self.ml_detail, text="Données insuffisantes ou modèle non entraîné :\naucune prédiction affichée")
        else:
            cfg(self.ml_floor, text=config.FLOOR_LABELS[pr.floor], text_color=theme.CYAN)
            cfg(self.ml_detail, text=f"{config.WEEKDAYS_FR[pr.weekday]} à {pr.hour:02d}h\n"
                                     f"Confiance : {pr.probability:.0%}")
        cfg(self.ml_auto, text=f"Dernière décision : {self.ml.last_decision}")
