# 🚀 TikTok Downloader Pro + Bot Telegram & Webhook Vercel

Application complète de téléchargement et d'automatisation pour TikTok (Vidéos MP4 HD, Audio MP3, Diaporamas photos) avec synchronisation en temps réel via Bot Telegram, base de données Upstash Redis et Serverless Webhook Vercel.

---

## 🌟 Fonctionnalités Principales

- **🎥 Téléchargement Vidéo MP4 HD** : Qualité maximale sans filigrane via `yt-dlp` et API directe haute vitesse.
- **🎵 Mode Audio MP3** : Extraction automatique du son/musique en ajoutant `#audio` ou `mp3` dans vos messages Telegram ou depuis l'interface.
- **📸 Gestionnaire de Diaporamas** : Détection automatique des publications photos TikTok, redirection web et sauvegarde locale permanente (`slideshow_history.json`).
- **🤖 Bot Telegram & File d'Attente Dynamique (15s)** : 
  - Récupération automatique et continue des liens envoyés sur Telegram.
  - **Ajout en temps réel** : Vous pouvez envoyer de nouveaux liens à tout moment, même pendant qu'un téléchargement est en cours ! Ils s'ajoutent directement à la fin de la file d'attente sans attendre la fin de la session.
  - **Système anti-doublon intelligent** : Aucun lien n'est dupliqué dans la file locale lors des vérifications périodiques.
- **🔄 Watchdog & Auto-Repair** : Surveillance continue du thread de polling pour garantir qu'aucun téléchargement n'est interrompu.
- **📜 Historique complet à 3 onglets** :
  1. *🎥 Vidéos Téléchargées*
  2. *📸 Diaporamas sauvegardés* (double-clic pour ouvrir dans le navigateur)
  3. *❌ Échecs & Erreurs* (avec bouton de relance automatique en 1 clic)
- **📜 Journal des téléchargements Interactif & Déroulant** :
  - **Barre de défilement verticale** intégrée pour parcourir facilement tout le journal.
  - **Boutons de navigation rapide** : `⬆ Début` (remonter au premier téléchargement) et `⬇ Fin` (descendre au dernier lien).
  - Défilement fluide à la **molette de souris** sans déplacer le reste de la page.
- **⏸ Reprise automatique là où vous vous étiez arrêté** :
  - Si vous cliquez sur **`⏹ Arrêter le téléchargement`** ou fermez l'application en cours de route, la file restante est automatiquement sauvegardée sur disque (`pending_queue.json`).
  - À la réouverture, l'application recharge exactement les vidéos non téléchargées et reprend le travail sans jamais retélécharger les fichiers déjà terminés !
  - Option **Reprise / Démarrage auto** pour relancer les téléchargements immédiatement à l'ouverture.
- **🛑 Démarrage & Pause à la demande** : L'application ne télécharge rien au lancement tant que vous n'avez pas choisi votre dossier et cliqué sur **Démarrer** (ou activé le démarrage auto).

---

## 📁 Structure du Projet

```
TikTok-Downloader/
│
├── tiktok_downloaderV1.py         # Application de bureau Python (Interface Tkinter)
├── README.md                      # Guide d'installation et de configuration
├── .gitignore                     # Fichiers exclus de Git
│
└── tiktok-bot-webhook/            # Serveur Webhook Serverless (Vercel)
    ├── vercel.json                # Configuration Vercel
    ├── package.json               # Dépendances Node.js (@upstash/redis)
    └── api/
        ├── webhook.js             # Réception des messages Telegram & filtrage TikTok Lite
        ├── pending.js             # API fournissant les liens en attente au PC
        └── mark-done.js           # API marquant les téléchargements terminés
```

---

## 🚀 Guide d'Installation & Configuration de A à Z

### ÉTAPE 1 : Prérequis sur votre Ordinateur

