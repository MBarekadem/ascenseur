"""Palette et polices de l'application (thème sombre)."""
import customtkinter as ctk

BG = "#0b0f1a"
SIDEBAR = "#0f1424"
PANEL = "#141a2b"
PANEL2 = "#1b2237"
GRID = "#2a3350"
SHAFT = "#0e1322"
DOOR = "#38425f"
CABIN = "#e9edf7"
TEXT = "#e6ebf5"
MUTED = "#8b94a8"
CYAN = "#2dd4ff"
CYAN_DARK = "#0e7490"
PURPLE = "#8b5cf6"
GREEN = "#34d399"
AMBER = "#fbbf24"
RED = "#ef4444"
RED_DARK = "#7f1d1d"

FONT_FAMILY = "Segoe UI"

LEVEL_COLORS = {"info": TEXT, "success": GREEN, "warning": AMBER, "danger": RED}


def font(size: int = 13, bold: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight="bold" if bold else "normal")
