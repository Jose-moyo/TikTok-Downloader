import { Redis } from '@upstash/redis';

// ── Connexion à la base de données ──────────────────────────────
const redis = new Redis({
  url: process.env.UPSTASH_REDIS_REST_URL,
  token: process.env.UPSTASH_REDIS_REST_TOKEN,
});

// ── Marquer un lien comme téléchargé ────────────────────────────
export default async function handler(req, res) {
  // Seulement POST autorisé
  if (req.method !== 'POST') {
    return res.status(405).json({ error: 'Méthode non autorisée. Utilisez POST.' });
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
    const { id } = req.body || {};

    if (!id) {
      return res.status(400).json({
        error: 'Paramètre "id" manquant.',
        usage: 'POST { "id": "identifiant_du_lien" }',
      });
    }

    // 1. Essayer suppression directe par l'id
    let deleted = await redis.hdel('pending_links', String(id));

    // 2. Si non trouvé par ID direct, chercher par URL ou dans les valeurs
    if (deleted === 0) {
      const allLinks = await redis.hgetall('pending_links');
      if (allLinks) {
        for (const [key, val] of Object.entries(allLinks)) {
          let parsed = val;
          if (typeof val === 'string') {
            try { parsed = JSON.parse(val); } catch (e) {}
          }
          if (key === String(id) || (parsed && (parsed.id === id || parsed.url === id || parsed._redis_key === id))) {
            await redis.hdel('pending_links', key);
            deleted = 1;
            break;
          }
        }
      }
    }

    // Compter les liens restants
    const remaining = await redis.hlen('pending_links');

    // Toujours retourner 200 OK (idempotent, évite les erreurs 404 dans les logs)
    return res.status(200).json({
      ok: true,
      message: 'Lien marqué comme téléchargé.',
      deleted: deleted,
      remaining: remaining,
    });
  } catch (error) {
    console.error('Erreur mark-done:', error);
    return res.status(500).json({ error: 'Erreur interne du serveur.' });
  }
}