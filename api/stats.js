export default async function handler(req, res) {
  const { url, token } = getRedisConfig();
  const STATS_KEY = "ff_api_manager_keys_v1";

  const defaultKeys = [
    {
      id: "key-12",
      name: "KEY #12",
      status: "ACTIVE",
      totalLimit: 100,
      used: 0,
      likes: 0,
      requests: 0,
      apiKey: process.env.FF_API_KEY || "FSB955196CE5F51F80",
      apiUrl: "https://firstsmmpanel.shop/ffapi/like"
    }
  ];

  if (!url || !token) {
    return res.status(200).json({ ok: true, keys: defaultKeys });
  }

  try {
    if (req.method === "GET") {
      const raw = await redisCommand(url, token, ["GET", STATS_KEY]);
      if (!raw) {
        await redisCommand(url, token, ["SET", STATS_KEY, JSON.stringify(defaultKeys)]);
        return res.status(200).json({ ok: true, keys: defaultKeys });
      }
      const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
      return res.status(200).json({
        ok: true,
        keys: Array.isArray(parsed) && parsed.length ? parsed : defaultKeys
      });
    }

    if (req.method === "POST") {
      const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body;
      const keys = Array.isArray(body?.keys) ? body.keys : null;
      if (!keys || !keys.length) {
        return res.status(400).json({ ok: false, error: "Рӯйхати калидҳо холӣ аст." });
      }
      await redisCommand(url, token, ["SET", STATS_KEY, JSON.stringify(keys)]);
      return res.status(200).json({ ok: true, keys });
    }

    return res.status(405).json({ ok: false, error: "Method not allowed" });
  } catch (err) {
    return res.status(500).json({ ok: false, error: err.message });
  }
}

function getRedisConfig() {
  const url = (process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL || "").replace(/\/+$/, "");
  const token = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN || "";
  return { url, token };
}

async function redisCommand(url, token, command) {
  const r = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify(command)
  });
  const data = await r.json();
  if (!r.ok || data.error) {
    throw new Error(data.error || "Redis error");
  }
  return data.result;
}
