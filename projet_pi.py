#!/usr/bin/env python3
"""
================================================================
 PROJET : Enregistreur de voix + gestes, rejoué par tag NFC
 Partie 2/2 : programme du Raspberry Pi 4
================================================================

RÔLE DU PI
 - Enregistre l'audio du micro USB
 - Sauvegarde les distances envoyées par la Mega, avec le temps exact
 - Range chaque enregistrement dans un dossier au nom du tag NFC
 - Quand on scanne un tag : rejoue l'audio ET renvoie les distances
   à la Mega au bon moment pour que la strip réagisse pareil
 - Affiche dans le terminal tout ce que la Mega et le Pi font

FICHIERS CRÉÉS (à côté de ce programme)
 enregistrements/
   04A3B2C1/            <- numéro unique du tag
     audio.wav
     mouvements.csv     <- temps_ms,distance_cm,teinte

MESSAGES ÉCHANGÉS AVEC LA MEGA (une ligne de texte chacun)
 Mega -> Pi : "REC:<uid>"  commencer un enregistrement pour ce tag
              "D:<cm>,<teinte>"  une distance + la couleur du moment, pendant l'enregistrement
              "STOP"       arrêter (enregistrement ou lecture)
              "PLAY:<uid>" rejouer l'enregistrement de ce tag
              "LOG:<txt>"  message d'information à afficher
              "SHUTDOWN"   STOP gardé enfoncé 5 s : éteindre le Pi
 Pi -> Mega : "P:<cm>,<teinte>"  distance + couleur à afficher pendant la lecture
              "P:<cm>"     distance seulement (vieil enregistrement sans couleurs)
              "END"        la lecture est terminée
              "NONE"       aucun enregistrement pour ce tag
              "SHUTDOWN_OK" / "SHUTDOWN_FAIL"  le Pi s'éteint / n'a pas pu s'éteindre

AVANT DE LANCER
 1) sudo apt install python3-serial alsa-utils
 2) Trouve le nom de ton micro :       arecord -l   (L minuscule)
    Trouve le nom de ta sortie audio : aplay -l
    puis ajuste MICRO et HAUT_PARLEUR plus bas.
 3) Branche la Mega au Pi avec le câble USB.

LANCER
 python3 projet_pi.py        (Ctrl+C pour quitter)
"""

import array
import csv
import os
import signal
import subprocess
import sys
import threading
import time
import wave

import serial  # bibliothèque pyserial (paquet python3-serial)

# ---------------- Réglages ----------------
# Port de la Mega. Habituellement /dev/ttyACM0 (sinon essaie /dev/ttyUSB0).
# Pour vérifier : ls /dev/ttyACM* /dev/ttyUSB*
PORT_SERIE = "/dev/ttyACM0"
VITESSE = 115200  # doit être la même que Serial.begin() dans la Mega

# Micro USB : le nom après CARD= est celui affiché par "arecord -l".
# Beaucoup de petits micros USB s'appellent "Device". En cas de doute : "default".
MICRO = "plughw:CARD=Device,DEV=0"

# Sortie audio : "Headphones" = la prise casque 3,5 mm du Pi 4 (voir "aplay -l").
HAUT_PARLEUR = "plughw:CARD=Headphones,DEV=0"

TAUX_ECHANTILLONNAGE = 44100  # qualité audio (44100 = qualité CD)

# --- Volume ---
# Volume de la sortie audio du Pi, de 0 à 100 (%). Appliqué au démarrage du programme.
# Pour encore plus de son, monte aussi la molette sur le fil du haut-parleur.
VOLUME = 100
CARTE_VOLUME = "Headphones"   # la carte dont on règle le volume (même nom que dans HAUT_PARLEUR)
CONTROLE_VOLUME = "PCM"       # nom du réglage de volume de cette carte (voir : amixer -c Headphones)

# --- Micro ---
# Sensibilité du micro, de 0 à 100 (%). Appliquée au démarrage du programme.
VOLUME_MICRO = 100
CARTE_MICRO = "Device"        # même nom que dans MICRO (voir : arecord -l)
CONTROLE_MICRO = "Mic"        # nom du réglage du micro (voir : amixer -c Device)

# Amplification automatique : après chaque enregistrement, la voix est montée
# pour que le passage le plus fort atteigne environ 90 % du maximum.
AMPLIFICATION_AUTO = True
GAIN_MAX = 8                  # on n'amplifie jamais plus que 8 fois (sinon le bruit de fond devient fort)

# Si la strip est en avance ou en retard sur la voix à la lecture,
# ajuste ce nombre (en millisecondes). Positif = la strip part plus tard.
DECALAGE_MS = 0

