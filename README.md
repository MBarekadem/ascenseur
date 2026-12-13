# Smart Elevator — Simulation d'un ascenseur automatique intelligent

Application Desktop (Python) : un ascenseur, 10 niveaux (RDC + 9 étages), **plusieurs passagers simultanés (aucune limite de capacité)**,
appels externes avec **sens ▲ monter / ▼ descendre**, algorithme **SCAN**, vérification de présence par **caméra (OpenCV)**, **mode urgence par QR code signé**,
et **Machine Learning (Random Forest)** pour prédire l'étage le plus sollicité et repositionner la cabine.

Stack : Python · CustomTkinter · Tkinter Canvas · SQLite · Matplotlib · OpenCV · Scikit-learn · Pandas · NumPy.

## 1. Installation (Windows PowerShell)

Python 3.10 à 3.12 recommandé (`python --version`). OpenCV est limité à la version 4.x (`opencv-python<5`).

```powershell
cd smart_elevator
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# Si l'activation est bloquée :
# Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 2. Lancement

```powershell
python main.py              # demande l'autorisation d'utiliser la caméra
python main.py --no-camera  # force le mode simulation (sans caméra)
python main.py --camera     # caméra autorisée sans question
```

Si la caméra est refusée, absente ou en panne, le **mode simulation** prend le relais automatiquement
(boutons « Présenter le QR valide », « Personne présente », etc.).

## 3. Démonstration rapide (5 minutes)

1. Lancer `python main.py --no-camera`.
2. **Espace passager** : sur la ligne « 6e », cliquer sur **▲** (monter) ou **▼** (descendre). Après 2 s de vérification
   de présence, l'appel est validé, la cabine vient, les portes s'ouvrent. Choisir une destination dans la cabine
   (seuls les étages cohérents avec le sens demandé sont proposés).
3. Lancer plusieurs appels : par exemple ▲3, ▼6 puis ▲8. En montant, la cabine prend le ▲3 puis le ▲8 (plusieurs
   passagers à bord, affichés ×2) ; le ▼6 est laissé de côté et servi **à la descente**. Les points verts du bâtiment
   sont les destinations choisies, les triangles orange les appels en attente.
4. **Administrateur > Caméra & Urgence** : désactiver « Personne présente », puis faire un appel → il est **annulé** et journalisé.
5. **Urgence** (bouton rouge, espace passager) : choisir l'étage, lancer, puis « Présenter le QR valide ».
   Les appels normaux sont suspendus, la cabine rejoint la personne, puis la destination ; à l'arrivée l'urgence se termine
   et les appels suspendus reprennent. Un « QR invalide » est refusé et journalisé.
6. **Administrateur > Machine Learning** : « Charger des données de test » puis « Réentraîner ».
   Régler l'horloge simulée sur `Mercredi 08:00` → la cabine se positionne au RDC ; sur `12:00` → au 3e étage.
   (Le repositionnement n'a lieu que si l'ascenseur est libre depuis ≥ 5 s.)

**Aperçu de la caméra** : *Administrateur > Aperçu caméra*, activer « Afficher l'aperçu caméra ». L'image est annotée :
cadres verts sur les visages, contour du QR code (vert = valide, rouge = invalide) et barre d'état. En mode simulation,
une image synthétique est affichée (boutons « QR valide / invalide » et « personne présente »). L'image reste en mémoire,
n'est jamais enregistrée, et l'analyse ne tourne que lorsque l'aperçu est visible.

## 4. Commandes utiles

```powershell
python tools/generate_test_data.py        # 21 jours de données de test + entraînement du modèle
python tools/generate_emergency_qr.py     # (re)génère data/emergency_qr.png (QR d'urgence valide)
python -m unittest discover -s tests -v   # tests automatiques (22 tests)
```

Pour tester le QR avec une vraie caméra : ouvrir `data/emergency_qr.png` sur un téléphone ou l'imprimer,
puis le présenter à la caméra pendant la procédure d'urgence.

## 4 bis. Architecture (MVC)

```
smart_elevator/
├── main.py                 point d'entrée
├── config.py               constantes (durées, seuils ML, clé du QR…)
├── models/                 logique métier : Elevator, SimulationEngine, Call, Passenger, Building
├── algorithms/             scan.py (SCAN), priority.py (priorités), wait_estimator.py
├── controllers/            app, passenger, emergency, admin, ml
├── views/                  CustomTkinter + elevator_canvas.py (animation Canvas)
├── database/               connexion SQLite, schéma, repositories CRUD, données de test
├── camera/                 présence (HOG/Haar), lecture QR (cv2), caméra simulée
├── machine_learning/       préparation Pandas, entraînement, prédiction, positionnement auto
├── statistics/             calculs Pandas + graphiques Matplotlib
├── core/                   bus d'événements, horloge injectable, tâches asynchrones, logs
├── tools/  tests/  assets/  data/
```

Principes : le moteur (`models`) ne connaît ni Tkinter ni SQLite ; il publie des événements (EventBus) et
persiste via un « store » injecté. La vue ne parle qu'aux contrôleurs. La caméra tourne hors du thread de l'interface.
(Le dossier `statistics/` porte le nom demandé par le cahier des charges ; il masque le module standard du même nom
uniquement dans ce projet, ce qui est sans effet sur les bibliothèques utilisées.)

## 5. Règles de fonctionnement

**Cabine** : `En attente → Déplacement → Ouverture → Portes ouvertes → Fermeture`. La cabine ne bouge jamais portes ouvertes
(lève une `SafetyError` sinon) et les portes ne s'ouvrent jamais entre deux étages.

**Plusieurs passagers, pas de capacité** : tous les appels sont regroupés par SCAN. Chaque appel externe a un sens
(▲/▼ ; pas de ▼ au RDC ni de ▲ au 9e). La cabine ne prend en charge que les appels allant dans SON sens de marche ;
lorsqu'il ne reste que des appels de sens opposé devant elle, elle va jusqu'au plus lointain (point de rebroussement),
inverse son sens, puis les sert. Un passager qui a demandé ▲ ne peut choisir qu'un étage supérieur (idem ▼).
Les passagers qui viennent d'entrer ont 20 s pour choisir ; les portes restent ouvertes tant que quelqu'un doit choisir.

**Appels externes** : la caméra vérifie la présence pendant 2 s (≥ 60 % d'images positives). Sinon l'appel est annulé
(statut `annule`) ; chaque vérification est enregistrée (table `presence_checks`). Aucune image n'est enregistrée.

**Urgence** : (1) présence détectée, (2) QR code lu, (3) signature HMAC-SHA256 vérifiée avec `EMERGENCY_SECRET_KEY`.
Tout autre QR est refusé et journalisé. En urgence, la cabine rejoint directement la personne (sans arrêt pour les appels
normaux), puis sa destination. Les passagers déjà à bord restent dans la cabine : leurs destinations sont suspendues puis
reprises après l'urgence (ils descendent si l'étage d'urgence est le leur). **Changez la clé secrète** dans `config.py` puis régénérez le QR.

**Machine Learning** : une « sollicitation » = un appel externe/urgence non annulé, étage = étage de départ.
Variables : jour de la semaine, heure (+ encodage cyclique). Modèle : `RandomForestClassifier` (probabilités = confiance).
Entraînement seulement si ≥ 200 opérations sur ≥ 3 jours (`config.py`) ; sinon **aucune prédiction n'est affichée**
et aucun repositionnement n'a lieu. Réentraînement automatique à chaque changement de jour (et bouton manuel).
Repositionnement : uniquement si ascenseur libre, aucun appel, aucun trajet, urgence inactive, portes fermées,
confiance ≥ 30 % ; un nouvel appel annule immédiatement le déplacement automatique (la cabine finit l'étage en cours).

**Estimation d'attente** : simulation de l'ordre SCAN sur les appels en attente (temps par étage, portes), avec l'hypothèse
d'un trajet moyen de 3 étages (dans son sens) pour chaque personne à prendre en charge avant vous. L'estimation dépend du sens (▲ ou ▼).

## 6. Base de données (`data/smart_elevator.db`)

Tables : `calls`, `movements`, `history`, `daily_stats`, `emergency_events`, `presence_checks`, `ml_training_log`, `settings`.
Les appels en attente (avec leur sens) sont restaurés au redémarrage ; une ancienne base sans colonne `direction` est migrée automatiquement. Si le fichier est inaccessible, l'application continue en mémoire et prévient l'utilisateur.
Les données de test sont marquées `source='test'` et supprimables depuis l'espace administrateur.

## 7. Dépannage

- **Caméra non détectée** : fermer les autres applications qui l'utilisent, ou changer `CAMERA_INDEX` dans `config.py`.
- **Linux** : installer Tkinter (`sudo apt install python3-tk`).
- Journal technique : `data/smart_elevator.log`.
#   a s c e n s e u r  
 