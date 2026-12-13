"""Animation de l'ascenseur avec Tkinter Canvas.

Le Canvas ne contient aucune logique : il dessine l'état du moteur (snapshot),
ce qui garantit une animation synchronisée avec la simulation réelle.
"""
import time
import tkinter as tk

import config
from models.enums import Direction
from views import theme

CALL_COLORS = {"pending": theme.AMBER, "suspended": "#6b7280"}


class ElevatorCanvas(tk.Canvas):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=theme.BG, highlightthickness=0, **kw)
        self._ready = False
        self._bg = theme.BG
        self._last_floor = None
        self._mark_cache: dict[int, tuple] = {}
        self.bind("<Configure>", self._on_resize)

    # --- construction statique -------------------------------------------------
    def _on_resize(self, event) -> None:
        if event.width > 50 and event.height > 50:
            self._build(event.width, event.height)

    def _build(self, w: int, h: int) -> None:
        self.delete("all")
        n = config.NUM_FLOORS
        self.n, self.top = n, 18
        self.fh = (h - 2 * self.top) / n
        left = 62
        self.sx0 = left + 8
        self.sw = max(70, min(150, w - left - 115))
        self.sx1 = self.sx0 + self.sw
        self.ix = self.sx1 + 34
        top, fh = self.top, self.fh

        self.shaft = self.create_rectangle(self.sx0, top, self.sx1, top + n * fh, fill=theme.SHAFT,
                                           outline=theme.GRID, width=2)
        for i in range(n + 1):
            y = top + i * fh
            self.create_line(10, y, w - 10, y, fill=theme.GRID)
        self.labels, self.ups, self.downs, self.dots = [], [], [], []
        ux, dx, ox = self.ix - 14, self.ix + 6, self.ix + 28
        for f in range(n):
            yc = self._yc(f)
            self.labels.append(self.create_text(34, yc, text=config.FLOOR_LABELS[f], fill=theme.MUTED,
                                                font=(theme.FONT_FAMILY, 11, "bold")))
            up_state = "normal" if f < n - 1 else "hidden"          # pas de ▲ au dernier étage
            dn_state = "normal" if f > 0 else "hidden"              # pas de ▼ au RDC
            self.ups.append(self.create_polygon(ux, yc - 8, ux - 7, yc + 4, ux + 7, yc + 4, fill=theme.PANEL2,
                                                outline=theme.GRID, width=2, state=up_state))
            self.downs.append(self.create_polygon(dx, yc + 8, dx - 7, yc - 4, dx + 7, yc - 4, fill=theme.PANEL2,
                                                  outline=theme.GRID, width=2, state=dn_state))
            self.dots.append(self.create_oval(ox - 6, yc - 6, ox + 6, yc + 6, fill=theme.PANEL2,
                                              outline=theme.GRID, width=2))
        self.create_text(self.ix - 4, top - 8, text="APPELS ▲▼  DEST.", fill=theme.MUTED,
                         font=(theme.FONT_FAMILY, 7, "bold"))

        # cabine (créée une fois, déplacée à chaque image)
        self.cabin_body = self.create_rectangle(0, 0, 1, 1, fill=theme.CABIN, outline="")
        self.figures = [(self.create_oval(0, 0, 1, 1, fill="#475569", outline="", state="hidden"),
                         self.create_oval(0, 0, 1, 1, fill="#475569", outline="", state="hidden"))
                        for _ in range(3)]
        self.door_l = self.create_rectangle(0, 0, 1, 1, fill=theme.DOOR, outline=theme.GRID)
        self.door_r = self.create_rectangle(0, 0, 1, 1, fill=theme.DOOR, outline=theme.GRID)
        self.cabin_outline = self.create_rectangle(0, 0, 1, 1, outline=theme.CYAN, width=3)
        self.led_bg = self.create_rectangle(0, 0, 1, 1, fill="#05080f", outline="")
        self.led = self.create_text(0, 0, text="", fill=theme.CYAN, font=(theme.FONT_FAMILY, 10, "bold"))
        self.banner = self.create_text(w / 2, 8, text="", fill=theme.RED, font=(theme.FONT_FAMILY, 9, "bold"))
        self._ready = True
        self._last_floor = None
        self._mark_cache.clear()

    def _yc(self, floor: int) -> float:
        return self.top + (self.n - 1 - floor) * self.fh + self.fh / 2

    # --- mise à jour dynamique -------------------------------------------------------
    def update_state(self, snap: dict) -> None:
        if not self._ready:
            return
        emergency = snap["mode"].name == "EMERGENCY"
        pulse = emergency and int(time.monotonic() * 2.5) % 2 == 0
        bg = "#2a0d12" if pulse else (theme.BG if not emergency else "#1d0a0e")
        if bg != self._bg:
            self._bg = bg
            self.configure(bg=bg)

        y0 = self.top + (self.n - 1 - snap["position"]) * self.fh + 3
        y1 = y0 + self.fh - 6
        x0, x1 = self.sx0 + 6, self.sx1 - 6
        self.coords(self.cabin_body, x0, y0, x1, y1)
        self.coords(self.cabin_outline, x0, y0, x1, y1)
        self.itemconfigure(self.cabin_outline, outline=theme.RED if emergency else theme.CYAN)
        self.itemconfigure(self.shaft, outline=theme.RED if emergency else theme.GRID)

        # portes
        half = (x1 - x0) / 2
        open_w = half * (1 - snap["door_progress"])
        self.coords(self.door_l, x0 + 1, y0 + 1, x0 + 1 + open_w, y1 - 1)
        self.coords(self.door_r, x1 - 1 - open_w, y0 + 1, x1 - 1, y1 - 1)
        state = "normal" if open_w > 1 else "hidden"
        self.itemconfigure(self.door_l, state=state)
        self.itemconfigure(self.door_r, state=state)

        # passagers (jusqu'à 3 silhouettes dessinées ; le nombre exact est dans l'afficheur)
        cx, cabin_h = (x0 + x1) / 2, y1 - y0
        n_pass = snap["n_passengers"]
        shown = min(n_pass, 3)
        r = max(3.5, cabin_h * 0.085)
        spacing = r * 3.4
        for i, (head, body) in enumerate(self.figures):
            if i < shown:
                px = cx + (i - (shown - 1) / 2) * spacing
                self.coords(head, px - r, y1 - cabin_h * 0.60, px + r, y1 - cabin_h * 0.60 + 2 * r)
                self.coords(body, px - r * 1.4, y1 - cabin_h * 0.60 + 2 * r, px + r * 1.4, y1 - 3)
                color = theme.RED if (snap["has_emergency_passenger"] and i == 0) else "#475569"
                for item in (head, body):
                    self.itemconfigure(item, state="normal", fill=color)
            else:
                self.itemconfigure(head, state="hidden")
                self.itemconfigure(body, state="hidden")

        # afficheur LED
        arrow = {Direction.UP: " ▲", Direction.DOWN: " ▼"}.get(snap["direction"], "")
        self.coords(self.led_bg, x0 + 8, y0 + 3, x1 - 8, y0 + 19)
        self.coords(self.led, cx, y0 + 11)
        count = f"  ×{n_pass}" if n_pass else ""
        self.itemconfigure(self.led, text=f"{snap['floor_label']}{arrow}{count}")

        # étage courant
        if snap["floor"] != self._last_floor:
            if self._last_floor is not None:
                self.itemconfigure(self.labels[self._last_floor], fill=theme.MUTED)
            self.itemconfigure(self.labels[snap["floor"]], fill=theme.CYAN)
            self._last_floor = snap["floor"]

        # appels ▲▼ en attente, destinations choisies, urgence
        marks = snap["marks"]
        for f in range(self.n):
            m = marks.get(f)
            key = (m["up"], m["down"], m["dest"], m["emergency"]) if m else (None, None, False, False)
            if self._mark_cache.get(f) == key:
                continue
            self._mark_cache[f] = key
            up, down, dest, emer = key
            self.itemconfigure(self.ups[f], fill=CALL_COLORS.get(up, theme.PANEL2),
                               outline=CALL_COLORS.get(up, theme.GRID))
            self.itemconfigure(self.downs[f], fill=CALL_COLORS.get(down, theme.PANEL2),
                               outline=CALL_COLORS.get(down, theme.GRID))
            dot = theme.RED if emer else (theme.GREEN if dest else theme.PANEL2)
            self.itemconfigure(self.dots[f], fill=dot, outline=dot if (emer or dest) else theme.GRID)
        self.itemconfigure(self.banner, text="⚠ MODE URGENCE ⚠" if emergency else "")
