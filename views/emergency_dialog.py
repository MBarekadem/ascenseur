
"""Fenêtre de la procédure d'urgence (présence -> QR code -> activation)."""

import customtkinter as ctk
import numpy as np
from PIL import Image

import config
from views import theme


class EmergencyDialog(ctk.CTkToplevel):
    def __init__(self, parent, app, default_floor: int = 0):
        super().__init__(parent)

        self.app = app
        self._camera_job = None
        self._camera_img = None

        self.title("Appel d'urgence")
        self.geometry("520x720")
        self.configure(fg_color=theme.PANEL)
        self.transient(parent)
        self.resizable(False, False)

        ctk.CTkLabel(
            self,
            text="⚠  APPEL D'URGENCE",
            font=theme.font(22, True),
            text_color=theme.RED
        ).pack(pady=(15, 4))

        ctk.CTkLabel(
            self,
            text="Une personne doit être détectée par la caméra, puis présenter\n"
                 "le QR code d'urgence autorisé.",
            font=theme.font(12),
            text_color=theme.MUTED,
            justify="center"
        ).pack()

        # Sélection de l'étage
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=10)

        ctk.CTkLabel(
            row,
            text="Étage de la personne :",
            font=theme.font(13)
        ).pack(side="left", padx=8)

        self.floor_var = ctk.StringVar(
            value=config.FLOOR_LABELS[default_floor]
        )

        ctk.CTkOptionMenu(
            row,
            values=config.FLOOR_LABELS,
            variable=self.floor_var,
            width=100
        ).pack(side="left")

        # Zone de visualisation de la caméra
        self.camera_box = ctk.CTkFrame(
            self,
            fg_color=theme.PANEL2,
            corner_radius=12
        )
        self.camera_box.pack(padx=20, pady=8, fill="x")

        ctk.CTkLabel(
            self.camera_box,
            text="Visualisation de la caméra",
            font=theme.font(13, True),
            text_color=theme.MUTED
        ).pack(pady=(8, 5))

        self.camera_label = ctk.CTkLabel(
            self.camera_box,
            text="Initialisation de la caméra...",
            width=440,
            height=230,
            fg_color="#111827",
            corner_radius=8
        )
        self.camera_label.pack(padx=10, pady=5)

        self.camera_info = ctk.CTkLabel(
            self.camera_box,
            text="En attente de détection...",
            font=theme.font(11),
            text_color=theme.MUTED
        )
        self.camera_info.pack(pady=(3, 8))

        # État de la procédure
        self.status = ctk.CTkLabel(
            self,
            text="Prêt.",
            font=theme.font(13, True),
            wraplength=450,
            justify="center"
        )
        self.status.pack(pady=8)

        # Bouton de démarrage
        self.start_btn = ctk.CTkButton(
            self,
            text="Lancer la procédure d'urgence",
            fg_color=theme.RED,
            hover_color="#b91c1c",
            height=40,
            font=theme.font(14, True),
            command=self._start
        )
        self.start_btn.pack(pady=6, padx=30, fill="x")

        # Simulation de la caméra
        self.sim_box = ctk.CTkFrame(
            self,
            fg_color=theme.PANEL2,
            corner_radius=12
        )
        self.sim_box.pack(padx=20, pady=8, fill="x")

        ctk.CTkLabel(
            self.sim_box,
            text="Simulation de la caméra",
            font=theme.font(12, True),
            text_color=theme.MUTED
        ).pack(pady=(8, 2))

        self.present_var = ctk.BooleanVar(
            value=app.camera.sim.presence
        )

        ctk.CTkSwitch(
            self.sim_box,
            text="Une personne est devant la caméra",
            variable=self.present_var,
            command=lambda: app.admin.set_simulated_presence(
                self.present_var.get()
            )
        ).pack(pady=4)

        r = ctk.CTkFrame(
            self.sim_box,
            fg_color="transparent"
        )
        r.pack(pady=(2, 10))

        ctk.CTkButton(
            r,
            text="Présenter le QR valide",
            width=190,
            fg_color=theme.GREEN,
            text_color="#032b1d",
            hover_color="#10b981",
            command=lambda: app.admin.inject_qr(True)
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            r,
            text="QR invalide",
            width=120,
            fg_color=theme.PANEL,
            border_width=1,
            border_color=theme.GRID,
            command=lambda: app.admin.inject_qr(False)
        ).pack(side="left", padx=4)

        self._update_sim_visibility()

        self.protocol("WM_DELETE_WINDOW", self._close)

        # Activation et actualisation de l'aperçu
        try:
            self.app.admin.set_preview(True)
        except Exception:
            pass

        self.after(200, self.lift)
        self._camera_tick()

    def _camera_tick(self):
        """Actualise l'image de la caméra dans la fenêtre."""

        if not self.winfo_exists():
            return

        try:
            frame, info = self.app.admin.camera_preview()

            if frame is not None:
                # Conversion BGR vers RGB
                rgb = np.ascontiguousarray(frame[:, :, ::-1])
                image = Image.fromarray(rgb)

                # Redimensionnement pour respecter la zone d'affichage
                image.thumbnail((440, 230))

                self._camera_img = ctk.CTkImage(
                    light_image=image,
                    dark_image=image,
                    size=image.size
                )

                self.camera_label.configure(
                    image=self._camera_img,
                    text=""
                )
            else:
                self.camera_label.configure(
                    image=None,
                    text="Caméra indisponible"
                )

            # Informations de détection
            if info:
                faces = info.get("faces", 0)
                qr_valid = info.get("qr_valid", False)

                message = f"Personnes détectées : {faces}"

                if qr_valid:
                    message += "  |  QR code valide"
                    color = theme.GREEN
                else:
                    message += "  |  QR code en attente"
                    color = theme.MUTED

                self.camera_info.configure(
                    text=message,
                    text_color=color
                )

        except Exception as e:
            self.camera_info.configure(
                text=f"Erreur caméra : {e}",
                text_color=theme.RED
            )

        self._camera_job = self.after(70, self._camera_tick)

    def _update_sim_visibility(self):
        if self.app.camera.mode != "simulation":
            self.sim_box.pack_forget()

    def _start(self):
        floor = config.FLOOR_LABELS.index(
            self.floor_var.get()
        )

        self.start_btn.configure(state="disabled")
        self.app.emergency.start(floor, self._on_status)

    def _on_status(self, text: str, level: str):
        if not self.winfo_exists():
            return

        self.status.configure(
            text=text,
            text_color=theme.LEVEL_COLORS.get(level, theme.TEXT)
        )

        if level in ("danger", "warning", "success"):
            self.start_btn.configure(state="normal")

        if level == "success":
            self.after(1200, self._close)

    def _close(self):
        if self._camera_job is not None:
            self.after_cancel(self._camera_job)
            self._camera_job = None

        self.app.emergency.cancel()
        self.destroy()
