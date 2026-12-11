/**
 * Lightweight external keep-alive pinger for Render free tier.
 * Pings GET /health (zero DB/ML load, zero user impact) on an interval.
 *
 * Usage:
 *   node backend/scripts/keepalive.js
 *   KEEPALIVE_URL=https://ragify-l7s4.onrender.com/health KEEPALIVE_INTERVAL_MIN=10 node backend/scripts/keepalive.js
 */

const TARGET_URL = (process.env.KEEPALIVE_URL || "https://ragify-l7s4.onrender.com/health").trim();
const INTERVAL_MIN = Math.max(1, Number(process.env.KEEPALIVE_INTERVAL_MIN || 10));
const INTERVAL_MS = INTERVAL_MIN * 60 * 1000;
const TIMEOUT_MS = 10000;

async function ping() {
  const ts = new Date().toISOString();
  try {
    const res = await fetch(TARGET_URL, {
      method: "GET",
      headers: { "User-Agent": "Ragify-KeepAlive/1.0" },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    console.log(`[${ts}] PING ${TARGET_URL} -> ${res.status}`);
  } catch (err) {
    console.error(`[${ts}] PING ${TARGET_URL} FAILED:`, err?.message || err);
  }
}

console.log(`Starting Ragify keep-alive pinger every ${INTERVAL_MIN} min -> ${TARGET_URL}`);
ping();

const timer = setInterval(ping, INTERVAL_MS);

function shutdown() {
  clearInterval(timer);
  process.exit(0);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
