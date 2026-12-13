"""Configuration globale de Smart Elevator.

Toutes les constantes modifiables du projet sont regroupées ici.
"""
from pathlib import Path

APP_NAME = "Smart Elevator"

# --- Chemins -----------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
DB_PATH = DATA_DIR / "smart_elevator.db"
MODEL_PATH = DATA_DIR / "floor_model.joblib"
LOG_PATH = DATA_DIR / "smart_elevator.log"
EMERGENCY_QR_PATH = DATA_DIR / "emergency_qr.png"

# --- Bâtiment ------------------------------------------------------------------
NUM_FLOORS = 10                    # RDC (0) + 9 étages
MIN_FLOOR = 0
MAX_FLOOR = NUM_FLOORS - 1
FLOOR_LABELS = ["RDC", "1er"] + [f"{i}e" for i in range(2, NUM_FLOORS)]

# --- Temps simulés (secondes) --------------------------------------------------
TIME_PER_FLOOR = 1.5               # déplacement entre deux étages
DOOR_OPEN_DURATION = 1.0           # animation d'ouverture
DOOR_CLOSE_DURATION = 1.0          # animation de fermeture
DOOR_HOLD_TIME = 3.0               # portes ouvertes avant fermeture automatique
PASSENGER_SELECT_TIMEOUT = 20.0    # temps laissé au passager pour choisir son étage
DEST_SELECTED_HOLD = 1.0           # délai de fermeture après choix de destination
ASSUMED_TRIP_FLOORS = 3            # hypothèse pour l'estimation d'attente
TICK_MS = 33                       # ~30 images par seconde

# --- Caméra --------------------------------------------------------------------
CAMERA_INDEX = 0
PRESENCE_CHECK_SECONDS = 2.0       # durée de la vérification de présence
PRESENCE_MIN_RATIO = 0.6           # part d'images avec présence détectée
PRESENCE_SAMPLE_INTERVAL = 0.2
QR_READ_TIMEOUT = 20.0             # temps laissé pour présenter le QR d'urgence

# --- Mode urgence --------------------------------------------------------------
EMERGENCY_QR_PREFIX = "SMARTELEV|EMERGENCY"
# Clé secrète servant à signer (HMAC-SHA256) le QR code d'urgence.
# CHANGEZ-LA, puis régénérez le QR avec tools/generate_emergency_qr.py
EMERGENCY_SECRET_KEY = "change-me-smart-elevator-2025"

# --- Machine Learning ----------------------------------------------------------
ML_MIN_SAMPLES = 200               # nombre minimal d'opérations pour entraîner
ML_MIN_DAYS = 3                    # nombre minimal de jours distincts
ML_MIN_CONFIDENCE = 0.30           # sous ce seuil : pas de repositionnement
AUTO_POSITION_CHECK_SECONDS = 3.0  # fréquence d'évaluation du repositionnement
AUTO_POSITION_IDLE_DELAY = 5.0     # inactivité requise avant de repositionner

# Périodes de la journée utilisées pour l'analyse des fréquentations
PERIODS = [
    ("Nuit", 0, 6), ("Matin", 6, 12), ("Midi", 12, 14),
    ("Après-midi", 14, 18), ("Soir", 18, 24),
]
WEEKDAYS_FR = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]

# --- Poids de la cabine ----------------------------------------------------------
MAX_WEIGHT_KG = 300.0                  # poids maximal de la cabine
PASSENGER_WEIGHT_RANGE = (50.0, 110.0) # poids aléatoire d'un passager (kg)
OVERLOAD_BEEP_INTERVAL = 1.0           # délai entre deux bips d'alarme (s)
OVERLOAD_AUTO_EXIT_SECONDS = 10.0      # sortie auto d'un passager après ce délai (0 = bouton seulement)
