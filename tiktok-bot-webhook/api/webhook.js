import { Redis } from '@upstash/redis';
import crypto from 'crypto';

// ── Connexion à la base de données ──────────────────────────────
const redis = new Redis({
  url: process.env.UPSTASH_REDIS_REST_URL,
  token: process.env.UPSTASH_REDIS_REST_TOKEN,
});

const TELEGRAM_TOKEN = process.env.TELEGRAM_BOT_TOKEN;

// ── Filtrage intelligent des URLs TikTok ────────────────────────
// Liste des URLs promotionnelles / inutiles à IGNORER
const BLACKLISTED_PATHS = [
  '/tiktoklite',
  '/download',
  '/referral',
  '/invite',
  '/legal',
  '/privacy',
  '/about',
];

/**
 * Vérifie si une URL est un vrai lien TikTok (vidéo ou photo)
 * et non un lien promotionnel ou publicitaire.
 */
function isValidTikTokUrl(url) {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.toLowerCase();
    const path = parsed.pathname.toLowerCase();

    // Domaines TikTok valides
    const validDomains = [
      'vm.tiktok.com',
      'vt.tiktok.com',
      'www.tiktok.com',
      'tiktok.com',
      'm.tiktok.com',
    ];

    if (!validDomains.includes(host)) return false;

    // Rejeter les chemins promotionnels connus
    for (const blacklisted of BLACKLISTED_PATHS) {
      if (path.startsWith(blacklisted)) return false;
    }

    // Pour vm.tiktok.com et vt.tiktok.com : toujours valide (liens courts)
    if (host === 'vm.tiktok.com' || host === 'vt.tiktok.com') return true;

    // Pour www.tiktok.com : doit contenir /video/ ou /photo/ ou /@
    if (host === 'www.tiktok.com' || host === 'tiktok.com' || host === 'm.tiktok.com') {
      return path.includes('/video/') || path.includes('/photo/') || path.startsWith('/@');
    }

    return false;
  } catch {
    return false;
  }
}

/**
 * Extrait toutes les URLs valides d'un texte de message Telegram.
 */
