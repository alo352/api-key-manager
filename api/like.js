export default async function handler(req, res) {
  const uid = String(req.query.uid || req.body?.uid || "").trim();
  const server_name = String(req.query.server_name || req.body?.server_name || "").trim();

  if (!uid || !server_name) {
    return res.status(400).json({ ok: false, error: "uid ва server_name ҳатмист." });
  }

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

  try {
    let keys = defaultKeys;
    if (url && token) {
      const raw = await redisCommand(url, token, ["GET", STATS_KEY]);
      if (raw) {
        const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
        if (Array.isArray(parsed) && parsed.length) keys = parsed;
      }
    }

    const activeKeyObj = keys.find((k) => k.status === "ACTIVE") || keys[0];
    const apiKey = activeKeyObj.apiKey || process.env.FF_API_KEY || "FSB955196CE5F51F80";
    const baseUrl = activeKeyObj.apiUrl || "https://firstsmmpanel.shop/ffapi/like";

    const sep = baseUrl.includes("?") ? "&" : "?";
    const targetUrl = `${baseUrl}${sep}uid=${encodeURIComponent(uid)}&server_name=${encodeURIComponent(server_name)}&key=${encodeURIComponent(apiKey)}`;

    const apiRes = await fetch(targetUrl);
    const apiData = await apiRes.json().catch(() => ({}));

    const isSuccess = apiData.success === true || apiData.status === "success";
    if (isSuccess) {
      const givenLikes = Number(apiData.LikesGivenByAPI ?? apiData.likes_given ?? 0) || 0;

      if (apiData.total_limit !== undefined && apiData.total_limit !== null) {
        const t = Number(apiData.total_limit);
        if (Number.isFinite(t) && t > 0) activeKeyObj.totalLimit = t;
      }

      if (apiData.remaining_limit !== undefined && apiData.remaining_limit !== null) {
        const rem = Number(apiData.remaining_limit);
        const tot = Number(activeKeyObj.totalLimit) || 0;
        if (Number.isFinite(rem) && tot >= rem) {
          activeKeyObj.used = Math.max(0, tot - rem);
        } else {
          activeKeyObj.used = (Number(activeKeyObj.used) || 0) + 1;
        }
      } else {
        activeKeyObj.used = (Number(activeKeyObj.used) || 0) + 1;
      }

      activeKeyObj.requests = (Number(activeKeyObj.requests) || 0) + 1;
      activeKeyObj.likes = (Number(activeKeyObj.likes) || 0) + givenLikes;

      if (url && token) {
        await redisCommand(url, token, ["SET", STATS_KEY, JSON.stringify(keys)]);
      }
    }

    return res.status(200).json({
      ok: isSuccess,
      api: apiData,
      stats: activeKeyObj
    });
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
