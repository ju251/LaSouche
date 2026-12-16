# 🎙️ Enregistreur de voix et de gestes, rejoué par tag NFC

Un projet **Arduino Mega + Raspberry Pi 4** en deux parties :

1. **Enregistrement** : une personne parle dans un micro en bougeant la main devant un capteur à ultrasons. Deux strips de DEL réagissent en direct : plus la main est proche, plus elles brillent, et leur couleur change en fondu toutes les 10 secondes. La voix, les gestes et les couleurs sont enregistrés et associés à un **tag NFC**.
2. **Lecture** : on scanne le tag, et la voix rejoue pendant que les strips refont exactement les mêmes mouvements et les mêmes couleurs.   

---

## 📥 Accéder au code

### Voir ou copier un fichier

Clique sur un fichier pour voir son code. Sur la page qui s'ouvre, le bouton **Copier** (📋, « Copy raw file ») en haut à droite du code copie tout le fichier, et le bouton **Télécharger** (⬇, « Download raw file ») l'enregistre.

| Fichier | Où il va | Rôle |
|---|---|---|
| [**projet_mega.ino**](projet_mega/projet_mega.ino) | Arduino Mega (avec l'Arduino IDE) | Capteur, DEL, lecteur de tags, boutons |
| [**projet_pi.py**](projet_pi.py) | Raspberry Pi (`~/projet/`) | Audio, enregistrements, lecture |
| [**projet.service**](projet.service) | Raspberry Pi (`/etc/systemd/system/`) | Démarrage automatique |

### Télécharger tout le dossier

👉 **[Télécharger le projet complet (.zip)](https://github.com/ju251/LaSouche/archive/refs/heads/main.zip)**

Tu peux aussi cliquer sur le bouton vert **Code** en haut de la page, puis sur **Download ZIP**.

### Télécharger directement sur le Raspberry Pi

Ces commandes, à coller dans le terminal du Pi (Ctrl+Shift+V), mettent les fichiers directement à la bonne place, sans passer par le navigateur :

```bash
# Mettre à jour le programme du Pi, puis le relancer
wget -O ~/projet/projet_pi.py https://raw.githubusercontent.com/ju251/LaSouche/main/projet_pi.py
sudo systemctl restart projet

# Mettre à jour le fichier du démarrage automatique
sudo wget -O /etc/systemd/system/projet.service https://raw.githubusercontent.com/ju251/LaSouche/main/projet.service
sudo systemctl daemon-reload
sudo systemctl restart projet
```

Tes enregistrements, dans `~/projet/enregistrements/`, ne sont pas touchés.

---

## 📑 Sommaire

- [Accéder au code](#-accéder-au-code)
- [Comment ça marche](#-comment-ça-marche)
- [Matériel](#-matériel)
- [Branchements](#-branchements)
- [Installation](#-installation)
- [Utilisation](#-utilisation)
- [Réglages](#-réglages)
- [Commandes utiles](#-commandes-utiles)
- [Dépannage](#-dépannage)
- [Mettre un lien vers ce projet sur les tags NFC](#-mettre-un-lien-vers-ce-projet-sur-les-tags-nfc)
- [Fichiers du projet](#-fichiers-du-projet)

---

## 🧠 Comment ça marche

```
   ┌──────────────── ARDUINO MEGA ────────────────┐         ┌────────── RASPBERRY PI 4 ──────────┐
   │                                              │   USB   │                                    │
   │  Capteur à ultrasons ─► distance de la main  │◄───────►│  Micro USB ─► enregistre la voix   │
   │  Lecteur RFID RC522  ─► numéro du tag        │ (texte) │  Haut-parleur ◄─ rejoue la voix    │
   │  Boutons ENREGISTRER / STOP                  │         │  Sauvegarde les gestes et couleurs │
   │  2 strips de DEL     ◄─ luminosité + couleur │         │  (un dossier par tag NFC)          │
   └──────────────────────────────────────────────┘         └────────────────────────────────────┘
```

- **La Mega** gère tout ce qui est physique : le capteur, les DEL, le lecteur de tags et les boutons.
- **Le Pi** gère l'audio et la mémoire.
- Le **numéro unique (UID)** de chaque tag sert de clé. Rien n'est écrit dans le tag lui-même : les enregistrements sont sauvegardés sur le Pi, dans `enregistrements/<UID>/`.

---

## 🧰 Matériel

| Pièce | Quantité | Remarque |
|---|---|---|
| Arduino Mega 2560 | 1 | Kit ELEGOO Mega 2560 « Most Complete Starter Kit » |
| Raspberry Pi 4 | 1 | Avec carte microSD (32 Go) et chargeur USB-C 5 V 3 A |
| Capteur à ultrasons HC-SR04 | 1 | Inclus dans le kit |
| Module RFID RC522 | 1 | Inclus dans le kit. **Les broches doivent être soudées.** |
| Tags NFC | Au choix | NTAG213, NTAG215, NTAG216 ou Mifare Classic (13,56 MHz, ISO 14443A) |
| Strips de DEL WS2812B (NeoPixel) 5 V | 2 | 6 DEL chacune |
| Boutons-poussoirs | 2 | ENREGISTRER et STOP |
| Résistances 330 Ω | 2 | Une sur le fil de données de chaque strip |
| Condensateur 1000 µF | 1 | Entre le 5V et le GND de l'alimentation des strips |
| Alimentation 5 V externe | 1 | 2 A est largement suffisant pour 12 DEL |
| Micro USB | 1 | Par exemple « USB PnP Sound Device » |
| Haut-parleur amplifié | 1 | Prise jack 3,5 mm pour le son + USB pour l'alimentation |
| Breadboard + fils | — | Inclus dans le kit |

---

## 🔌 Branchements

### Capteur à ultrasons HC-SR04

| HC-SR04 | Arduino Mega |
|---|---|
| VCC | 5V |
| GND | GND |
| Trig | broche **9** |
| Echo | broche **10** |

### Lecteur RFID RC522

> ⚠️ **Alimenter le module en 3.3V, jamais en 5V**, sinon il risque de griller.

| RC522 | Arduino Mega |
|---|---|
| 3.3V | **3.3V** |
| RST | broche **5** |
| GND | GND |
| IRQ | *(rien)* |
| MISO | broche **50** |
| MOSI | broche **51** |
| SCK | broche **52** |
| SDA | broche **53** |

Les broches 50 à 53 sont au bout de la longue rangée double de la Mega.

### Boutons

Chaque bouton a une patte vers la broche de la Mega, et l'autre vers **GND**. Pas besoin de résistance : le code active la résistance interne de la Mega (`INPUT_PULLUP`).

| Bouton | Arduino Mega |
|---|---|
| ENREGISTRER | broche **22** |
| STOP | broche **24** |

Place les boutons **à cheval sur la rainure du milieu** de la breadboard, et utilise deux pattes **en diagonale**.

> ℹ️ Le bouton STOP est celui **branché sur la breadboard**. Le petit bouton soudé sur la carte Mega, lui, est le bouton **RESET**.

### Strips de DEL WS2812B (2 strips, sur 2 broches séparées)

```
                    ┌──────────────────────┐
Mega broche 6 ─[330Ω]─► DIN    STRIP 1      │   DOUT : rien
                    └──────────────────────┘
                    ┌──────────────────────┐
Mega broche 7 ─[330Ω]─► DIN    STRIP 2      │   DOUT : rien
                    └──────────────────────┘

Alimentation 5 V externe :  +  ──► 5V de la strip 1 et 5V de la strip 2
                            –  ──► GND de la strip 1, GND de la strip 2 ET un GND de la Mega
                            Condensateur 1000 µF entre + et –  (patte « – » vers GND)
```

| Strip | Fil | Va vers |
|---|---|---|
| Strip 1 | DIN | résistance 330 Ω → broche **6** |
| Strip 2 | DIN | résistance 330 Ω → broche **7** |
| Les deux | 5V | **+** de l'alimentation 5 V externe |
| Les deux | GND | **–** de l'alimentation **et** un **GND de la Mega** |
| Les deux | DOUT | *(rien)* |

> ⚠️ **Les GND doivent être reliés** entre l'alimentation et la Mega, sinon les strips font n'importe quoi.
> ⚠️ **Respecte la flèche** imprimée sur chaque strip : les données entrent par le côté **DIN**.
> ⚠️ **Ne branche pas le + des strips sur le 5V de la Mega**, et n'utilise pas l'adaptateur 9 V du kit pour les strips.

### DEL de statut

C'est la petite DEL **« L »** déjà soudée sur la carte Mega (broche 13). Aucun branchement n'est nécessaire.

| DEL « L » | Mode |
|---|---|
| Éteinte | Repos |
| Clignote vite | Attend qu'un tag soit scanné pour enregistrer |
| Allumée | Enregistrement en cours |
| Clignote lentement | Lecture en cours |

### Raspberry Pi 4

| Branché sur le Pi | Où |
|---|---|
| Arduino Mega | un port USB (câble USB du kit) |
| Micro USB | un port USB (une rallonge USB aide à le rapprocher de la bouche) |
| Haut-parleur, son | prise jack **3,5 mm** |
| Haut-parleur, alimentation | un port USB |
| Alimentation du Pi | USB-C, 5 V 3 A |

---

## 🛠️ Installation

### 1. Arduino Mega (depuis un ordinateur)

1. Installe l'**Arduino IDE** (arduino.cc).
2. Dans **Outils → Gérer les bibliothèques**, installe :
   - **MFRC522** (par GithubCommunity)
   - **Adafruit NeoPixel** (par Adafruit)
3. Ouvre `projet_mega/projet_mega.ino`.
4. Choisis **Outils → Carte → Arduino Mega or Mega 2560**, puis le bon **Port**.
5. Clique sur **Téléverser** (→).
6. Débranche la Mega de l'ordinateur et branche-la sur le Pi.

### 2. Raspberry Pi

Copie `projet_pi.py` dans un dossier `~/projet`, puis, dans le terminal :

```bash
# Paquets nécessaires
sudo apt update
sudo apt install python3-serial alsa-utils

# Trouver le nom du micro et de la sortie audio (L minuscule)
arecord -l
aplay -l
```

Si les noms sont différents de `Device` (micro) et `Headphones` (prise jack), ajuste `MICRO`, `CARTE_MICRO`, `HAUT_PARLEUR` et `CARTE_VOLUME` au début de `projet_pi.py`.

Pour un premier essai à la main :
```bash
cd ~/projet
python3 projet_pi.py
```

### 3. Démarrage automatique (service systemd)

Dans `projet.service`, remplace `djou` par **ton nom d'utilisateur** (3 endroits), puis :

```bash
sudo cp projet.service /etc/systemd/system/projet.service
sudo systemctl daemon-reload
sudo systemctl enable --now projet
```

### 4. Permission d'éteindre le Pi avec le bouton STOP

Remplace `djou` par ton nom d'utilisateur :

```bash
echo "djou ALL=(root) NOPASSWD: /usr/sbin/shutdown, /usr/bin/true" | sudo tee /etc/sudoers.d/projet-arret && sudo chmod 440 /etc/sudoers.d/projet-arret && sudo visudo -c
```

La commande doit se terminer par `parsed OK`.

---

## ▶️ Utilisation

| Action | Comment |
|---|---|
| **Enregistrer** | Appuie sur **ENREGISTRER** (flash vert), scanne un tag, parle et bouge la main devant le capteur, puis appuie sur **STOP**. |
| **Rejouer** | Scanne le tag. **STOP** arrête la lecture. |
| **Tag sans enregistrement** | Les strips clignotent 3 fois en rouge. |
| **Éteindre le Pi** | Garde **STOP** enfoncé 5 secondes (les strips se remplissent de rouge). Attends ensuite que la lumière verte du Pi arrête de clignoter avant de débrancher. |
| **Rallumer** | Rebranche le Pi : le projet démarre tout seul. |

Réenregistrer sur un tag déjà utilisé **remplace** l'ancien enregistrement.

---

## ⚙️ Réglages

### Dans `projet_mega.ino`

| Réglage | Par défaut | Rôle |
|---|---|---|
| `NB_DEL` | 6 | Nombre de DEL sur chaque strip |
| `LUMINOSITE_MAX` | 150 | Luminosité maximale (0 à 255) |
| `DIST_PLEINE` / `DIST_ETEINTE` | 5 / 60 cm | Distance de luminosité maximale / distance où la strip s'éteint |
| `DOUCEUR` | 0.35 | Lissage de la luminosité (anti-scintillement) |
| `COULEURS_ALEATOIRES` | true | `false` = couleur fixe (`COULEUR_R`, `COULEUR_G`, `COULEUR_B`) |
| `CHANGEMENT_COULEUR` | 10000 ms | Temps entre deux couleurs |
| `DUREE_FONDU` | 2000 ms | Durée de la transition entre deux couleurs |
| `SATURATION` | 255 | 255 = couleurs vives, environ 150 = pastel |
| `DUREE_FLASH_VERT` | 500 ms | Durée du flash vert au bouton ENREGISTRER |
| `DUREE_APPUI_ARRET` | 5000 ms | Temps à garder STOP enfoncé pour éteindre le Pi |

### Dans `projet_pi.py`

| Réglage | Par défaut | Rôle |
|---|---|---|
| `PORT_SERIE` | `/dev/ttyACM0` | Port USB de la Mega |
| `MICRO` / `CARTE_MICRO` | `Device` | Nom du micro (`arecord -l`) |
| `HAUT_PARLEUR` / `CARTE_VOLUME` | `Headphones` | Sortie audio (`aplay -l`) |
| `VOLUME` / `VOLUME_MICRO` | 100 | Volume du haut-parleur et du micro, en % |
| `AMPLIFICATION_AUTO` / `GAIN_MAX` | True / 8 | Amplifie la voix après l'enregistrement si elle est faible |
| `DECALAGE_MS` | 0 | Décale les strips par rapport à la voix à la lecture |
| `PERMETTRE_ARRET` | True | Permet d'éteindre le Pi avec le bouton STOP |
| `AFFICHER_DISTANCES` / `AFFICHER_UNE_SUR` | True / 10 | Affichage des distances dans le journal |
| `AFFICHER_MESSAGES_BRUTS` | False | Affiche tous les messages échangés (débogage) |

---

## 💻 Commandes utiles

| Pour... | Commande |
|---|---|
| Voir les messages en direct | `journalctl -u projet -f` |
| Voir les 50 derniers messages | `journalctl -u projet -n 50 --no-pager` |
| Vérifier que le service tourne | `systemctl status projet` |
| Redémarrer après une modification de `projet_pi.py` | `sudo systemctl restart projet` |
| Arrêter / relancer le service | `sudo systemctl stop projet` / `sudo systemctl start projet` |
| Désactiver le démarrage automatique | `sudo systemctl disable --now projet` |
| Éteindre le Pi depuis le terminal | `sudo shutdown now` |

> ⚠️ Avant de lancer `python3 projet_pi.py` à la main ou d'ouvrir le Moniteur série de l'Arduino IDE, arrête le service avec `sudo systemctl stop projet`. Un seul programme à la fois peut parler à la Mega.

Dans le terminal : copier = **Ctrl+Shift+C**, coller = **Ctrl+Shift+V**.

---

## 🩺 Dépannage

| Problème | Solution |
|---|---|
| `could not open port /dev/ttyACM0` | Trouve le port avec `ls /dev/ttyACM* /dev/ttyUSB*` et ajuste `PORT_SERIE`. |
| `Permission denied: '/dev/ttyACM0'` | `sudo usermod -aG dialout $USER`, puis `sudo reboot`. |
| `arecord: invalid option -- 1` | C'est un **L** minuscule : `arecord -l`. |
| `aplay: audio open error: Unknown error 524` | Le son part vers l'HDMI. Utilise `-D plughw:CARD=Headphones,DEV=0`. |
| `Parse arguments error: Invalid argument` | Faute dans le nom de la carte audio (pas d'espace après la virgule). Tu peux aussi utiliser le numéro, ex. `plughw:2,0`. |
| Pas de son du haut-parleur | Branche **à la fois** le jack (son) et l'USB (alimentation). Monte la molette de volume. |
| Voix trop faible (`Niveau du micro` sous 20 %) | Rapproche le micro de la bouche (30 à 50 cm au plus), par exemple avec une rallonge USB. |
| Aucun tag détecté | Teste avec l'exemple **MFRC522 → DumpInfo** (`RST_PIN 5`, `SS_PIN 53`). `0x91` ou `0x92` = OK. `0x00`, `0xFF` ou une valeur qui change = mauvais contact : **soude les broches** et vérifie MISO/MOSI. |
| Tag non compatible | Seuls les tags 13,56 MHz ISO 14443A fonctionnent (NTAG, Mifare). Pas les 125 kHz ni les ISO 15693. |
| Erreur au téléversement (`timeout`, `unable to write`) | Ferme le Moniteur série, vérifie la carte et le port, débranche tout de la Mega et essaie avec **Blink**. Vérifie qu'aucun 5V ne touche un GND. |
| Les strips font n'importe quoi | GND de l'alimentation relié à la Mega ? Résistance 330 Ω sur DIN ? Flèche dans le bon sens ? |
| La Mega redémarre quand on tient « STOP » | C'est le bouton **RESET** de la carte. Le bouton STOP est celui de la breadboard (broche 24). |
| Le Pi ne s'éteint pas avec STOP | Vérifie la permission (étape 4 de l'installation) et regarde le journal. |

---

## 🏷️ Mettre un lien vers ce projet sur les tags NFC

Un tag NFC est **beaucoup trop petit pour contenir le code** : un NTAG215 a environ 500 octets de mémoire, alors que le code du projet en fait plus de 40 000. Par contre, on peut y écrire **le lien vers ce dépôt GitHub**. Quand quelqu'un approche son téléphone du tag, la page du projet s'ouvre.

1. Installe l'application gratuite **NFC Tools** (Android ou iPhone).
2. Va dans **Écrire → Ajouter un enregistrement → URL / URI**, puis colle le lien du dépôt.
3. Appuie sur **Écrire** et approche le tag du téléphone.

✅ **Ça ne dérange pas le projet** : il utilise le numéro unique (UID) du tag, qui ne change jamais, même quand on écrit dans le tag. Un même tag peut donc ouvrir la page GitHub avec un téléphone, et rejouer son enregistrement avec le lecteur RC522.

ℹ️ Les tags **NTAG213, NTAG215 et NTAG216** s'écrivent avec tous les téléphones. Les cartes **Mifare Classic** du kit ne s'écrivent pas avec un iPhone, ni avec certains Android.

⚠️ N'utilise **pas** l'option « Verrouiller / Lock » de NFC Tools : elle rend le tag impossible à modifier, pour toujours.

---

## 📁 Fichiers du projet

```
LaSouche/
├── README.md                 ← ce fichier
├── projet_mega/
│   └── projet_mega.ino       ← programme de l'Arduino Mega
├── projet_pi.py              ← programme du Raspberry Pi
├── projet.service            ← démarrage automatique du programme du Pi
└── .gitignore                ← empêche de publier les enregistrements de voix
```

Sur le Pi, les enregistrements sont créés automatiquement dans :
```
~/projet/enregistrements/<UID du tag>/
    audio.wav          ← la voix
    mouvements.csv     ← temps_ms, distance_cm, teinte
```

### Messages échangés entre la Mega et le Pi (USB, 115200 bauds)

| Sens | Message | Signification |
|---|---|---|
| Mega → Pi | `REC:<uid>` | Commencer un enregistrement pour ce tag |
| Mega → Pi | `D:<cm>,<teinte>` | Distance + couleur, 20 fois par seconde pendant l'enregistrement |
| Mega → Pi | `STOP` | Arrêter l'enregistrement ou la lecture |
| Mega → Pi | `PLAY:<uid>` | Rejouer l'enregistrement de ce tag |
| Mega → Pi | `SHUTDOWN` | STOP gardé enfoncé 5 s : éteindre le Pi |
| Mega → Pi | `LOG:<texte>` | Message d'information affiché dans le journal |
| Pi → Mega | `P:<cm>,<teinte>` | Distance + couleur à afficher pendant la lecture |
| Pi → Mega | `END` | Lecture terminée |
| Pi → Mega | `NONE` | Aucun enregistrement pour ce tag |
| Pi → Mega | `SHUTDOWN_OK` / `SHUTDOWN_FAIL` | Le Pi s'éteint / n'a pas pu s'éteindre |
