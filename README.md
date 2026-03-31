# 🎬 TikTok Downloader

Une application Windows avec interface graphique pour télécharger des vidéos TikTok automatiquement — manuellement ou via un **bot Telegram**.

---

## ✨ Fonctionnalités

- ⬇️ **Téléchargement automatique** des vidéos TikTok avec le titre comme nom de fichier
- 📋 **Saisie manuelle** de liens (un par ligne)
- 📂 **Import d'un fichier `.txt`** contenant une liste de liens
- 🤖 **Bot Telegram intégré** — envoyez un lien depuis votre téléphone, la vidéo se télécharge sur votre PC
- 📁 **Dossier de destination** personnalisable
- 📜 **Journal en temps réel** de chaque téléchargement
- 🪟 Convertissable en `.exe` Windows (aucun terminal requis)

---

## 📋 Prérequis

- **Python 3.8+** — [python.org](https://www.python.org/downloads/) *(cocher "Add to PATH" lors de l'installation)*
- **yt-dlp**

```bash
pip install yt-dlp
```

> Tkinter est inclus par défaut avec Python. Aucune autre dépendance requise.

---

## 🚀 Installation & Lancement

```bash
# 1. Cloner le dépôt
git clone https://github.com/votre-username/tiktok-downloader.git
cd tiktok-downloader

# 2. Installer yt-dlp
pip install yt-dlp

# 3. Lancer l'application
python tiktok_downloader.py
```

---

## 🤖 Configuration du Bot Telegram

1. Ouvrez Telegram et cherchez **@BotFather**
2. Tapez `/newbot` et suivez les instructions
3. Copiez le **token** reçu
4. Ouvrez `tiktok_downloader.py` et remplacez la ligne :

```python
BOT_TOKEN = "VOTRE_TOKEN_ICI"
```

5. Lancez l'application, cliquez sur **▶ Démarrer le bot**
6. Envoyez un lien TikTok à votre bot → la vidéo se télécharge automatiquement !

---

## 📂 Utiliser un fichier .txt

Créez un fichier texte avec un lien par ligne :

```
https://www.tiktok.com/@utilisateur/video/123456789
https://www.tiktok.com/@utilisateur/video/987654321
https://www.tiktok.com/@utilisateur/video/111222333
```

Dans l'application, cliquez sur **📂 Importer un fichier .txt** et sélectionnez votre fichier.

---

## 🪟 Créer un .exe Windows

Pour distribuer l'application sans avoir besoin de Python :

```bash
# Installer PyInstaller
pip install pyinstaller

# Générer le .exe
pyinstaller --onefile --windowed --name "TikTok Downloader" tiktok_downloader.py
```

Le fichier `.exe` sera disponible dans le dossier `dist/`.

> ⚠️ **yt-dlp doit être installé** (`pip install yt-dlp`) sur la machine qui exécute le `.exe`.

---

## 🗂️ Structure du projet

```
tiktok-downloader/
│
├── tiktok_downloader.py   # Application principale
└── README.md              # Documentation
```

---

## 🛠️ Technologies utilisées

| Outil | Rôle |
|---|---|
| Python + Tkinter | Interface graphique |
| yt-dlp | Téléchargement des vidéos |
| API Telegram Bot | Réception des liens via Telegram |
| PyInstaller | Compilation en .exe Windows |

---

## ⚠️ Avertissement

Ce projet est destiné à un **usage personnel uniquement**. Respectez les conditions d'utilisation de TikTok et les droits d'auteur des créateurs de contenu. Ne téléchargez que des vidéos pour lesquelles vous avez le droit de le faire.

---

## 📄 Licence

MIT License — libre d'utilisation, de modification et de distribution.
