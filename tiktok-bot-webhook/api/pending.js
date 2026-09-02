import { Redis } from '@upstash/redis';

// ── Connexion à la base de données ──────────────────────────────
const redis = new Redis({
  url: process.env.UPSTASH_REDIS_REST_URL,
  token: process.env.UPSTASH_REDIS_REST_TOKEN,
});

// ── Récupérer tous les liens en attente ─────────────────────────
export default async function handler(req, res) {
  // Seulement GET autorisé
  if (req.method !== 'GET') {
    return res.status(405).json({ error: 'Méthode non autorisée. Utilisez GET.' });
  }

  // ── Vérification de la clé secrète ────────────────────────
  const apiSecret = process.env.API_SECRET;
  if (apiSecret) {
    const authHeader = req.headers['authorization'];
    if (!authHeader || authHeader !== `Bearer ${apiSecret}`) {
      return res.status(401).json({ error: 'Non autorisé. Clé API invalide.' });
    }
  }

  try {
    // Récupérer tout le hash "pending_links"
    const allLinks = await redis.hgetall('pending_links');

    // Si vide ou null
    if (!allLinks || Object.keys(allLinks).length === 0) {
      return res.status(200).json({
        links: [],
        count: 0,
        message: 'Aucun lien en attente.',
      });
    }

    // Parser chaque valeur
    const links = [];
    for (const [key, value] of Object.entries(allLinks)) {
      try {
        let obj = null;
        if (typeof value === 'string') {
          obj = JSON.parse(value);
        } else if (typeof value === 'object' && value !== null) {
          obj = value;
        }
        if (obj) {
          // Toujours s'assurer que id correspond à la clé dans Redis
          if (!obj.id) obj.id = key;
          obj._redis_key = key;
          links.push(obj);
        }
      } catch (parseErr) {
        console.warn(`Impossible de parser la clé ${key}:`, parseErr);
      }
    }

    // Trier par date (les plus anciens d'abord)
    links.sort((a, b) => new Date(a.timestamp || a.horodatage || 0) - new Date(b.timestamp || b.horodatage || 0));

    return res.status(200).json({
      links: links,
      count: links.length,
      message: `${links.length} lien(s) en attente.`,
    });
  } catch (error) {
    console.error('Erreur récupération liens:', error);
    return res.status(500).json({ error: 'Erreur interne du serveur.' });
  }
}