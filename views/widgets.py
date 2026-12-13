"""Composants graphiques réutilisables."""
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from views import theme


def cfg(widget, **kw) -> None:
    """Configure un widget uniquement si une valeur a changé (évite des redessins coûteux)."""
    last = getattr(widget, "_last_cfg", {})
    changed = {k: v for k, v in kw.items() if last.get(k) != v}
    if changed:
        widget.configure(**changed)
        last.update(changed)
        widget._last_cfg = last


class Card(ctk.CTkFrame):
    def __init__(self, parent, title: str = "", **kw):
        kw.setdefault("fg_color", theme.PANEL)
        kw.setdefault("corner_radius", 14)
        super().__init__(parent, **kw)
        if title:
            ctk.CTkLabel(self, text=title, font=theme.font(13, True), text_color=theme.MUTED,
                         anchor="w").pack(fill="x", padx=16, pady=(12, 0))


class StatCard(ctk.CTkFrame):
    """Petite carte « titre + grande valeur »."""

    def __init__(self, parent, title: str, value: str = "—"):
        super().__init__(parent, fg_color=theme.PANEL, corner_radius=14)
        ctk.CTkLabel(self, text=title.upper(), font=theme.font(10, True), text_color=theme.MUTED,
                     anchor="w").pack(fill="x", padx=14, pady=(10, 0))
        self.value = ctk.CTkLabel(self, text=value, font=theme.font(22, True), text_color=theme.TEXT,
                                  anchor="w")
        self.value.pack(fill="x", padx=14, pady=(0, 10))

    def set(self, text: str, color: str = theme.TEXT) -> None:
        cfg(self.value, text=text, text_color=color)


def apply_tree_style() -> None:
    s = ttk.Style()
    s.theme_use("default")
    s.configure("Dark.Treeview", background=theme.PANEL2, fieldbackground=theme.PANEL2,
                foreground=theme.TEXT, rowheight=26, borderwidth=0, font=(theme.FONT_FAMILY, 10))
    s.configure("Dark.Treeview.Heading", background=theme.PANEL, foreground=theme.MUTED,
                relief="flat", font=(theme.FONT_FAMILY, 10, "bold"))
    s.map("Dark.Treeview", background=[("selected", theme.CYAN_DARK)])
    s.map("Dark.Treeview.Heading", background=[("active", theme.PANEL)])


def make_tree(parent, columns: list[tuple[str, str, int]], height: int = 10):
    """Crée un tableau (Treeview) sombre avec barre de défilement. Retourne (frame, tree)."""
    frame = ctk.CTkFrame(parent, fg_color=theme.PANEL2, corner_radius=10)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings",
                        style="Dark.Treeview", height=height)
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="center", stretch=True)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
    sb.pack(side="right", fill="y", pady=6, padx=(0, 4))
    tree.tag_configure("odd", background=theme.PANEL2)
    tree.tag_configure("even", background="#202842")
    return frame, tree


def fill_tree(tree, rows: list[tuple]) -> None:
    tree.delete(*tree.get_children())
    for i, row in enumerate(rows):
        tree.insert("", "end", values=row, tags=("even" if i % 2 else "odd",))
