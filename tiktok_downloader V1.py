import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import subprocess
import sys
import os
import json
import urllib.request
import urllib.parse
import time

# ── Configuration ─────────────────────────────────────────────────
BOT_TOKEN = "7003391538:AAEZZctoJ75f9RyQX4y0mXcvRRb4eEj-i1M"
API_BASE  = f"https://api.telegram.org/bot{BOT_TOKEN}"

# ── Couleurs & style ──────────────────────────────────────────────
BG      = "#0d0d0d"
CARD    = "#161616"
ACCENT  = "#fe2c55"
ACCENT2 = "#25f4ee"
TEXT    = "#ffffff"
MUTED   = "#888888"

FONT_TITLE = ("Segoe UI", 22, "bold")
FONT_LABEL = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_MONO  = ("Consolas", 9)

# ─────────────────────────────────────────────────────────────────
class TikTokDownloader(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TikTok Downloader + Bot Telegram")
        self.geometry("740x680")
        self.minsize(620, 580)
        self.configure(bg=BG)
        self.resizable(True, True)

        self.output_dir  = tk.StringVar(value=os.path.expanduser("~/Videos/TikTok"))
        self.bot_running = False
        self.bot_thread  = None
        self.offset      = 0
        self.running_dl  = False
        self.file_label  = tk.StringVar(value="Aucun fichier importé")

        self._build_ui()
        self._check_deps()

    # ── Vérification dépendances ──────────────────────────────────
    def _check_deps(self):
        try:
            subprocess.run(["yt-dlp", "--version"], capture_output=True, check=True)
            self._log("✅  yt-dlp détecté.", "ok")
        except FileNotFoundError:
            self._log("⚠  yt-dlp introuvable — installation en cours...", "warn")
            threading.Thread(target=self._install_ytdlp, daemon=True).start()

    def _install_ytdlp(self):
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "yt-dlp"],
                           capture_output=True, check=True)
            self._log("✅  yt-dlp installé avec succès !", "ok")
        except Exception as e:
            self._log(f"❌  Impossible d'installer yt-dlp : {e}", "error")

    # ── Construction UI ───────────────────────────────────────────
    def _build_ui(self):

        # ── Header ──
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=30, pady=(24, 0))
        tk.Label(header, text="TikTok", font=FONT_TITLE, bg=BG, fg=ACCENT).pack(side="left")
        tk.Label(header, text=" Downloader", font=FONT_TITLE, bg=BG, fg=TEXT).pack(side="left")
        tk.Label(self, text="Collez des liens, importez un fichier .txt ou utilisez le bot Telegram.",
                 font=FONT_SMALL, bg=BG, fg=MUTED).pack(anchor="w", padx=30)
        tk.Frame(self, height=2, bg=ACCENT).pack(fill="x", padx=30, pady=(10, 14))

        # ── Bot Telegram ──
        bot_card = tk.Frame(self, bg=CARD)
        bot_card.pack(fill="x", padx=30, pady=(0, 12))

        top_row = tk.Frame(bot_card, bg=CARD)
        top_row.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(top_row, text="🤖  Bot Telegram",
                 font=("Segoe UI", 10, "bold"), bg=CARD, fg=ACCENT2).pack(side="left")
        self.bot_status = tk.Label(top_row, text="● Arrêté", font=FONT_SMALL, bg=CARD, fg=ACCENT)
        self.bot_status.pack(side="left", padx=(10, 0))

        bot_btn_row = tk.Frame(bot_card, bg=CARD)
        bot_btn_row.pack(fill="x", padx=14, pady=(6, 10))
        self.start_btn = tk.Button(bot_btn_row, text="▶  Démarrer le bot",
                                   command=self._toggle_bot,
                                   bg=ACCENT2, fg="#000000",
                                   font=("Segoe UI", 9, "bold"),
                                   relief="flat", bd=0, cursor="hand2",
                                   padx=14, pady=6,
                                   activebackground="#1dd8d3", activeforeground="#000000")
        self.start_btn.pack(side="left")
        tk.Label(bot_btn_row,
                 text="Envoyez un lien TikTok à votre bot → téléchargement automatique",
                 font=FONT_SMALL, bg=CARD, fg=MUTED).pack(side="left", padx=(10, 0))

        # ── Zone liens manuels (petite, hauteur fixe) ──
        lbl_row = tk.Frame(self, bg=BG)
        lbl_row.pack(fill="x", padx=30, pady=(0, 4))
        tk.Label(lbl_row, text="Liens TikTok manuels (un par ligne)",
                 font=FONT_LABEL, bg=BG, fg=TEXT).pack(side="left")

        txt_frame = tk.Frame(self, bg=ACCENT2, padx=1, pady=1)
        txt_frame.pack(fill="x", padx=30)          # fill="x" seulement, pas expand
        inner = tk.Frame(txt_frame, bg=CARD)
        inner.pack(fill="x")

        sb = tk.Scrollbar(inner)
        sb.pack(side="right", fill="y")

        self.links_text = tk.Text(
            inner,
            height=4,                               # ← petite zone : 4 lignes
            bg=CARD, fg=TEXT, insertbackground=ACCENT2,
            font=FONT_MONO, relief="flat", bd=0,
            padx=10, pady=8,
            selectbackground=ACCENT, selectforeground=TEXT,
            wrap="none", yscrollcommand=sb.set
        )
        self.links_text.pack(fill="x")
        sb.config(command=self.links_text.yview)

        self._ph = "https://www.tiktok.com/@user/video/123456\nhttps://www.tiktok.com/@user/video/789012"
        self.links_text.insert("1.0", self._ph)
        self.links_text.config(fg=MUTED)
        self.links_text.bind("<FocusIn>",  self._clear_ph)
        self.links_text.bind("<FocusOut>", self._add_ph)

        # ── Import fichier .txt ──
        import_frame = tk.Frame(self, bg=CARD)
        import_frame.pack(fill="x", padx=30, pady=(10, 0))

        left = tk.Frame(import_frame, bg=CARD)
        left.pack(fill="x", padx=14, pady=10)

        tk.Button(left, text="📂  Importer un fichier .txt",
                  command=self._import_txt,
                  bg="#2a2a2a", fg=TEXT,
                  font=("Segoe UI", 9, "bold"),
                  relief="flat", bd=0, cursor="hand2",
                  padx=14, pady=7,
                  activebackground="#3a3a3a", activeforeground=TEXT).pack(side="left")

        tk.Button(left, text="🗑",
                  command=self._clear_links,
                  bg="#2a2a2a", fg=MUTED,
                  font=FONT_SMALL, relief="flat", bd=0, cursor="hand2",
                  padx=10, pady=7,
                  activebackground="#3a3a3a", activeforeground=TEXT).pack(side="left", padx=(6, 0))

        self.file_lbl = tk.Label(left, textvariable=self.file_label,
                                  font=FONT_SMALL, bg=CARD, fg=MUTED)
        self.file_lbl.pack(side="left", padx=(12, 0))

        # ── Dossier destination ──
        dest = tk.Frame(self, bg=BG)
        dest.pack(fill="x", padx=30, pady=(12, 0))
        tk.Label(dest, text="Dossier de destination", font=FONT_LABEL, bg=BG, fg=TEXT).pack(anchor="w")

        row = tk.Frame(dest, bg=BG)
        row.pack(fill="x", pady=(4, 0))
        tk.Entry(row, textvariable=self.output_dir,
                 bg=CARD, fg=TEXT, insertbackground=ACCENT2,
                 relief="flat", font=FONT_SMALL, bd=0).pack(
                     side="left", fill="x", expand=True, ipady=7, ipadx=8)
        tk.Button(row, text="Parcourir", command=self._browse,
                  bg=ACCENT2, fg="#000000", font=FONT_SMALL,
                  relief="flat", cursor="hand2", bd=0, padx=12, pady=6,
                  activebackground="#1dd8d3", activeforeground="#000000").pack(side="left", padx=(6, 0))

        # ── Boutons action ──
        btn_frame = tk.Frame(self, bg=BG)
        btn_frame.pack(fill="x", padx=30, pady=(12, 0))

        self.dl_btn = tk.Button(btn_frame, text="⬇  Télécharger",
                                command=self._start_manual_download,
                                bg=ACCENT, fg=TEXT,
                                font=("Segoe UI", 11, "bold"),
                                relief="flat", bd=0, cursor="hand2",
                                padx=20, pady=10,
                                activebackground="#d4173f", activeforeground=TEXT)
        self.dl_btn.pack(side="left", fill="x", expand=True)

        tk.Button(btn_frame, text="🗑  Effacer log",
                  command=self._clear_log,
                  bg="#222222", fg=MUTED,
                  font=FONT_SMALL, relief="flat", bd=0, cursor="hand2",
                  padx=14, pady=10,
                  activebackground="#333333", activeforeground=TEXT).pack(side="left", padx=(6, 0))

        # ── Barre de progression ──
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TikTok.Horizontal.TProgressbar",
                        troughcolor=CARD, background=ACCENT, thickness=4)
        self.progress = ttk.Progressbar(self, mode="indeterminate",
                                        style="TikTok.Horizontal.TProgressbar")
        self.progress.pack(fill="x", padx=30, pady=(10, 0))

        # ── Journal ──
        tk.Label(self, text="Journal", font=FONT_LABEL, bg=BG, fg=MUTED).pack(
            anchor="w", padx=30, pady=(10, 2))

        log_frame = tk.Frame(self, bg=CARD)
        log_frame.pack(fill="both", expand=True, padx=30, pady=(0, 20))

        ls = tk.Scrollbar(log_frame)
        ls.pack(side="right", fill="y")

        self.log_box = tk.Text(log_frame, height=7,
                               bg=CARD, fg=MUTED, font=FONT_MONO,
                               relief="flat", bd=0, padx=10, pady=8,
                               state="disabled", yscrollcommand=ls.set)
        self.log_box.pack(fill="both", expand=True)
        ls.config(command=self.log_box.yview)
        self.log_box.tag_config("ok",    foreground=ACCENT2)
        self.log_box.tag_config("error", foreground=ACCENT)
        self.log_box.tag_config("warn",  foreground="#f5a623")
        self.log_box.tag_config("info",  foreground=TEXT)

    # ── Placeholder ───────────────────────────────────────────────
    def _clear_ph(self, _=None):
        if self.links_text.get("1.0", "end-1c") == self._ph:
            self.links_text.delete("1.0", "end")
            self.links_text.config(fg=TEXT)

    def _add_ph(self, _=None):
        if not self.links_text.get("1.0", "end-1c").strip():
            self.links_text.insert("1.0", self._ph)
            self.links_text.config(fg=MUTED)

    # ── Import fichier .txt ───────────────────────────────────────
    def _import_txt(self):
        path = filedialog.askopenfilename(
            title="Choisir un fichier de liens",
            filetypes=[("Fichiers texte", "*.txt"), ("Tous les fichiers", "*.*")]
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            links = [l.strip() for l in content.splitlines() if l.strip().startswith("http")]
            if not links:
                messagebox.showwarning("Fichier vide", "Aucun lien valide trouvé dans ce fichier.")
                return
            # Injecter dans la zone de texte
            self.links_text.config(fg=TEXT)
            self.links_text.delete("1.0", "end")
            self.links_text.insert("1.0", "\n".join(links))
            fname = os.path.basename(path)
            self.file_label.set(f"✅ {fname}  ({len(links)} lien(s) importé(s))")
            self.file_lbl.config(fg=ACCENT2)
            self._log(f"📂 Fichier importé : {fname} — {len(links)} lien(s)", "ok")
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible de lire le fichier :\n{e}")

    def _clear_links(self):
        self.links_text.delete("1.0", "end")
        self.links_text.insert("1.0", self._ph)
        self.links_text.config(fg=MUTED)
        self.file_label.set("Aucun fichier importé")
        self.file_lbl.config(fg=MUTED)

    # ── Helpers ───────────────────────────────────────────────────
    def _browse(self):
        d = filedialog.askdirectory(title="Choisir le dossier")
        if d:
            self.output_dir.set(d)

    def _clear_log(self):
        self.log_box.config(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.config(state="disabled")

    def _log(self, msg, tag="info"):
        def _do():
            self.log_box.config(state="normal")
            self.log_box.insert("end", msg + "\n", tag)
            self.log_box.see("end")
            self.log_box.config(state="disabled")
        self.after(0, _do)

    # ── Téléchargement ────────────────────────────────────────────
    def _download(self, links, chat_id=None):
        out_dir = self.output_dir.get()
        os.makedirs(out_dir, exist_ok=True)
        success = error = 0

        for i, url in enumerate(links, 1):
            self._log(f"[{i}/{len(links)}] {url[:65]}…")
            try:
                result = subprocess.run(
                    [
                        "yt-dlp",
                        "--no-overwrites",
                        "--sleep-interval", "1",
                        "-o", os.path.join(out_dir, "%(title)s.%(ext)s"),
                        url
                    ],
                    capture_output=True, text=True, encoding="utf-8"
                )
                if result.returncode == 0:
                    self._log("  ✅ Téléchargé avec succès", "ok")
                    success += 1
                    if chat_id:
                        self._telegram_reply(chat_id, f"✅ Vidéo téléchargée !\n{url[:60]}")
                else:
                    err = result.stderr.strip()[:150]
                    self._log(f"  ❌ Erreur : {err}", "error")
                    error += 1
                    if chat_id:
                        self._telegram_reply(chat_id, f"❌ Erreur pour :\n{url[:60]}")
            except FileNotFoundError:
                self._log("❌  yt-dlp introuvable. Installez : pip install yt-dlp", "error")
                break
            except Exception as e:
                self._log(f"  ❌ Exception : {e}", "error")
                error += 1

        self._log(f"🏁 Terminé — {success} réussi(s), {error} échoué(s).", "ok")
        self.after(0, self._done_dl)

    def _start_manual_download(self):
        if self.running_dl:
            return
        raw = self.links_text.get("1.0", "end-1c").strip()
        if not raw or raw == self._ph:
            messagebox.showwarning("Aucun lien", "Veuillez coller ou importer des liens TikTok.")
            return
        links = [l.strip() for l in raw.splitlines() if l.strip().startswith("http")]
        if not links:
            messagebox.showwarning("Aucun lien valide", "Aucun lien valide détecté.")
            return
        self._start_dl_ui()
        threading.Thread(target=self._download, args=(links,), daemon=True).start()

    def _start_dl_ui(self):
        self.running_dl = True
        self.dl_btn.config(state="disabled", text="Téléchargement…")
        self.progress.start(12)

    def _done_dl(self):
        self.progress.stop()
        self.dl_btn.config(state="normal", text="⬇  Télécharger")
        self.running_dl = False

    # ── Bot Telegram ──────────────────────────────────────────────
    def _toggle_bot(self):
        if self.bot_running:
            self.bot_running = False
            self.start_btn.config(text="▶  Démarrer le bot", bg=ACCENT2, fg="#000000")
            self.bot_status.config(text="● Arrêté", fg=ACCENT)
            self._log("🤖 Bot Telegram arrêté.", "warn")
        else:
            self.bot_running = True
            self.start_btn.config(text="⏹  Arrêter le bot", bg="#333333", fg=TEXT)
            self.bot_status.config(text="● En cours…", fg=ACCENT2)
            self._log("🤖 Bot Telegram démarré — envoyez un lien TikTok à votre bot !", "ok")
            self.bot_thread = threading.Thread(target=self._poll_loop, daemon=True)
            self.bot_thread.start()

    def _tg_get(self, method, params=None):
        url = f"{API_BASE}/{method}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            return None

    def _telegram_reply(self, chat_id, text):
        params = {"chat_id": chat_id, "text": text}
        url = f"{API_BASE}/sendMessage?" + urllib.parse.urlencode(params)
        try:
            urllib.request.urlopen(url, timeout=10)
        except Exception:
            pass

    def _poll_loop(self):
        self._log("🔄 Connexion à Telegram…", "info")
        while self.bot_running:
            params = {"timeout": 20, "offset": self.offset}
            data = self._tg_get("getUpdates", params)

            if not data or not data.get("ok"):
                time.sleep(3)
                continue

            for update in data.get("result", []):
                self.offset = update["update_id"] + 1
                msg = update.get("message", {})
                chat_id = msg.get("chat", {}).get("id")
                text = msg.get("text", "").strip()

                if not text or not chat_id:
                    continue

                if text.startswith("http") and "tiktok.com" in text:
                    self._log(f"📩 Telegram → lien reçu : {text[:60]}", "ok")
                    self._telegram_reply(chat_id, f"⬇️ Téléchargement en cours...\n{text[:60]}")
                    threading.Thread(target=self._download,
                                     args=([text], chat_id), daemon=True).start()
                elif text == "/start":
                    self._telegram_reply(chat_id,
                        "👋 Bonjour ! Envoyez-moi un lien TikTok et je le téléchargerai automatiquement sur votre ordinateur. 🎬")
                else:
                    self._telegram_reply(chat_id,
                        "⚠️ Envoyez un lien TikTok valide (commençant par https://www.tiktok.com/...)")

        self._log("🤖 Bot arrêté.", "warn")


# ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = TikTokDownloader()
    app.mainloop()