# --- Éteindre le Pi en gardant le bouton STOP enfoncé 5 secondes ---
PERMETTRE_ARRET = True       # False = ignorer la demande d'arrêt

# --- Affichage dans le terminal ---
AFFICHER_DISTANCES = True    # montrer les distances pendant l'enregistrement et la lecture
AFFICHER_UNE_SUR = 10        # en montrer 1 sur 10 (= 2 par seconde) pour ne pas inonder l'écran
AFFICHER_MESSAGES_BRUTS = False  # True = montrer TOUS les messages exacts échangés (pour déboguer)

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "enregistrements")


# -------------------------------------------------------------
# Affichage : chaque ligne commence par l'heure et qui parle
#   [14:32:05] MEGA │ Tag 04A3B2C1 scanné -> début de l'enregistrement
#   [14:32:05] PI   │ ● Enregistrement démarré
# -------------------------------------------------------------
verrou_affichage = threading.Lock()  # pour que deux lignes ne se mélangent pas


def journal(source, message):
    heure = time.strftime("%H:%M:%S")
    with verrou_affichage:
        print(f"[{heure}] {source:<4} │ {message}", flush=True)


def journal_pi(message):
    journal("PI", message)


def journal_mega(message):
    journal("MEGA", message)


def nom_couleur(teinte):
    """Donne un nom approximatif à une teinte de la Mega (0 à 65535 sur le cercle des couleurs)."""
    noms = ["rouge", "orange", "jaune", "vert-jaune", "vert", "vert-bleu",
            "cyan", "bleu ciel", "bleu", "violet", "mauve", "rose"]
    return noms[round(teinte / 65536 * 12) % 12]


def texte_distance(distance, teinte=None):
    """Transforme une distance en texte lisible, avec une petite barre de luminosité."""
    couleur = f"  couleur : {nom_couleur(teinte)}" if teinte is not None else ""
    if distance < 0:
        return f"rien détecté{couleur}"
    # Barre de 10 cases : pleine quand la main est très proche (même logique que la Mega)
    niveau = max(0.0, min(1.0, (60 - distance) / (60 - 5)))
    cases = round(niveau * 10)
    return f"{distance:5.1f} cm  [{'█' * cases}{'·' * (10 - cases)}]{couleur}"


def lire_distance_et_teinte(texte):
    """
    Sépare un message "23.5,41000" en (23.5, 41000).
    Si la couleur est absente ("23.5"), retourne (23.5, None).
    Lance ValueError si le message est abîmé.
    """
    morceaux = texte.split(",")
    distance = float(morceaux[0])
    teinte = int(morceaux[1]) if len(morceaux) > 1 and morceaux[1] != "" else None
    if teinte is not None and not 0 <= teinte <= 65535:
        raise ValueError("teinte hors limites")
    return distance, teinte


def regler_niveau(nom, carte, controle, valeur):
    """Règle un volume (haut-parleur ou micro) avec la commande amixer."""
    try:
        resultat = subprocess.run(
            ["amixer", "-q", "-c", carte, "sset", controle, f"{valeur}%"],
            capture_output=True, text=True,
        )
    except FileNotFoundError:
        journal_pi("/!\\ amixer est introuvable. Installe-le avec : sudo apt install alsa-utils")
        return
    if resultat.returncode == 0:
        journal_pi(f"{nom} réglé à {valeur} % (carte {carte}).")
    else:
        journal_pi(f"/!\\ Impossible de régler {nom.lower()} : {resultat.stderr.strip()}")
        journal_pi(f"    Pour voir les noms possibles, tape : amixer -c {carte}")


def regler_volume():
    regler_niveau("Volume du haut-parleur", CARTE_VOLUME, CONTROLE_VOLUME, VOLUME)
    regler_niveau("Volume du micro", CARTE_MICRO, CONTROLE_MICRO, VOLUME_MICRO)


