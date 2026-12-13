"""Point d'entrée de Smart Elevator.

Lancement :  python main.py
"""
import sys
import tkinter as tk
from tkinter import messagebox

import config


def ask_camera_permission() :
    return True


def main() -> int:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    authorized = "--no-camera" not in sys.argv and ("--camera" in sys.argv or ask_camera_permission())

    from controllers.app_controller import AppController
    from views.main_window import MainWindow

    app = AppController(camera_authorized=authorized)
    window = MainWindow(app)
    window.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
