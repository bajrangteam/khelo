# khelo-turn — the TURN relay for voice chat

Voice chat works without this. Two players on the same Wi‑Fi, or on an open
network, connect straight to each other and nothing is needed.

It is needed on **mobile data**. Most Indian carriers put phones behind
carrier‑grade NAT, which blocks a direct WebRTC connection and does so silently:
the call sits on "Waiting…" for ever with no error. A TURN relay carries the
audio instead. Cloudflare's TURN is free for the first **1,000 GB a month**,
which for a chess game is effectively unlimited — a voice call uses about
14 MB an hour, so 1,000 GB is roughly 71,000 hours.

Until this is set up, `chat.js` uses public STUN servers only and voice works
between two devices on the same or an open network.

## What you need

1. A Cloudflare account (the free plan is enough).
2. A TURN key from **Realtime → TURN Server → Create TURN key**.
   Save the **Key ID** and the **Secret** — the secret is shown once.

## Deploy

```bash
cd turn-worker
npx wrangler login
npx wrangler secret put TURN_KEY_ID          # paste the Key ID
npx wrangler secret put TURN_KEY_API_TOKEN   # paste the Secret
npx wrangler deploy
```

`wrangler` prints a URL like
`https://khelo-turn.<your-name>.workers.dev`.

## Point the game at it

Open `games/chess/chat.js` and set:

```js
const TURN_WORKER_URL = "https://khelo-turn.<your-name>.workers.dev/turn-credentials";
```

That is the only change. The relay is then used automatically when a direct
connection fails; when it succeeds, no relay traffic is billed at all.

## Why there is a Worker at all

The TURN secret cannot go in the page. Everything on GitHub Pages is public, so
a secret there is a secret given away. The Worker keeps it server-side and hands
out a short-lived credential (one hour) instead.

The Worker also checks that the caller is really signed in to Khelo — it sends
the caller's Firebase ID token to Google and only issues credentials if a real
user comes back. Without that check, anyone who found the URL could use your
relay.

## Free tier

| Thing | Cost |
| --- | --- |
| Cloudflare account, free plan | ₹0 |
| TURN, first 1,000 GB a month | ₹0 |
| TURN after that | $0.05 per GB |
| Workers, free plan | ₹0 |
| STUN (`stun.cloudflare.com`) | free, unlimited |

A chess voice call is about 14 MB an hour, one direction. You will not reach
1 GB, let alone 1,000.