def analyser_et_amplifier(chemin_wav):
    """
    Mesure le niveau de l'enregistrement, et l'amplifie si AMPLIFICATION_AUTO est activé.
    Retourne (niveau_max_avant_en_%, gain_appliqué).
    """
    with wave.open(chemin_wav, "rb") as f:
        parametres = f.getparams()
        echantillons = array.array("h", f.readframes(f.getnframes()))  # sons en nombres de -32768 à 32767
    if sys.byteorder == "big":
        echantillons.byteswap()  # les WAV sont en "petit-boutiste"
    if not echantillons:
        return 0.0, 1.0

    pic = max(max(echantillons), -min(echantillons))  # le son le plus fort
    niveau = pic / 32767 * 100
    if not AMPLIFICATION_AUTO or pic == 0:
        return niveau, 1.0

    gain = min(GAIN_MAX, 0.9 * 32767 / pic)
    if gain <= 1.05:
        return niveau, 1.0  # déjà assez fort, on ne touche à rien

    # Multiplie chaque échantillon par le gain (en restant dans les limites)
    amplifie = array.array("h", (max(-32768, min(32767, int(e * gain))) for e in echantillons))
    if sys.byteorder == "big":
        amplifie.byteswap()
    with wave.open(chemin_wav, "wb") as f:
        f.setparams(parametres)
        f.writeframes(amplifie.tobytes())
    return niveau, gain


