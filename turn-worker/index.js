// ---------------------------------------------------------------------------
// khelo-turn - a tiny Cloudflare Worker that hands out TURN credentials
//
// Cloudflare TURN is free for the first 1,000 GB a month, but the TURN key
// secret must never reach a browser. This Worker keeps it as a secret and gives
// each caller a short-lived credential instead.
//
// It also checks that the caller is really signed in to Khelo before handing
// anything out, because otherwise anyone who finds the URL can use the relay.
//
// Deploy: see README.md in this folder.
// ---------------------------------------------------------------------------

const FIREBASE_API_KEY = "AIzaSyCnlICK4v4E9-mqUVcguzIn2LaIfI_D7G8";
const ALLOWED_ORIGINS = [
  "https://bajrangteam.github.io",
  "http://localhost:8000",
  "http://127.0.0.1:8000",
];
const TTL = 3600;                 // one hour is plenty for a chess game

function cors(origin) {
  const ok = ALLOWED_ORIGINS.includes(origin) ? origin : ALLOWED_ORIGINS[0];
  return {
    "Access-Control-Allow-Origin": ok,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Max-Age": "86400",
    "Cache-Control": "no-store",
  };
}

/** Is this a real signed-in Khelo user? Ask Google. */
async function signedIn(idToken) {
  if (!idToken) return false;
  try {
    const res = await fetch(
      "https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=" +
        FIREBASE_API_KEY,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idToken }),
      },
    );
    if (!res.ok) return false;
    const data = await res.json();
    return !!(data && data.users && data.users.length);
  } catch (e) {
    return false;
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";
    const headers = cors(origin);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers });
    }
    if (url.pathname !== "/turn-credentials") {
      return new Response("Not found", { status: 404, headers });
    }
    if (!ALLOWED_ORIGINS.includes(origin)) {
      return new Response("Origin not allowed", { status: 403, headers });
    }

    const auth = request.headers.get("Authorization") || "";
    const idToken = auth.startsWith("Bearer ") ? auth.slice(7) : "";
    if (!(await signedIn(idToken))) {
      return new Response("Sign in first", { status: 401, headers });
    }

    const res = await fetch(
      "https://rtc.live.cloudflare.com/v1/turn/keys/" + env.TURN_KEY_ID +
        "/credentials/generate-ice-servers",
      {
        method: "POST",
        headers: {
          Authorization: "Bearer " + env.TURN_KEY_API_TOKEN,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ttl: TTL }),
      },
    );

    if (!res.ok) {
      return new Response("Could not generate credentials", {
        status: 502, headers,
      });
    }

    // { iceServers: [...] } - exactly what RTCPeerConnection wants
    const data = await res.json();
    return new Response(JSON.stringify(data), {
      status: 200,
      headers: Object.assign({ "Content-Type": "application/json" }, headers),
    });
  },
};