function extractTikTokUrls(text) {
  // Séparer par espaces et sauts de ligne
  const words = text.split(/[\s\n]+/);
  const validUrls = [];

  for (const word of words) {
    // Nettoyer la ponctuation autour du mot
    const cleaned = word.replace(/[.,;!?()[\]{}'"]+$/g, '').replace(/^[.,;!?()[\]{}'"]+/g, '');
    if (cleaned.startsWith('http') && isValidTikTokUrl(cleaned)) {
      validUrls.push(cleaned);
    }
  }

  return validUrls;
}

// ── Envoyer un message sur Telegram ─────────────────────────────
async function sendTelegramReply(chatId, text, replyToMessageId) {
  const params = new URLSearchParams({
    chat_id: String(chatId),
    text: text,
  });
  if (replyToMessageId) {
    params.append('reply_to_message_id', String(replyToMessageId));
  }

  try {
    await fetch(
      `https://api.telegram.org/bot${TELEGRAM_TOKEN}/sendMessage?${params.toString()}`
    );
  } catch (err) {
    console.error('Erreur envoi Telegram:', err);
  }
}

// ── Webhook principal ───────────────────────────────────────────
export default async function handler(req, res) {
  // Telegram envoie toujours en POST
  if (req.method !== 'POST') {
    return res.status(200).json({ ok: true, message: 'Webhook actif !' });
  }

  try {
    const update = req.body;
    const message = update?.message;

    // Pas de message ? On ignore (mises à jour de type "edited", etc.)
    if (!message || !message.text) {
      return res.status(200).json({ ok: true });
    }

    const text = message.text.trim();
    const chatId = message.chat.id;
    const messageId = message.message_id;
    const senderName = message.from?.first_name || 'Utilisateur';

    // ── Commande /start ───────────────────────────────────────
    if (text === '/start') {
      await sendTelegramReply(
        chatId,
        `👋 Bienvenue ${senderName} !\n\n` +
          `📥 Envoyez-moi un ou plusieurs liens TikTok.\n` +
          `💾 Ils seront sauvegardés en base de données.\n` +
          `💻 Lancez l'app sur votre PC pour tout télécharger.\n\n` +
          `✅ Les liens sont conservés indéfiniment !\n` +
          `📊 Tapez /status pour voir les liens en attente.`,
        messageId
      );
      return res.status(200).json({ ok: true });
    }

    // ── Commande /status ──────────────────────────────────────
    if (text === '/status') {
      const allLinks = await redis.hgetall('pending_links');
      const count = allLinks ? Object.keys(allLinks).length : 0;
      await sendTelegramReply(
        chatId,
        `📊 Statut actuel :\n\n` +
          `📥 Liens en attente : ${count}\n` +
          `💻 Lancez l'app pour les télécharger.`,
        messageId
      );
      return res.status(200).json({ ok: true });
    }

    // ── Commande /clear ───────────────────────────────────────
    if (text === '/clear') {
      await redis.del('pending_links');
      await sendTelegramReply(
        chatId,
        `🗑️ Tous les liens en attente ont été supprimés.`,
        messageId
      );
      return res.status(200).json({ ok: true });
    }

    // ── Extraire UNIQUEMENT les URLs TikTok valides du message ──
    const urls = extractTikTokUrls(text);

    if (urls.length === 0) {
      // Vérifier si le message contient un lien http
      const hasAnyUrl = text.split(/[\s\n]+/).some(w => w.startsWith('http'));
      if (hasAnyUrl) {
        // Répondre uniquement si le message contient un lien invalide/non-TikTok
        await sendTelegramReply(
          chatId,
          `⚠️ Aucun lien TikTok valide détecté.\n\n` +
          `Les liens promotionnels (tiktoklite, etc.) ou d'autres plateformes sont ignorés.\n\n` +
          `Envoyez uniquement un lien de vidéo ou diaporama TikTok.`,
          messageId
        );
      }
      // Si le message ne contient aucun lien (texte simple, discussion), le bot reste silencieux
      return res.status(200).json({ ok: true });
    }

    // ── Sauvegarder chaque lien dans Redis ────────────────────
    const fieldsToSet = {};
    for (const url of urls) {
      // Générer un ID basé sur le hash MD5 du lien pour éviter les doublons de la même URL
      const id = crypto.createHash('md5').update(url).digest('hex');

      const linkData = {
        id: id,
        url: url,
        chat_id: chatId,
        message_id: messageId,
        sender_name: senderName,
        timestamp: new Date().toISOString(),
      };

      fieldsToSet[id] = JSON.stringify(linkData);
    }

    // Effectuer une seule commande Redis pour tous les liens (réduction des requêtes)
    const savedCount = Object.keys(fieldsToSet).length;
    if (savedCount > 0) {
      await redis.hset('pending_links', fieldsToSet);
    }

    // ── Répondre avec confirmation ────────────────────────────
    const plural = savedCount > 1;
    await sendTelegramReply(
      chatId,
      `📥 ${savedCount} lien${plural ? 's' : ''} sauvegardé${plural ? 's' : ''} !\n\n` +
        `💾 Stocké${plural ? 's' : ''} en base de données.\n` +
        `💻 Sera${plural ? 'ont' : ''} téléchargé${plural ? 's' : ''} au prochain lancement de l'app.\n\n` +
        `📊 Tapez /status pour voir le total en attente.`,
      messageId
    );

    return res.status(200).json({ ok: true, saved: savedCount });
  } catch (error) {
    console.error('Erreur webhook:', error);
    // Toujours retourner 200 à Telegram pour éviter les retentatives
    return res.status(200).json({ ok: true });
  }
}