class Projet:
    def __init__(self):
        journal_pi(f"Connexion à la Mega sur {PORT_SERIE}...")
        self.serie = serial.Serial(PORT_SERIE, VITESSE, timeout=1)
        time.sleep(2)  # la Mega redémarre quand on ouvre le port : on lui laisse le temps
        journal_pi("Connecté à la Mega.")
        self.verrou_envoi = threading.Lock()  # évite que deux messages se mélangent

        # Enregistrement en cours
        self.proc_enreg = None    # le programme "arecord" qui enregistre
        self.fichier_csv = None
        self.ecrivain_csv = None
        self.t0_enreg = 0.0       # moment où l'enregistrement a commencé
        self.micro_verifie = False
        self.nb_distances = 0     # nombre de distances reçues pendant l'enregistrement
        self.uid_enreg = None

        # Lecture en cours
        self.fil_lecture = None             # tâche qui envoie les distances
        self.arret_lecture = threading.Event()

    # -------------------------------------------------------------
    def envoyer(self, message):
        """Envoie une ligne de texte à la Mega."""
        with self.verrou_envoi:
            self.serie.write((message + "\n").encode())
        if AFFICHER_MESSAGES_BRUTS:
            journal_pi(f"  → envoyé à la Mega : {message}")

    def boucle(self):
        """Écoute la Mega en continu et réagit à chaque message."""
        journal_pi("Prêt ! Appuie sur ENREGISTRER puis scanne un tag, ou scanne un tag pour rejouer.")
        while True:
            ligne = self.serie.readline().decode(errors="ignore").strip()
            if not ligne:
                continue

            if AFFICHER_MESSAGES_BRUTS:
                journal_mega(f"  ← reçu de la Mega : {ligne}")

            if ligne.startswith("LOG:"):
                journal_mega(ligne[4:])            # message d'information de la Mega
            elif ligne.startswith("D:"):
                self.recevoir_distance(ligne[2:])
            elif ligne.startswith("REC:"):
                self.demarrer_enregistrement(ligne[4:])
            elif ligne.startswith("PLAY:"):
                self.demarrer_lecture(ligne[5:])
            elif ligne == "STOP":
                self.arreter_enregistrement()
                self.arreter_lecture()
            elif ligne == "SHUTDOWN":
                self.eteindre_pi()
            elif ligne == "PRET":
                pass                               # déjà annoncé par le message LOG
            else:
                journal_mega(f"(message inconnu) {ligne}")

    # =============================================================
    # PARTIE 1 : ENREGISTREMENT
    # =============================================================
    def demarrer_enregistrement(self, uid):
        self.arreter_enregistrement()  # sécurité, au cas où
        dossier = os.path.join(DOSSIER, uid)
        if os.path.exists(os.path.join(dossier, "audio.wav")):
            journal_pi(f"Le tag {uid} avait déjà un enregistrement : il sera remplacé.")
        os.makedirs(dossier, exist_ok=True)

        # Fichier des mouvements
        self.fichier_csv = open(os.path.join(dossier, "mouvements.csv"), "w", newline="")
        self.ecrivain_csv = csv.writer(self.fichier_csv)
        self.ecrivain_csv.writerow(["temps_ms", "distance_cm", "teinte"])

        # Lance "arecord" en arrière-plan pour enregistrer le micro
        self.proc_enreg = subprocess.Popen([
            "arecord", "-q",
            "-D", MICRO,
            "-f", "S16_LE",                       # format standard 16 bits
            "-r", str(TAUX_ECHANTILLONNAGE),
            "-c", "1",                            # mono
            os.path.join(dossier, "audio.wav"),
        ])
        self.t0_enreg = time.monotonic()          # "top départ" du chronomètre
        self.micro_verifie = False
        self.nb_distances = 0
        self.uid_enreg = uid
        journal_pi(f"● Enregistrement démarré pour le tag {uid} (micro : {MICRO})")

    def recevoir_distance(self, texte):
        """Note une distance (et la couleur du moment) avec le temps écoulé depuis le début."""
        if self.ecrivain_csv is None:
            return  # pas d'enregistrement en cours
        try:
            distance, teinte = lire_distance_et_teinte(texte)
        except ValueError:
            journal_pi(f"Message illisible ignoré : '{texte}'")
            return
        temps_ms = int((time.monotonic() - self.t0_enreg) * 1000)
        self.ecrivain_csv.writerow([temps_ms, distance, "" if teinte is None else teinte])
        self.nb_distances += 1

        if AFFICHER_DISTANCES and self.nb_distances % AFFICHER_UNE_SUR == 0:
            journal_pi(f"  ● {temps_ms / 1000:5.1f} s   {texte_distance(distance, teinte)}")

        # Une demi-seconde après le départ, on vérifie une fois que le micro fonctionne
        if not self.micro_verifie and temps_ms > 500:
            self.micro_verifie = True
            if self.proc_enreg is not None and self.proc_enreg.poll() is not None:
                journal_pi("  /!\\ Le micro ne fonctionne pas ! Vérifie MICRO avec : arecord -l")
            else:
                journal_pi("  Micro OK, ça enregistre.")

    def arreter_enregistrement(self):
        if self.proc_enreg is not None:
            # SIGINT = comme un Ctrl+C : arecord termine proprement le fichier WAV
            self.proc_enreg.send_signal(signal.SIGINT)
            try:
                self.proc_enreg.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc_enreg.kill()
            self.proc_enreg = None
        if self.fichier_csv is not None:
            self.fichier_csv.close()
            self.fichier_csv = None
            self.ecrivain_csv = None

            duree = time.monotonic() - self.t0_enreg
            audio = os.path.join(DOSSIER, self.uid_enreg, "audio.wav")
            taille = os.path.getsize(audio) / 1024 if os.path.exists(audio) else 0
            journal_pi(f"■ Enregistrement sauvegardé pour le tag {self.uid_enreg} : "
                       f"{duree:.1f} s, {self.nb_distances} distances, audio de {taille:.0f} Ko")
            journal_pi(f"  Dossier : {os.path.join(DOSSIER, self.uid_enreg)}")

            # Vérifie si le micro a bien capté, et amplifie la voix au besoin
            if os.path.exists(audio):
                try:
                    niveau, gain = analyser_et_amplifier(audio)
                except (wave.Error, EOFError) as erreur:
                    journal_pi(f"  /!\\ Impossible d'analyser l'audio : {erreur}")
                else:
                    cases = round(min(niveau, 100) / 10)
                    journal_pi(f"  Niveau du micro : {niveau:.0f} %  [{'█' * cases}{'·' * (10 - cases)}]")
                    if niveau < 3:
                        journal_pi("  /!\\ Presque rien n'a été capté : le micro est-il bien branché ?")
                    elif niveau < 20:
                        journal_pi("  Le son est faible : parle plus près du micro.")
                    if gain > 1:
                        journal_pi(f"  Voix amplifiée automatiquement × {gain:.1f}")

    # =============================================================
    # PARTIE 2 : LECTURE
    # =============================================================
    def demarrer_lecture(self, uid):
        if self.fil_lecture is not None and self.fil_lecture.is_alive():
            journal_pi("Une lecture est déjà en cours, demande ignorée.")
            return

        dossier = os.path.join(DOSSIER, uid)
        audio = os.path.join(dossier, "audio.wav")
        mouvements = os.path.join(dossier, "mouvements.csv")

        if not (os.path.exists(audio) and os.path.exists(mouvements)):
            journal_pi(f"Aucun enregistrement pour le tag {uid}. → envoi de NONE à la Mega")
            self.envoyer("NONE")
            return

        # Charge toutes les distances en mémoire : [(temps_ms, distance), ...]
        with open(mouvements, newline="") as f:
            # La colonne "teinte" n'existe pas dans les vieux enregistrements : on met None
            lignes = [(int(r["temps_ms"]), float(r["distance_cm"]),
                       int(r["teinte"]) if r.get("teinte") else None)
                      for r in csv.DictReader(f)]

        duree = lignes[-1][0] / 1000 if lignes else 0
        journal_pi(f"▶ Lecture du tag {uid} : {duree:.1f} s, {len(lignes)} distances "
                   f"(sortie : {HAUT_PARLEUR})")
        self.arret_lecture.clear()
        # La lecture tourne dans une tâche séparée pour qu'on puisse
        # continuer d'écouter la Mega (ex. le bouton STOP) pendant ce temps.
        self.fil_lecture = threading.Thread(target=self._jouer, args=(audio, lignes), daemon=True)
        self.fil_lecture.start()

    def _jouer(self, audio, lignes):
        # Lance le son...
        proc = subprocess.Popen(["aplay", "-q", "-D", HAUT_PARLEUR, audio])
        # ...et démarre le chronomètre au même moment
        t0 = time.monotonic() + DECALAGE_MS / 1000
        envoyees = 0

        # Envoie chaque distance à la Mega au moment exact où elle avait été mesurée
        for temps_ms, distance, teinte in lignes:
            attente = t0 + temps_ms / 1000 - time.monotonic()
            # wait() attend le temps voulu, mais se réveille tout de suite si on appuie sur STOP
            if self.arret_lecture.wait(max(0, attente)):
                break
            if teinte is None:
                self.envoyer(f"P:{distance:.1f}")             # vieil enregistrement : couleurs aléatoires
            else:
                self.envoyer(f"P:{distance:.1f},{teinte}")    # couleur enregistrée
            envoyees += 1
            if AFFICHER_DISTANCES and envoyees % AFFICHER_UNE_SUR == 0:
                journal_pi(f"  ▶ {temps_ms / 1000:5.1f} s   {texte_distance(distance, teinte)}")

            # Vérifie une fois que le son a bien démarré
            if envoyees == 10 and proc.poll() is not None and proc.returncode != 0:
                journal_pi("  /!\\ Le son ne joue pas ! Vérifie HAUT_PARLEUR avec : aplay -l")

        # Si l'audio dure un peu plus longtemps que les mouvements, on attend la fin.
        # On envoie "P:-1" (strip éteinte) régulièrement pour que la Mega sache qu'on est là.
        while proc.poll() is None and not self.arret_lecture.is_set():
            self.envoyer("P:-1")
            self.arret_lecture.wait(0.5)

        arrete = proc.poll() is None
        if arrete:
            proc.terminate()  # STOP pendant la lecture : on coupe le son
        self.envoyer("END")
        if arrete or self.arret_lecture.is_set():
            journal_pi(f"■ Lecture arrêtée avec STOP ({envoyees}/{len(lignes)} distances envoyées).")
        else:
            journal_pi(f"■ Lecture terminée ({envoyees} distances envoyées). → END envoyé à la Mega")

    def arreter_lecture(self):
        if self.fil_lecture is not None and self.fil_lecture.is_alive():
            self.arret_lecture.set()
            self.fil_lecture.join(timeout=2)

    # =============================================================
    # ÉTEINDRE LE PI (STOP gardé enfoncé 5 secondes)
    # =============================================================
    def eteindre_pi(self):
        journal_pi("Demande d'arrêt reçue (STOP gardé enfoncé 5 s).")
        if not PERMETTRE_ARRET:
            journal_pi("  Arrêt désactivé (PERMETTRE_ARRET = False).")
            self.envoyer("SHUTDOWN_FAIL")
            return

        # On sauvegarde d'abord ce qui est en cours
        self.arreter_enregistrement()
        self.arreter_lecture()

        # Vérifie qu'on a le droit d'éteindre le Pi sans mot de passe
        # ("sudo -n" = ne jamais demander de mot de passe, échouer à la place)
        permis = subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0
        if not permis:
            journal_pi("  /!\\ Impossible d'éteindre : sudo demande un mot de passe pour cet utilisateur.")
            self.envoyer("SHUTDOWN_FAIL")
            return

        self.envoyer("SHUTDOWN_OK")
        self.serie.flush()            # s'assure que la Mega a reçu le message
        journal_pi("Arrêt du Pi... Attends que la lumière verte du Pi arrête de clignoter avant de débrancher.")
        time.sleep(0.5)
        subprocess.run(["sudo", "-n", "shutdown", "-h", "now"])

    # -------------------------------------------------------------
    def fermer(self):
        self.arreter_enregistrement()
        self.arreter_lecture()
        self.serie.close()


def arret_demande(signum, frame):
    """Quand le Pi s'éteint (ou "systemctl stop"), on s'arrête comme avec Ctrl+C,
    pour sauvegarder proprement un enregistrement en cours."""
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, arret_demande)
    os.makedirs(DOSSIER, exist_ok=True)
    regler_volume()
    projet = Projet()
    try:
        projet.boucle()
    except KeyboardInterrupt:
        print()
        journal_pi("Au revoir !")
    finally:
        projet.fermer()
