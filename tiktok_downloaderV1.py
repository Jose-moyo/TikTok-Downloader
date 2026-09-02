import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import subprocess
import sys
import os
import json
import urllib.request
import urllib.parse
import urllib.error
import time
import queue
from datetime import datetime

def extract_tiktok_urls(text):
    """
    Extrait uniquement les vrais liens de vidéos/photos TikTok d'un bloc de texte.
    Détecte également si le mot-clé mp3/audio est présent dans le texte.
    Retourne une liste de tuples: (clean_url, is_audio_requested)
    """
    if not text:
        return []
    
    # Détection de mot-clé audio dans le message brut
    text_lower = text.lower()
    is_audio = any(kw in text_lower for kw in ["mp3", "audio", "#mp3", "#audio", "/mp3", "/audio"])
    
    raw_urls = re.findall(r'https?://[^\s<>"\'()]+', text)
    valid_items = []
    
    ignored_patterns = [
        "/tiktoklite",
        "/download",
        "play.google.com",
        "apps.apple.com",
    ]
    
    for url in raw_urls:
        clean_url = url.rstrip(".,;!?:)")
        if any(pattern in clean_url.lower() for pattern in ignored_patterns):
            continue
        if "tiktok.com" in clean_url.lower():
            if not any(item[0] == clean_url for item in valid_items):
                valid_items.append((clean_url, is_audio))
                
    return valid_items