1. Installez **Python 3.10 ou supérieur** (cochez *"Add Python to PATH"* lors de l'installation).
2. Installez **Node.js (v18+)** si vous modifiez le Webhook localement.
3. Installez les dépendances Python requises :

```bash
pip install yt-dlp[default,curl-cffi]
```

---

### ÉTAPE 2 : Création du Bot Telegram

1. Ouvrez Telegram et recherchez **`@BotFather`**.
2. Envoyez la commande `/newbot`.
3. Donnez un **nom** à votre bot (ex: `Mon TikTok Downloader`), puis un **nom d'utilisateur** se terminant par `bot` (ex: `mon_tiktok_dl_bot`).
4. **BotFather** vous donnera un **Token d'API** (format : `1234567890:ABCdefGHIjklMNOpqrs...`).
5. Conservez précieusement ce Token !

---

### ÉTAPE 3 : Base de Données Gratuite (Upstash Redis)

1. Rendez-vous sur [Upstash.com](https://upstash.com) et créez un compte gratuit.
2. Cliquez sur **"Create Database"** (sélectionnez Redis, région proche de vous, plan Gratuit).
3. Dans les détails de votre base de données, faites défiler jusqu'à la section **REST API** et copiez :
   - `UPSTASH_REDIS_REST_URL` (ex : `https://xxxx-xxxxx.upstash.io`)
   - `UPSTASH_REDIS_REST_TOKEN` (ex : `AZxxASxx...`)

---

### ÉTAPE 4 : Déploiement du Webhook sur Vercel

1. Rendez-vous sur [Vercel.com](https://vercel.com) et connectez votre compte GitHub.
2. Cliquez sur **"Add New Project"** et importez le dépôt GitHub **`TikTok-Downloader`** (sélectionnez le dossier racine ou `tiktok-bot-webhook`).
3. Dans **Settings > Environment Variables**, ajoutez les 4 variables d'environnement suivantes :

| Nom de la variable           | Valeur                                                      |
| :--------------------------- | :---------------------------------------------------------- |
| `TELEGRAM_BOT_TOKEN`       | Votre token Telegram obtenu auprès de BotFather            |
| `UPSTASH_REDIS_REST_URL`   | Votre URL REST Upstash Redis                                |
| `UPSTASH_REDIS_REST_TOKEN` | Votre Token REST Upstash Redis                              |
| `API_SECRET`               | Un mot de passe secret de votre choix (ex: `monsecret123`)  |

4. Cliquez sur **Deploy**.
5. Une fois le déploiement terminé, Vercel vous donne une URL (ex : `https://mon-tiktok-webhook.vercel.app`).

---

### ÉTAPE 5 : Lier Telegram au Webhook Vercel

Ouvrez votre navigateur web et collez cette URL en remplaçant par votre Token et votre domaine Vercel :

```
https://api.telegram.org/bot<VOTRE_TELEGRAM_TOKEN>/setWebhook?url=https://<VOTRE_DOMAINE_VERCEL>/api/webhook
```

👉 Vous devez recevoir la réponse :

```json
{"ok": true, "result": true, "description": "Webhook was set"}
```

---

### ÉTAPE 6 : Lancement de l'Application sur PC (VS Code / Antigravity)

1. Ouvrez le projet dans **VS Code** ou **Antigravity IDE**.
2. Dans le fichier `tiktok_downloaderV1.py`, vérifiez les constantes (lignes 60-65) :

```python
VERCEL_API_URL  = "https://<VOTRE_DOMAINE_VERCEL>"
API_SECRET      = "monsecret123"   # Doit correspondre à la variable Vercel API_SECRET
IMAGE_SITE_URL  = "https://imagetiktok.vercel.app"
```

3. Exécutez l'application :

```bash
python tiktok_downloaderV1.py
```

---

## 🎯 Utilisation Quotidienne

1. **Lancement** : Ouvrez l'application. Elle reste en attente sans rien télécharger.
2. **Choix du dossier** : Sélectionnez votre dossier de téléchargement avec le bouton 📁.
3. **Démarrage** : Cliquez sur **`▶ Démarrer le téléchargement`**.
4. **Partage continu depuis votre téléphone** :
   - Envoyez simplement un lien TikTok sur votre Bot Telegram ➔ **Vidéo MP4 téléchargée sur le PC**.
   - Envoyez `https://vm.tiktok.com/... #audio` ou `mp3` ➔ **Audio MP3 extrait automatiquement**.
   - Envoyez un diaporama photos ➔ **Images téléchargées + lien web sauvegardé dans l'historique**.
   - 💡 **Envoi continu** : Vous pouvez continuer à envoyer des liens sur Telegram pendant que le logiciel télécharge. Ils s'ajouteront automatiquement à la file d'attente toutes les 15 secondes sans interrompre le travail en cours !
5. **Mode Manuel** : Vous pouvez aussi coller directement une liste de liens dans la zone de texte du logiciel et cliquer sur **`⬇ Télécharger la liste`**.

---

## 🛡️ Licence & Auteur

- **Développeur** : [Jose-moyo](https://github.com/Jose-moyo)
- **Email** : `Joselesagem@gmail.com`