def resource_path(relative_path):
    """Récupère le chemin absolu vers les ressources, compatible avec PyInstaller"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def sanitize_filename(name, max_length=80):
    """Nettoie le nom de fichier pour être compatible avec Windows/Linux/macOS"""
    if not name:
        return "tiktok_media"
    cleaned = re.sub(r'[\\/*?:"<>|]', "_", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:max_length].strip() or "tiktok_media"

# ── Configuration ──────────────────────────────────────────────────────────────
HISTORY_FILE    = "history.json"
SETTINGS_FILE   = "settings.json"
SLIDESHOW_FILE  = "slideshow_history.json"
FAILED_FILE     = "failed_history.json"
PENDING_QUEUE_FILE = "pending_queue.json"

# URL de votre webhook Vercel
VERCEL_API_URL  = "https://tiktok-bot-webhook.vercel.app"
API_SECRET      = "monsecret123"

# URL du site de téléchargement des images de diaporamas
IMAGE_SITE_URL  = "https://imagetiktok.vercel.app"

# ── Couleurs & Style ───────────────────────────────────────────────────────────
BG        = "#0a0a0a"
BG2       = "#111111"
CARD      = "#181818"
CARD2     = "#1e1e1e"
BORDER    = "#2a2a2a"
ACCENT    = "#fe2c55"
ACCENT2   = "#25f4ee"
GREEN     = "#22c55e"
YELLOW    = "#f59e0b"
TEXT      = "#ffffff"
TEXT2     = "#cccccc"
MUTED     = "#666666"

FONT_TITLE  = ("Segoe UI", 20, "bold")
FONT_HEAD   = ("Segoe UI", 11, "bold")
FONT_LABEL  = ("Segoe UI", 10)
FONT_SMALL  = ("Segoe UI", 9)
FONT_MONO   = ("Consolas", 9)

# ──────────────────────────────────────────────────────────────────────────────
class TikTokDownloader(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TikTok Downloader Pro + Bot")
        self.geometry("840x820")
        self.minsize(720, 680)
        self.configure(bg=BG)

        # Verrou de fichiers pour thread-safety (Feature 3)
        self.file_lock = threading.Lock()

        # Variables
        self.settings       = self._load_settings()
        self.output_dir     = tk.StringVar(value=self.settings.get("output_dir", os.path.expanduser("~/Downloads/TikTok")))
        self.bot_token      = tk.StringVar(value=self.settings.get("bot_token", "8614778098:AAFP7kp1feHkCnw6Qu80WA1Yvo9CJuwFwFI"))
        self.auto_reply     = tk.BooleanVar(value=self.settings.get("auto_reply", True))
        self.skip_dupes     = tk.BooleanVar(value=self.settings.get("skip_dupes", True))
        self.auto_start     = tk.BooleanVar(value=self.settings.get("auto_start", False))
        self.download_fmt   = tk.StringVar(value=self.settings.get("download_fmt", "auto")) # auto, video, audio
        self.token_visible  = tk.BooleanVar(value=False)
        
        self.bot_running    = False
        self.polling_active = False
        self.polling_thread = None  # Suivi du thread de polling pour le watchdog
        self.download_active_event = threading.Event()

        self.download_queue = queue.Queue()
        self.enqueued_urls  = set()
        self.enqueued_ids   = set()
        self.history_set    = set(self._load_history())
        self.stats_total    = tk.IntVar(value=0)
        self.stats_history  = tk.IntVar(value=0)
        self.queue_count    = tk.IntVar(value=0)

        # Interception de fermeture propre (Feature 8)
        self.protocol("WM_DELETE_WINDOW", self._on_closing)

        self._build_ui()
        self._check_deps()
        self._load_history_count()
        self._load_pending_queue()

        # Worker de téléchargement en arrière-plan
        threading.Thread(target=self._worker, daemon=True).start()

        # Démarrage automatique ou message d'accueil
        if self.auto_start.get():
            self._log("🚀 Démarrage automatique activé. Lancement du téléchargement...", "info")
            self.after(800, self._toggle_bot)
        else:
            if self.queue_count.get() > 0:
                self._log(f"🔄 Reprise prête : {self.queue_count.get()} lien(s) restant(s) en attente. Cliquez sur '▶ Démarrer le téléchargement' pour reprendre.", "info")
            else:
                self._log("ℹ️ Prêt. Choisissez votre dossier, puis cliquez sur '▶ Démarrer le téléchargement'.", "info")

    # ── Paramètres & Thread-Safety ──────────────────────────────────────────
    def _load_settings(self):
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except: pass
        return {}

    def _save_settings(self):
        with self.file_lock:
            settings = {
                "output_dir":   self.output_dir.get(),
                "bot_token":    self.bot_token.get(),
                "auto_reply":   self.auto_reply.get(),
                "skip_dupes":   self.skip_dupes.get(),
                "auto_start":   self.auto_start.get(),
                "download_fmt": self.download_fmt.get(),
            }
            try:
                with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                    json.dump(settings, f, indent=2)
            except Exception as e:
                print(f"Erreur sauvegarde settings: {e}")

    # ── Historique & Thread-Safety (Feature 3) ──────────────────────────────
    def _load_history(self):
        if not os.path.exists(HISTORY_FILE):
            return []
        with self.file_lock:
            try:
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, list) else []
            except:
                return []

    def _load_history_count(self):
        self.history_set = set(self._load_history())
        count = len(self.history_set)
        self.stats_history.set(count)
        self.stats_total.set(count)

    def _is_downloaded(self, url):
        return url in self.history_set

    def _save_download(self, url):
        with self.file_lock:
            self.history_set.add(url)
            data = []
            if os.path.exists(HISTORY_FILE):
                try:
                    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except: data = []
            if url not in data:
                data.append(url)
                with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                self.stats_total.set(len(data))
                self.stats_history.set(len(data))

    def _clear_history_data(self):
        with self.file_lock:
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump([], f)
        self.history_set.clear()
        self._load_history_count()
        self._log("🗑️ Historique réinitialisé.", "warn")

    # ── Sauvegarde et Restauration de la File d'attente (Reprise automatique) ──
    def _load_pending_queue(self):
        """Restaure les téléchargements non terminés lors de la dernière session"""
        if not os.path.exists(PENDING_QUEUE_FILE):
            return
        with self.file_lock:
            try:
                with open(PENDING_QUEUE_FILE, "r", encoding="utf-8") as f:
                    saved_items = json.load(f)
            except Exception:
                saved_items = []

        if not isinstance(saved_items, list) or not saved_items:
            return

        restored_count = 0
        for item in saved_items:
            if not isinstance(item, (list, tuple)) or len(item) == 0:
                continue
            url = item[0]
            link_id = item[3] if len(item) > 3 else None

            # Si déjà téléchargé auparavant, on passe et on acquitte sur Vercel
            if self.skip_dupes.get() and self._is_downloaded(url):
                if link_id:
                    self._mark_done_on_vercel(link_id)
                continue

            if url in self.enqueued_urls or (link_id and link_id in self.enqueued_ids):
                continue

            self.enqueued_urls.add(url)
            if link_id:
                self.enqueued_ids.add(link_id)
            self.download_queue.put(item)
            restored_count += 1

        self.queue_count.set(restored_count)
        if restored_count > 0:
            self._log(f"📂 {restored_count} téléchargement(s) en attente restauré(s) pour la reprise.", "info")

    def _save_pending_queue(self):
        """Sauvegarde les liens restants dans pending_queue.json de manière thread-safe"""
        with self.file_lock:
            try:
                items = list(self.download_queue.queue)
                with open(PENDING_QUEUE_FILE, "w", encoding="utf-8") as f:
                    json.dump(items, f, indent=2)
            except Exception:
                pass

    # ── Worker de file d'attente ─────────────────────────────────────────────
    def _worker(self):
        while True:
            # Attend que le téléchargement soit actif (démarré)
            self.download_active_event.wait()
            try:
                item = self.download_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            # Si l'utilisateur a arrêté le téléchargement pendant l'attente
            if not self.download_active_event.is_set():
                self.download_queue.put(item)
                continue

            if len(item) == 2:
                url, chat_id = item
                msg_id, link_id, is_audio = None, None, False
            elif len(item) == 3:
                url, chat_id, msg_id = item
                link_id, is_audio = None, False
            elif len(item) == 4:
                url, chat_id, msg_id, link_id = item
                is_audio = False
            else:
                url, chat_id, msg_id, link_id, is_audio = item

            # Vérification si le lien a déjà été téléchargé
            if self.skip_dupes.get() and self._is_downloaded(url):
                if link_id:
                    self._mark_done_on_vercel(link_id)
                if link_id and link_id in self.enqueued_ids:
                    self.enqueued_ids.discard(link_id)
                if url in self.enqueued_urls:
                    self.enqueued_urls.discard(url)
                q_left = max(0, self.queue_count.get() - 1)
                self.queue_count.set(q_left)
                self.download_queue.task_done()
                self._save_pending_queue()
                continue

            self._set_progress(True)
            try:
                self._process_download(url, chat_id, msg_id, link_id, is_audio)
            finally:
                if link_id and link_id in self.enqueued_ids:
                    self.enqueued_ids.discard(link_id)
                if url in self.enqueued_urls:
                    self.enqueued_urls.discard(url)

                q_left = max(0, self.queue_count.get() - 1)
                self.queue_count.set(q_left)
                self._save_pending_queue()

                if q_left == 0:
                    self._set_progress(False)
                    if self.bot_running:
                        self._log("✨ Tous les téléchargements en file sont terminés ! En veille pour les nouveaux liens...", "ok")
                self.download_queue.task_done()

    # ── Polling Continu Vercel (Feature 1 & 2) ──────────────────────────────
    def _polling_loop(self):
        """Boucle de polling indestructible - redémarre automatiquement en cas d'erreur"""
        while self.polling_active:
            try:
                self._fetch_pending_links()
            except Exception as e:
                # On logge discrètement mais on NE s'arrête PAS
                self._log(f"⚠️ Polling - erreur récupérée, reprise dans 15s : {e}", "warn")
            # Attente de 15 secondes avant la prochaine vérification
            for _ in range(15):
                if not self.polling_active:
                    return
                time.sleep(1)

    def _start_polling_thread(self):
        """Démarre un nouveau thread de polling et le mémorise"""
        t = threading.Thread(target=self._polling_loop, daemon=True)
        t.start()
        self.polling_thread = t

    def _polling_watchdog(self):
        """Surveille le thread de polling et le redémarre s'il meurt de manière inattendue"""
        while self.bot_running:
            time.sleep(20)  # Vérification toutes les 20s
            if not self.bot_running:
                break
            # Si le thread de polling n'est plus en vie alors que le bot est actif, on le redémarre
            if self.polling_active and (self.polling_thread is None or not self.polling_thread.is_alive()):
                self._log("🔄 Watchdog : thread de polling redémarré automatiquement.", "warn")
                self._start_polling_thread()

    def _fetch_pending_links(self):
        try:
            req = urllib.request.Request(
                f"{VERCEL_API_URL}/api/pending",
                headers={"Authorization": f"Bearer {API_SECRET}"}
            )
            with urllib.request.urlopen(req, timeout=12) as r:
                data = json.loads(r.read())

            links = data.get("links", [])
            count = len(links)

            if count == 0:
                return

            new_links_added = 0
            for link_data in links:
                raw_text = link_data.get("url", "")
                chat_id  = link_data.get("chat_id")
                msg_id   = link_data.get("message_id")
                link_id  = link_data.get("id")

                extracted_items = extract_tiktok_urls(raw_text)
                if not extracted_items:
                    if link_id:
                        self._mark_done_on_vercel(link_id)
                    continue

                for url, is_audio in extracted_items:
                    if self.skip_dupes.get() and self._is_downloaded(url):
                        if link_id:
                            self._mark_done_on_vercel(link_id)
                        continue

                    # Évite d'ajouter des doublons si le lien est déjà en cours ou en file
                    if (link_id and link_id in self.enqueued_ids) or (url in self.enqueued_urls):
                        continue

                    if link_id:
                        self.enqueued_ids.add(link_id)
                    self.enqueued_urls.add(url)

                    self.queue_count.set(self.queue_count.get() + 1)
                    self.download_queue.put((url, chat_id, msg_id, link_id, is_audio))
                    new_links_added += 1
                    fmt_label = " (Audio MP3)" if is_audio else ""
                    self._log(f"📌 En file{fmt_label} : {url[:50]}...", "info")

            if new_links_added > 0:
                self._save_pending_queue()
                self._log(f"📥 {new_links_added} nouveau(x) lien(s) ajouté(s) à la file.", "ok")

        except Exception:
            pass

    def _mark_done_on_vercel(self, link_id):
        if not link_id:
            return
        try:
            payload = json.dumps({"id": link_id}).encode("utf-8")
            req = urllib.request.Request(
                f"{VERCEL_API_URL}/api/mark-done",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {API_SECRET}"
                },
                method="POST"
            )
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            self._log(f"⚠️ Erreur mark-done : {e}", "warn")

    # ── Vérification dépendances ─────────────────────────────────────────────
    def _check_deps(self):
        """Vérifie yt-dlp et le met à jour automatiquement si version > 30 jours"""
        try:
            result = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, check=True)
            version_str = result.stdout.strip()  # ex: 2026.08.19
            self._log(f"✅ yt-dlp détecté : {version_str}", "ok")
            # Vérifier si la version est trop ancienne (> 30 jours)
            try:
                from datetime import datetime as _dt
                parts = version_str.split(".")
                ver_date = _dt(int(parts[0]), int(parts[1]), int(parts[2]))
                age_days = (_dt.now() - ver_date).days
                if age_days > 30:
                    self._log(f"🔄 yt-dlp a {age_days} jours — mise à jour automatique...", "warn")
                    threading.Thread(target=self._update_ytdlp, daemon=True).start()
            except Exception:
                pass  # Si on ne peut pas parser la version, on continue
        except Exception:
            self._log("⚠️ yt-dlp introuvable — installation en cours...", "warn")
            threading.Thread(target=self._install_ytdlp, daemon=True).start()

    def _install_ytdlp(self):
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "yt-dlp[default,curl-cffi]"], check=True)
            self._log("✅ yt-dlp installé avec succès !", "ok")
        except Exception as e:
            self._log(f"❌ Erreur installation yt-dlp : {e}", "error")

    def _update_ytdlp(self):
        """Met à jour yt-dlp vers la dernière version disponible"""
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"], check=True, capture_output=True)
            result = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True)
            new_ver = result.stdout.strip()
            self._log(f"✅ yt-dlp mis à jour → {new_ver}", "ok")
        except Exception as e:
            self._log(f"⚠️ Mise à jour yt-dlp échouée : {e}", "warn")

    # ── Interface graphique ──────────────────────────────────────────────────
    def _build_ui(self):
        # ── HEADER ────────────────────────────────────────────────────────
        header = tk.Frame(self, bg=BG, pady=0)
        header.pack(fill="x", padx=0, pady=0)

        header_inner = tk.Frame(header, bg=BG)
        header_inner.pack(fill="x", padx=25, pady=14)

        # Logo
        logo_frame = tk.Frame(header_inner, bg=BG)
        logo_frame.pack(side="left")
        tk.Label(logo_frame, text="▶ ", font=("Segoe UI", 16, "bold"), bg=BG, fg=ACCENT).pack(side="left")
        tk.Label(logo_frame, text="TikTok", font=FONT_TITLE, bg=BG, fg=ACCENT).pack(side="left")
        tk.Label(logo_frame, text=" Downloader Pro", font=FONT_TITLE, bg=BG, fg=TEXT).pack(side="left")

        # Stats & Bouton Historique (Feature 7)
        stats_frame = tk.Frame(header_inner, bg=BG)
        stats_frame.pack(side="right")

        # Badge statut bot
        self.bot_badge = tk.Label(stats_frame, text="● En attente de démarrage", font=("Segoe UI", 9, "bold"),
                                   bg="#1a1a1a", fg=ACCENT, padx=12, pady=5, relief="flat")
        self.bot_badge.pack(side="left", padx=(0, 15))

        # Compteur vidéos
        vid_frame = tk.Frame(stats_frame, bg=BG)
        vid_frame.pack(side="left", padx=(0, 10))
        self.lbl_total = tk.Label(vid_frame, textvariable=self.stats_total, font=("Segoe UI", 13, "bold"),
                                   bg=BG, fg=ACCENT2)
        self.lbl_total.pack(side="left")
        tk.Label(vid_frame, text=" éléments", font=FONT_SMALL, bg=BG, fg=MUTED).pack(side="left")

        # Bouton Fenêtre Historique (Feature 7)
        tk.Button(stats_frame, text="📜 Historique", command=self._open_history_window,
                  bg=CARD2, fg=TEXT, font=FONT_SMALL, relief="flat", padx=10, pady=4, cursor="hand2").pack(side="left", padx=(10, 0))

        # Séparateur
        sep = tk.Frame(self, bg=BORDER, height=1)
        sep.pack(fill="x")

        # Barre de progression visuelle (Feature 6)
        self.progress_bar = ttk.Progressbar(self, mode="indeterminate")

        # Zone de défilement
        canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.scroll_frame = tk.Frame(canvas, bg=BG)
        self.scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        content = self.scroll_frame

        # ── SECTION BOT TELEGRAM & REGLAGES ───────────────────────────────
        self._section_label(content, "🤖  Bot Telegram & Options")

        bot_card = tk.Frame(content, bg=CARD, bd=0)
        bot_card.pack(fill="x", padx=20, pady=(0, 15))
        bot_inner = tk.Frame(bot_card, bg=CARD)
        bot_inner.pack(fill="x", padx=20, pady=15)

        # Token
        token_row = tk.Frame(bot_inner, bg=CARD)
        token_row.pack(fill="x", pady=(0, 10))
        tk.Label(token_row, text="Token", font=FONT_SMALL, bg=CARD, fg=MUTED, width=8, anchor="w").pack(side="left")
        self.token_entry = tk.Entry(token_row, textvariable=self.bot_token, bg=BG2, fg=TEXT,
                                     relief="flat", font=FONT_SMALL, show="•", insertbackground=TEXT)
        self.token_entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(5, 5))
        self.eye_btn = tk.Button(token_row, text="👁", command=self._toggle_token_visibility,
                                  bg=BG2, fg=TEXT, relief="flat", font=("Segoe UI", 11), padx=8, cursor="hand2")
        self.eye_btn.pack(side="left")

        # Dossier
        folder_row = tk.Frame(bot_inner, bg=CARD)
        folder_row.pack(fill="x", pady=(0, 12))
        tk.Label(folder_row, text="Dossier", font=FONT_SMALL, bg=CARD, fg=MUTED, width=8, anchor="w").pack(side="left")
        tk.Entry(folder_row, textvariable=self.output_dir, bg=BG2, fg=TEXT,
                  relief="flat", font=FONT_SMALL, insertbackground=TEXT).pack(side="left", fill="x", expand=True, ipady=7, padx=(5, 5))
        tk.Button(folder_row, text="📁", command=self._browse, bg=BG2, fg=TEXT,
                   relief="flat", font=("Segoe UI", 11), padx=8, cursor="hand2").pack(side="left")

        # Sélecteur de Format (Feature 4 : Auto / Vidéo MP4 / Audio MP3)
        fmt_row = tk.Frame(bot_inner, bg=CARD)
        fmt_row.pack(fill="x", pady=(0, 12))
        tk.Label(fmt_row, text="Format", font=FONT_SMALL, bg=CARD, fg=MUTED, width=8, anchor="w").pack(side="left")
        
        fmt_options = [
            ("🤖 Auto (Détection / MP4)", "auto"),
            ("🎥 Vidéo MP4 HD", "video"),
            ("🎵 Audio MP3 Uniquement", "audio")
        ]
        for text_lbl, val in fmt_options:
            rb = tk.Radiobutton(fmt_row, text=text_lbl, value=val, variable=self.download_fmt,
                                bg=CARD, fg=TEXT2, selectcolor=BG2, activebackground=CARD,
                                activeforeground=TEXT, font=FONT_SMALL, command=self._save_settings)
            rb.pack(side="left", padx=(5, 12))

        # Toggles
        toggle_row = tk.Frame(bot_inner, bg=CARD)
        toggle_row.pack(fill="x", pady=(0, 12))
        self._toggle_btn(toggle_row, self.auto_reply, "Réponses automatiques Telegram")
        self._toggle_btn(toggle_row, self.skip_dupes, "Ignorer les doublons (historique)")
        self._toggle_btn(toggle_row, self.auto_start, "Reprise / Démarrage auto")

        # Bouton Démarrer / Arrêter
        self.conn_btn = tk.Button(bot_inner, text="▶  Démarrer le téléchargement",
                                   command=self._toggle_bot,
                                   bg=ACCENT2, fg="#000000", font=("Segoe UI", 10, "bold"),
                                   relief="flat", pady=10, cursor="hand2")
        self.conn_btn.pack(fill="x")

        # ── SECTION TÉLÉCHARGEMENT MANUEL ─────────────────────────────────
        self._section_label(content, "📋  Téléchargement Manuel")

        dl_card = tk.Frame(content, bg=CARD)
        dl_card.pack(fill="x", padx=20, pady=(0, 15))
        dl_inner = tk.Frame(dl_card, bg=CARD)
        dl_inner.pack(fill="x", padx=20, pady=15)

        # Boutons en-tête zone liens
        links_hdr = tk.Frame(dl_inner, bg=CARD)
        links_hdr.pack(fill="x", pady=(0, 5))
        tk.Label(links_hdr, text="Collez vos liens ou partages TikTok ici (ajoutez 'mp3' pour forcer l'audio)...", font=FONT_SMALL,
                  bg=CARD, fg=MUTED).pack(side="left")
        tk.Button(links_hdr, text="🗑 Vider", command=lambda: self.links_text.delete("1.0", "end"),
                   bg=CARD, fg=ACCENT, font=FONT_SMALL, relief="flat", padx=8, cursor="hand2").pack(side="right")
        tk.Button(links_hdr, text="📄 Importer TXT / CSV", command=self._import_file,
                   bg=CARD, fg=TEXT2, font=FONT_SMALL, relief="flat", padx=8, cursor="hand2").pack(side="right", padx=(0, 5))

        self.links_text = tk.Text(dl_inner, height=5, bg=BG2, fg=TEXT, font=FONT_MONO,
                                   relief="flat", padx=10, pady=8, insertbackground=TEXT)
        self.links_text.pack(fill="x")

        self.dl_btn = tk.Button(dl_inner, text="⬇  Télécharger la liste",
                                 command=self._start_manual_download,
                                 bg=ACCENT2, fg="#000000", font=("Segoe UI", 10, "bold"),
                                 relief="flat", pady=10, cursor="hand2")
        self.dl_btn.pack(fill="x", pady=(10, 0))

        # ── SECTION CONSOLE & LOG ─────────────────────────────────────────
        log_header = tk.Frame(content, bg=BG)
        log_header.pack(fill="x", padx=20, pady=(5, 5))
        tk.Label(log_header, text="📋  Journal des téléchargements", font=FONT_HEAD,
                  bg=BG, fg=TEXT).pack(side="left")

        # File d'attente et Boutons de contrôle
        queue_frame = tk.Frame(log_header, bg=BG)
        queue_frame.pack(side="right")
        tk.Label(queue_frame, text="File : ", font=FONT_SMALL, bg=BG, fg=MUTED).pack(side="left")
        tk.Label(queue_frame, textvariable=self.queue_count, font=("Segoe UI", 9, "bold"),
                  bg=BG, fg=ACCENT2).pack(side="left")

        # Boutons de Scroll Rapide dans le Journal
        tk.Button(queue_frame, text="⬆ Début", command=self._scroll_log_top,
                   bg=CARD2, fg=TEXT2, font=FONT_SMALL, relief="flat", padx=6, cursor="hand2").pack(side="left", padx=(10, 2))
        tk.Button(queue_frame, text="⬇ Fin", command=self._scroll_log_bottom,
                   bg=CARD2, fg=TEXT2, font=FONT_SMALL, relief="flat", padx=6, cursor="hand2").pack(side="left", padx=(2, 6))

        tk.Button(queue_frame, text="🗑 Effacer", command=self._clear_log,
                   bg=BG, fg=MUTED, font=FONT_SMALL, relief="flat", padx=8, cursor="hand2").pack(side="left", padx=(4, 0))

        log_card = tk.Frame(content, bg=CARD)
        log_card.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        # Cadre avec ascenseur vertical (Scrollbar) pour naviguer facilement
        log_box_frame = tk.Frame(log_card, bg=BG2)
        log_box_frame.pack(fill="both", expand=True, padx=10, pady=10)

        log_scrollbar = ttk.Scrollbar(log_box_frame, orient="vertical")
        self.log_box = tk.Text(log_box_frame, height=13, bg=BG2, fg=MUTED, font=FONT_MONO,
                                state="disabled", padx=10, pady=8, relief="flat",
                                yscrollcommand=log_scrollbar.set)
        log_scrollbar.config(command=self.log_box.yview)

        log_scrollbar.pack(side="right", fill="y")
        self.log_box.pack(side="left", fill="both", expand=True)

        # Défilement à la molette sur le journal sans faire défiler la fenêtre principale
        def _on_log_mousewheel(event):
            self.log_box.yview_scroll(int(-1 * (event.delta / 120)), "units")
            return "break"

        self.log_box.bind("<MouseWheel>", _on_log_mousewheel)

        self.log_box.tag_config("ok",    foreground=GREEN)
        self.log_box.tag_config("error", foreground=ACCENT)
        self.log_box.tag_config("warn",  foreground=YELLOW)
        self.log_box.tag_config("info",  foreground=ACCENT2)
        self.log_box.tag_config("time",  foreground=MUTED)

    def _section_label(self, parent, text):
        f = tk.Frame(parent, bg=BG)
        f.pack(fill="x", padx=20, pady=(15, 6))
        tk.Label(f, text=text, font=FONT_HEAD, bg=BG, fg=TEXT).pack(side="left")

    def _toggle_btn(self, parent, var, label_text):
        f = tk.Frame(parent, bg=CARD)
        f.pack(side="left", padx=(0, 20))
        indicator = tk.Label(f, text="●", font=("Segoe UI", 14), bg=CARD,
                              fg=GREEN if var.get() else MUTED)
        indicator.pack(side="left")

        def toggle():
            var.set(not var.get())
            indicator.config(fg=GREEN if var.get() else MUTED)
            self._save_settings()

        indicator.config(cursor="hand2")
        indicator.bind("<Button-1>", lambda e: toggle())
        tk.Label(f, text=f" {label_text}", font=FONT_SMALL, bg=CARD, fg=TEXT2,
                  cursor="hand2").pack(side="left")

    # ── Barre de progression visuelle (Feature 6) ─────────────────────────
    def _set_progress(self, active=True):
        self.after(0, lambda: self._update_progress_ui(active))

    def _update_progress_ui(self, active):
        if active:
            if not self.progress_bar.winfo_ismapped():
                self.progress_bar.pack(fill="x", before=self.scroll_frame.master)
                self.progress_bar.start(12)
        else:
            self.progress_bar.stop()
            if self.progress_bar.winfo_ismapped():
                self.progress_bar.pack_forget()

    # ── Visibilité du token ──────────────────────────────────────────────────
    def _toggle_token_visibility(self):
        if self.token_entry.cget("show") == "•":
            self.token_entry.config(show="")
        else:
            self.token_entry.config(show="•")

    # ── Log ─────────────────────────────────────────────────────────────────
    def _log(self, msg, tag="info"):
        self.after(0, lambda: self._update_log(msg, tag))

    def _update_log(self, msg, tag):
        self.log_box.config(state="normal")
        timestamp = datetime.now().strftime("[%H:%M:%S]")
        self.log_box.insert("end", f"{timestamp} ", "time")
        self.log_box.insert("end", msg + "\n", tag)
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def _clear_log(self):
        self.log_box.config(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.config(state="disabled")

    def _scroll_log_top(self):
        """Fait défiler le journal tout en haut"""
        self.log_box.yview_moveto(0.0)

    def _scroll_log_bottom(self):
        """Fait défiler le journal tout en bas"""
        self.log_box.yview_moveto(1.0)

    # ── Téléchargement manuel ───────────────────────────────────────────────
    def _start_manual_download(self):
        raw = self.links_text.get("1.0", "end-1c").strip()
        items = extract_tiktok_urls(raw)
        if not items:
            self._log("⚠️ Aucun lien TikTok valide détecté.", "warn")
            return
        added = 0
        for url, is_audio in items:
            if self.skip_dupes.get() and self._is_downloaded(url):
                self._log(f"⏭️ Déjà téléchargé (sauté) : {url[:45]}...", "warn")
                continue
            if url in self.enqueued_urls:
                continue
            self.enqueued_urls.add(url)
            self.queue_count.set(self.queue_count.get() + 1)
            self.download_queue.put((url, None, None, None, is_audio))
            added += 1
        if added > 0:
            self._save_pending_queue()
            self._log(f"📥 {added} élément(s) TikTok ajouté(s) à la file d'attente.", "ok")
            # Lance automatiquement le traitement si le worker était en attente
            self.download_active_event.set()
        else:
            self._log("ℹ️ Tous les liens saisis sont déjà téléchargés ou déjà en file.", "warn")

    # ── Traitement d'un téléchargement (Support MP3, MP4 HD & Diaporamas) ────
    def _process_download(self, url, chat_id, msg_id=None, link_id=None, is_audio_requested=False):
        # Vérification doublon
        if self.skip_dupes.get() and self._is_downloaded(url):
            self._log(f"⏭️ Déjà téléchargé (sauté) : {url[:50]}...", "warn")
            if chat_id and self.auto_reply.get():
                self._telegram_send(chat_id, "✅ Ce contenu est déjà dans l'historique.", reply_to=msg_id)
            if link_id:
                self._mark_done_on_vercel(link_id)
            return

        # Détermination du format final (GUI force > détection mot-clé)
        gui_fmt = self.download_fmt.get()
        if gui_fmt == "audio" or (gui_fmt == "auto" and is_audio_requested):
            download_audio = True
        else:
            download_audio = False

        out_dir = self.output_dir.get()
        os.makedirs(out_dir, exist_ok=True)
        type_str = "🎵 Audio MP3" if download_audio else "🎥 Vidéo MP4"
        self._log(f"🔍 Analyse ({type_str}) : {url[:50]}...", "info")

        # ── Moteur Principal : API Haute Vitesse (Direct MP4 HD / MP3 / Images) ──
        try:
            req = urllib.request.Request(
                "https://www.tikwm.com/api/",
                data=json.dumps({"url": url}).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=15) as res:
                api_data = json.loads(res.read().decode("utf-8"))

            if api_data.get("code") == 0 and "data" in api_data:
                d = api_data["data"]
                raw_title = d.get("title") or d.get("id") or ("TikTok Audio" if download_audio else "TikTok Video")
                clean_title = sanitize_filename(raw_title)
                video_description = d.get("title") or ""
                thumbnail_url = d.get("cover")
                images = d.get("images") or []

                # Cas diaporama de photos (si vidéo demandée)
                if images and not download_audio:
                    self._log(f"📸 Diaporama détecté ({len(images)} images) : {url[:50]}...", "warn")
                    slide_dir = os.path.join(out_dir, f"{clean_title}_images")
                    os.makedirs(slide_dir, exist_ok=True)
                    saved_count = 0
                    for idx, img_url in enumerate(images, 1):
                        try:
                            img_path = os.path.join(slide_dir, f"image_{idx:02d}.jpg")
                            r_img = urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"})
                            with urllib.request.urlopen(r_img, timeout=15) as r, open(img_path, "wb") as f:
                                f.write(r.read())
                            saved_count += 1
                        except Exception:
                            pass
                    
                    self._log(f"✅ Diaporama téléchargé : {saved_count}/{len(images)} images dans '{os.path.basename(slide_dir)}'", "ok")
                    self._save_download(url)
                    self._handle_slideshow(url, chat_id, msg_id, link_id, count=len(images))
                    return

                # Téléchargement Vidéo HD ou Audio MP3
                media_url = (d.get("music") or d.get("play")) if download_audio else (d.get("play") or d.get("wmplay"))
                if media_url:
                    ext = ".mp3" if download_audio else ".mp4"
                    dest_file = os.path.join(out_dir, f"{clean_title}{ext}")
                    part_file = dest_file + ".part"
                    
                    self._log(f"⬇️  Téléchargement {type_str} : {raw_title[:45]}...", "info")
                    r_media = urllib.request.Request(media_url, headers={"User-Agent": "Mozilla/5.0"})
                    try:
                        with urllib.request.urlopen(r_media, timeout=30) as r, open(part_file, "wb") as f:
                            while True:
                                if not self.download_active_event.is_set():
                                    raise InterruptedError("Arrêté par l'utilisateur")
                                chunk = r.read(64 * 1024)
                                if not chunk:
                                    break
                                f.write(chunk)

                        if os.path.exists(dest_file):
                            try: os.remove(dest_file)
                            except: pass
                        os.replace(part_file, dest_file)
                    except InterruptedError:
                        if os.path.exists(part_file):
                            try: os.remove(part_file)
                            except: pass
                        self._log(f"⏸ Téléchargement interrompu proprement : {raw_title[:40]}...", "warn")
                        # Réinsère dans la file pour reprise automatique
                        self.download_queue.put((url, chat_id, msg_id, link_id, download_audio))
                        self.queue_count.set(self.queue_count.get() + 1)
                        self._save_pending_queue()
                        return
                    except Exception as e_dl:
                        if os.path.exists(part_file):
                            try: os.remove(part_file)
                            except: pass
                        raise e_dl

                    self._log(f"✅ {type_str} Téléchargé : {os.path.basename(dest_file)}", "ok")
                    self._save_download(url)

                    if link_id:
                        self._mark_done_on_vercel(link_id)

                    if chat_id and self.auto_reply.get():
                        self._send_success_notification(
                            chat_id, url, raw_title, video_description,
                            os.path.basename(dest_file), thumbnail_url, msg_id, is_audio=download_audio
                        )
                    return
        except Exception as e:
            self._log(f"ℹ️ API directe : basculement vers moteur yt-dlp ({e})", "warn")

        # ── Moteur de Secours : yt-dlp ──
        video_title       = "TikTok " + ("Audio" if download_audio else "Vidéo")
        video_description = ""
        thumbnail_url     = None

        try:
            info_cmd = [sys.executable, "-m", "yt_dlp", "--dump-json", "--no-warnings", url]
            info_res = subprocess.run(info_cmd, capture_output=True, text=True, timeout=30)

            # Détection de diaporama (uniquement pour la vidéo)
            if not download_audio:
                if "/photo/" in url or "/photo/" in info_res.stderr or "/photo/" in info_res.stdout:
                    self._handle_slideshow(url, chat_id, msg_id, link_id)
                    return

            if info_res.returncode == 0:
                for line in info_res.stdout.splitlines():
                    if not line.strip():
                        continue
                    try:
                        metadata = json.loads(line)
                    except:
                        continue

                    if not download_audio and (metadata.get("_type") == "playlist" or "entries" in metadata):
                        self._handle_slideshow(url, chat_id, msg_id, link_id)
                        return

                    video_title       = metadata.get("title", video_title)
                    video_description = metadata.get("description", "")
                    thumbnail_url     = metadata.get("thumbnail")
                    break
        except Exception as e:
            self._log(f"⚠️ Analyse yt-dlp partielle : {e}", "warn")

        # Téléchargement via yt-dlp
        self._log(f"⬇️  Téléchargement {type_str} : {url[:50]}...", "info")
        
        if download_audio:
            cmd = [
                sys.executable, "-m", "yt_dlp",
                "-o", os.path.join(out_dir, "%(title)s.%(ext)s"),
                "-x",
                "--audio-format", "mp3",
                "--audio-quality", "0",
                "--no-playlist",
                url
            ]
        else:
            cmd = [
                sys.executable, "-m", "yt_dlp",
                "-o", os.path.join(out_dir, "%(title)s.%(ext)s"),
                "-f", "b",
                "--no-playlist",
                url
            ]

        # Tentative normale avec yt-dlp
        result = subprocess.run(cmd, capture_output=True, text=True)

        # Tentative avec cookies si nécessaire
        if result.returncode != 0 and ("rehydration" in result.stderr or "login" in result.stderr.lower() or "Unable to extract" in result.stderr):
            self._log("🍪 Réessai avec cookies navigateur...", "warn")
            for browser in ["chrome", "firefox", "edge"]:
                try:
                    cmd_cookie = cmd.copy()
                    cmd_cookie.insert(-1, "--cookies-from-browser")
                    cmd_cookie.insert(-1, browser)
                    result = subprocess.run(cmd_cookie, capture_output=True, text=True)
                    if result.returncode == 0:
                        self._log(f"✅ Réessai réussi avec cookies {browser} !", "ok")
                        break
                except Exception:
                    continue

        if result.returncode == 0:
            downloaded_file = sanitize_filename(video_title) + (".mp3" if download_audio else ".mp4")
            for line in result.stdout.splitlines():
                line = line.strip()
                if line.startswith("[download] Destination: "):
                    downloaded_file = os.path.basename(line[24:])
                elif line.startswith("[download] ") and "has already been downloaded" in line:
                    downloaded_file = os.path.basename(line[11:].split(" has already been downloaded")[0])

            self._log(f"✅ {type_str} Téléchargé : {video_title[:50]}", "ok")
            self._save_download(url)

            if link_id:
                self._mark_done_on_vercel(link_id)

            if chat_id and self.auto_reply.get():
                self._send_success_notification(
                    chat_id, url, video_title, video_description,
                    downloaded_file, thumbnail_url, msg_id, is_audio=download_audio
                )
        else:
            err_msg = result.stderr.strip()
            self._log(f"❌ Échec : {err_msg[:150]}", "error")
            self._save_failed(url, err_msg[:200], chat_id)
            if chat_id and self.auto_reply.get():
                self._telegram_send(chat_id, "❌ Erreur lors du téléchargement de ce lien.", reply_to=msg_id)
            if link_id:
                self._mark_done_on_vercel(link_id)

    # ── Sauvegarde des Diaporamas (Feature Slideshow History) ─────────────
    def _load_slideshows(self):
        if not os.path.exists(SLIDESHOW_FILE):
            return []
        with self.file_lock:
            try:
                with open(SLIDESHOW_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, list) else []
            except:
                return []

    def _save_slideshow(self, original_url, image_link, chat_id=None, sender_name=None):
        """Sauvegarde un lien de diaporama dans slideshow_history.json"""
        with self.file_lock:
            data = []
            if os.path.exists(SLIDESHOW_FILE):
                try:
                    with open(SLIDESHOW_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except: data = []
            entry = {
                "url":          original_url,
                "image_link":   image_link,
                "chat_id":      str(chat_id) if chat_id else None,
                "sender":       sender_name or "Manuel",
                "date":         datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            data.append(entry)
            with open(SLIDESHOW_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self._log(f"💾 Diaporama sauvegardé dans l'historique local.", "info")

    # ── Sauvegarde des Échecs (Feature Failed History) ─────────────────
    def _load_failed(self):
        if not os.path.exists(FAILED_FILE):
            return []
        with self.file_lock:
            try:
                with open(FAILED_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, list) else []
            except:
                return []

    def _save_failed(self, url, error_msg, chat_id=None):
        """Sauvegarde un lien en échec dans failed_history.json"""
        with self.file_lock:
            data = []
            if os.path.exists(FAILED_FILE):
                try:
                    with open(FAILED_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except: data = []
            entry = {
                "url":     url,
                "error":   error_msg,
                "chat_id": str(chat_id) if chat_id else None,
                "date":    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            data.append(entry)
            with open(FAILED_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self._log(f"💾 Lien en échec enregistré dans l'historique des erreurs.", "warn")

    def _handle_slideshow(self, url, chat_id, msg_id, link_id, count=0):
        """Gère la détection d'un diaporama : envoie le lien + sauvegarde locale"""
        parsed    = urllib.parse.urlsplit(url)
        clean_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        image_link = f"{IMAGE_SITE_URL}/?url={urllib.parse.quote(clean_url)}"

        count_text = f" ({count} images)" if count > 0 else ""
        self._log(f"📸 Diaporama{count_text} traité : {url[:50]}...", "ok")

        # ── Sauvegarde locale permanente du diaporama ──
        self._save_slideshow(clean_url, image_link, chat_id)

        if chat_id and self.auto_reply.get():
            msg = (
                f"📸 *Diaporama détecté{count_text} !*\n\n"
                f"Ce contenu est un diaporama de photos TikTok.\n"
                f"Les images ont été enregistrées localement et sont également visibles ici :\n\n"
                f"🔗 [Télécharger les images en ligne]({image_link})\n\n"
                f"_(Les images se chargent automatiquement !)_"
            )
            self._telegram_send(chat_id, msg, reply_to=msg_id, parse_mode="Markdown")

        if link_id:
            self._mark_done_on_vercel(link_id)

    def _send_success_notification(self, chat_id, url, title, description, filename, thumbnail_url, msg_id, is_audio=False):
        """Envoie une notification enrichie après téléchargement réussi"""
        safe_title    = title.replace("<", "&lt;").replace(">", "&gt;").replace("&", "&amp;")
        safe_desc     = description[:200].replace("<", "&lt;").replace(">", "&gt;").replace("&", "&amp;") if description else ""
        safe_filename = filename.replace("<", "&lt;").replace(">", "&gt;").replace("&", "&amp;")

        header_icon = "🎵 <b>Audio MP3 extrait !</b>" if is_audio else "✅ <b>Vidéo téléchargée !</b>"
        msg = f"{header_icon}\n\n"
        msg += f"📝 <b>Titre :</b> {safe_title}\n"
        if safe_desc:
            msg += f"📖 <b>Description :</b> {safe_desc}...\n"
        msg += f"🔗 <b>Lien :</b> {url}\n"
        msg += f"📁 <b>Fichier :</b> <code>{safe_filename}</code>"

        if thumbnail_url and not is_audio:
            self._telegram_send_photo(chat_id, thumbnail_url, msg, reply_to=msg_id)
        else:
            self._telegram_send(chat_id, msg, reply_to=msg_id, parse_mode="HTML")

    # ── Téléchargement Automatique & Polling ──────────────────────────────────
    def _toggle_bot(self):
        if self.bot_running:
            self.bot_running = False
            self.polling_active = False
            self.download_active_event.clear()
            self.conn_btn.config(text="▶  Démarrer le téléchargement", bg=ACCENT2, fg="#000000")
            self.bot_badge.config(text="● Téléchargement En pause", fg=YELLOW)
            self._log("⏹ Téléchargement mis en pause.", "warn")
            self._save_pending_queue()
            self._save_settings()
        else:
            self.bot_running = True
            self.polling_active = True
            self.download_active_event.set()
            self.conn_btn.config(text="⏹  Arrêter le téléchargement", bg=CARD2, fg=TEXT)
            self.bot_badge.config(text="● En cours (Check 15s)", fg=GREEN)
            self._log("▶ Téléchargement démarré. Vérification des liens toutes les 15s...", "ok")
            self._save_settings()
            self._start_polling_thread()
            # Lancement immédiat d'une vérification
            threading.Thread(target=self._fetch_pending_links, daemon=True).start()
            # Lancement du watchdog qui surveille et redémarre le thread si nécessaire
            threading.Thread(target=self._polling_watchdog, daemon=True).start()

    # ── Fenêtre / Gestionnaire d'Historique (Feature 7) ────────────────────
    def _open_history_window(self):
        top = tk.Toplevel(self)
        top.title("📜 Historique des Téléchargements & Diaporamas")
        top.geometry("720x540")
        top.configure(bg=BG)
        top.transient(self)

        # ── Onglets (Vidéos / Diaporamas) ────────────────────────────────
        notebook = ttk.Notebook(top)
        notebook.pack(fill="both", expand=True, padx=15, pady=15)

        # ── TAB 1 : Vidéos téléchargées ──────────────────────────────────
        tab_videos = tk.Frame(notebook, bg=BG)
        notebook.add(tab_videos, text="  🎥 Vidéos Téléchargées  ")

        tk.Label(tab_videos, text="Liste des vidéos téléchargées", font=FONT_SMALL, bg=BG, fg=MUTED).pack(anchor="w", padx=10, pady=(8, 4))

        vid_frame = tk.Frame(tab_videos, bg=CARD)
        vid_frame.pack(fill="both", expand=True, padx=10, pady=(0, 5))

        listbox = tk.Listbox(vid_frame, bg=BG2, fg=TEXT2, font=FONT_SMALL, relief="flat", highlightthickness=0)
        listbox.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        sb1 = ttk.Scrollbar(vid_frame, orient="vertical", command=listbox.yview)
        sb1.pack(side="right", fill="y", pady=8)
        listbox.config(yscrollcommand=sb1.set)

        history_items = self._load_history()
        for idx, item in enumerate(history_items, 1):
            listbox.insert("end", f"{idx}. {item}")

        btn_row1 = tk.Frame(tab_videos, bg=BG)
        btn_row1.pack(fill="x", padx=10, pady=(0, 8))

        def open_folder():
            os.startfile(self.output_dir.get()) if os.name == 'nt' else subprocess.run(['open', self.output_dir.get()])

        def clear_hist():
            if messagebox.askyesno("Confirmer", "Voulez-vous réinitialiser l'historique ?", parent=top):
                self._clear_history_data()
                listbox.delete(0, "end")

        tk.Button(btn_row1, text="📁 Ouvrir le dossier", command=open_folder, bg=CARD2, fg=TEXT, font=FONT_SMALL, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="left")
        tk.Button(btn_row1, text="🗑 Vider l'historique", command=clear_hist, bg=ACCENT, fg="#ffffff", font=FONT_SMALL, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right")

        # ── TAB 2 : Diaporamas sauvegardés ───────────────────────────────
        tab_slides = tk.Frame(notebook, bg=BG)
        notebook.add(tab_slides, text="  📸 Diaporamas  ")

        tk.Label(tab_slides, text="Diaporamas détectés — cliquez sur un lien pour l'ouvrir dans le navigateur", font=FONT_SMALL, bg=BG, fg=MUTED).pack(anchor="w", padx=10, pady=(8, 4))

        slide_frame = tk.Frame(tab_slides, bg=CARD)
        slide_frame.pack(fill="both", expand=True, padx=10, pady=(0, 5))

        slide_list = tk.Listbox(slide_frame, bg=BG2, fg=ACCENT2, font=FONT_SMALL, relief="flat",
                                highlightthickness=0, selectbackground=CARD2)
        slide_list.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        sb2 = ttk.Scrollbar(slide_frame, orient="vertical", command=slide_list.yview)
        sb2.pack(side="right", fill="y", pady=8)
        slide_list.config(yscrollcommand=sb2.set)

        slideshows = self._load_slideshows()
        slide_urls = []
        for idx, entry in enumerate(reversed(slideshows), 1):
            date_str = entry.get("date", "")[:16]
            label = f"{idx}. [{date_str}] {entry.get('url', '')[:55]}..."
            slide_list.insert("end", label)
            slide_urls.append(entry.get("image_link", entry.get("url", "")))

        def open_slide(event=None):
            sel = slide_list.curselection()
            if sel:
                link = slide_urls[sel[0]]
                import webbrowser
                webbrowser.open(link)
                self._log(f"🌐 Diaporama ouvert dans le navigateur.", "info")

        slide_list.bind("<Double-Button-1>", open_slide)
        slide_list.bind("<Return>", open_slide)

        btn_row2 = tk.Frame(tab_slides, bg=BG)
        btn_row2.pack(fill="x", padx=10, pady=(0, 8))

        tk.Label(btn_row2, text="💡 Double-cliquez sur un lien pour l'ouvrir", font=FONT_SMALL, bg=BG, fg=MUTED).pack(side="left")

        def clear_slides():
            if messagebox.askyesno("Confirmer", "Vider l'historique des diaporamas ?", parent=top):
                with self.file_lock:
                    with open(SLIDESHOW_FILE, "w", encoding="utf-8") as f:
                        json.dump([], f)
                slide_list.delete(0, "end")
                self._log("🗑️ Historique diaporamas vidé.", "warn")

        tk.Button(btn_row2, text="🗑 Vider diaporamas", command=clear_slides, bg=ACCENT, fg="#ffffff",
                  font=FONT_SMALL, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right")

        # ── TAB 3 : Téléchargements en Échec ─────────────────────────────
        tab_failed = tk.Frame(notebook, bg=BG)
        notebook.add(tab_failed, text="  ❌ Échecs & Erreurs  ")

        tk.Label(tab_failed, text="Liens n'ayant pas pu être téléchargés — double-cliquez pour relancer", font=FONT_SMALL, bg=BG, fg=MUTED).pack(anchor="w", padx=10, pady=(8, 4))

        fail_frame = tk.Frame(tab_failed, bg=CARD)
        fail_frame.pack(fill="both", expand=True, padx=10, pady=(0, 5))

        fail_list = tk.Listbox(fail_frame, bg=BG2, fg=ACCENT, font=FONT_SMALL, relief="flat",
                               highlightthickness=0, selectbackground=CARD2)
        fail_list.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        sb3 = ttk.Scrollbar(fail_frame, orient="vertical", command=fail_list.yview)
        sb3.pack(side="right", fill="y", pady=8)
        fail_list.config(yscrollcommand=sb3.set)

        failed_items = self._load_failed()
        fail_urls = []
        for idx, entry in enumerate(reversed(failed_items), 1):
            date_str = entry.get("date", "")[:16]
            url_str = entry.get("url", "")
            err_short = entry.get("error", "")[:40]
            label = f"{idx}. [{date_str}] {url_str[:45]}... | {err_short}"
            fail_list.insert("end", label)
            fail_urls.append(url_str)

        def retry_failed(event=None):
            sel = fail_list.curselection()
            if sel:
                target_url = fail_urls[sel[0]]
                if target_url in self.enqueued_urls:
                    messagebox.showinfo("Information", "Ce lien est déjà dans la file d'attente !", parent=top)
                    return
                self.enqueued_urls.add(target_url)
                self.queue_count.set(self.queue_count.get() + 1)
                self.download_queue.put((target_url, None, None, None, False))
                self._log(f"🔄 Relance manuelle ajoutée à la file : {target_url[:50]}...", "info")
                messagebox.showinfo("Relance", "Lien ré-ajouté à la file de téléchargement !", parent=top)

        def copy_failed_url():
            sel = fail_list.curselection()
            if sel:
                target_url = fail_urls[sel[0]]
                self.clipboard_clear()
                self.clipboard_append(target_url)
                messagebox.showinfo("Copié", "Lien copié dans le presse-papier !", parent=top)

        fail_list.bind("<Double-Button-1>", retry_failed)

        btn_row3 = tk.Frame(tab_failed, bg=BG)
        btn_row3.pack(fill="x", padx=10, pady=(0, 8))

        tk.Button(btn_row3, text="🔄 Relancer le lien", command=retry_failed, bg=ACCENT2, fg="#000000",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6, cursor="hand2").pack(side="left")
        tk.Button(btn_row3, text="📋 Copier le lien", command=copy_failed_url, bg=CARD2, fg=TEXT,
                  font=FONT_SMALL, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="left", padx=(10, 0))

        def clear_failed():
            if messagebox.askyesno("Confirmer", "Vider l'historique des échecs ?", parent=top):
                with self.file_lock:
                    with open(FAILED_FILE, "w", encoding="utf-8") as f:
                        json.dump([], f)
                fail_list.delete(0, "end")
                fail_urls.clear()
                self._log("🗑️ Historique des échecs vidé.", "warn")

        tk.Button(btn_row3, text="🗑 Vider les échecs", command=clear_failed, bg=ACCENT, fg="#ffffff",
                  font=FONT_SMALL, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right")

    # ── Fermeture propre de l'application (Feature 8) ─────────────────────
    def _on_closing(self):
        self.polling_active = False
        self.bot_running = False
        self.download_active_event.clear()
        self._save_pending_queue()
        self._save_settings()
        self.destroy()

    # ── Fichiers & Utilitaires ────────────────────────────────────────────
    def _browse(self):
        d = filedialog.askdirectory()
        if d:
            self.output_dir.set(d)
            self._save_settings()

    def _import_file(self):
        f = filedialog.askopenfilename(
            title="Importer des liens",
            filetypes=[("Fichiers texte/CSV", "*.txt *.csv"), ("Tous les fichiers", "*.*")]
        )
        if f:
            try:
                with open(f, "r", encoding="utf-8") as file:
                    content = file.read()
                    if "," in content and "\n" not in content:
                        content = content.replace(",", "\n")
                    self.links_text.insert("end", content + "\n")
                self._log(f"📄 Fichier importé : {os.path.basename(f)}", "ok")
            except Exception as e:
                self._log(f"❌ Erreur lecture fichier : {e}", "error")

    def _get_api_base(self):
        token = self.bot_token.get().strip()
        return f"https://api.telegram.org/bot{token}"

    def _telegram_send(self, chat_id, text, reply_to=None, parse_mode="HTML"):
        try:
            params = {"chat_id": str(chat_id), "text": text}
            if parse_mode:
                params["parse_mode"] = parse_mode
            if reply_to:
                params["reply_to_message_id"] = str(reply_to)
            url = f"{self._get_api_base()}/sendMessage?" + urllib.parse.urlencode(params)
            urllib.request.urlopen(url, timeout=10)
        except Exception as e:
            self._log(f"⚠️ Erreur envoi Telegram : {e}", "warn")

    def _telegram_send_photo(self, chat_id, photo_url, caption, reply_to=None):
        try:
            params = {
                "chat_id": str(chat_id),
                "photo": photo_url,
                "caption": caption[:1024],
                "parse_mode": "HTML"
            }
            if reply_to:
                params["reply_to_message_id"] = str(reply_to)
            url = f"{self._get_api_base()}/sendPhoto?" + urllib.parse.urlencode(params)
            urllib.request.urlopen(url, timeout=10)
        except Exception:
            self._telegram_send(chat_id, caption, reply_to=reply_to)

if __name__ == "__main__":
    try:
        app = TikTokDownloader()
        app.mainloop()
    except KeyboardInterrupt:
        print("\nApplication fermée proprement par l'utilisateur.")
        sys.exit(0)