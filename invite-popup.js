// ---------------------------------------------------------------------------
// Khelo - the invite that arrives while you are looking
//
// A friend sends an invite. If you are anywhere on the site with the page
// open, a card appears in the middle of the screen with Accept and Decline.
// If you are not here, nothing happens: the invite waits in Friends > Mail,
// exactly as it did before.
//
// Loaded by every page, so "anywhere on the site" means anywhere.
// ---------------------------------------------------------------------------

import { watch, listInvites, dismissInvite, gameOfRoom } from "./friends.js?v=80";

const GAME_NAME = { chess: "Chess", ludo: "Ludo", battle: "Battle" };
const AUTO_CLOSE_MS = 60000;      // then it goes back to the mail

const SEEN_KEY = "khelo_seen_invites";

function loadSeen() {
  try {
    const raw = localStorage.getItem(SEEN_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    return new Set(Array.isArray(arr) ? arr : []);
  } catch (e) { return new Set(); }
}

function remember() {
  try {
    // keep the list short: only the last forty matter
    localStorage.setItem(SEEN_KEY,
      JSON.stringify([...handled].slice(-40)));
  } catch (e) {}
}

let handled = loadSeen();         // invites already put on screen
let showing = null;               // the invite on screen right now
let timer = null;

const CSS = `
.kp-wrap {
  position: fixed; inset: 0; z-index: 2147483000;
  display: flex; align-items: center; justify-content: center;
  background: rgba(8, 6, 4, 0.62);
  padding: 20px;
}
.kp-card {
  width: min(360px, 92vw);
  padding: 22px 20px 18px;
  border-radius: 16px;
  background: linear-gradient(180deg, #241a12 0%, #191210 100%);
  border: 1px solid rgba(255, 235, 210, 0.18);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.6);
  text-align: center;
  color: #f2e9dc;
  font-family: inherit;
}
.kp-who {
  font-size: 12px; font-weight: 800; letter-spacing: 0.08em;
  text-transform: uppercase; color: #9d8d78; margin: 0 0 8px;
}
.kp-title { font-size: 19px; font-weight: 700; margin: 0 0 4px; }
.kp-sub { font-size: 13px; color: #b6a48d; margin: 0 0 16px; }
.kp-code {
  display: inline-block; margin: 0 0 18px; padding: 8px 16px;
  border-radius: 10px; background: rgba(47, 168, 79, 0.14);
  border: 1px solid rgba(47, 168, 79, 0.4);
  font-size: 20px; font-weight: 800; letter-spacing: 0.16em; color: #6ee89a;
}
.kp-row { display: flex; gap: 10px; }
.kp-btn {
  flex: 1 1 0; padding: 12px 10px; font: inherit; font-size: 14px;
  font-weight: 700; border-radius: 10px; border: 0; cursor: pointer;
}
.kp-yes { background: #2fa84f; color: #06210f; }
.kp-no { background: rgba(255, 235, 210, 0.12); color: #e8ddcc; }
.kp-btn:active { transform: translateY(1px); }
`;

function styleOnce() {
  if (document.getElementById("kp-style")) return;
  const s = document.createElement("style");
  s.id = "kp-style";
  s.textContent = CSS;
  document.head.appendChild(s);
}

function keyOf(iv) {
  return [iv.uid, iv.room, iv.at].join("|");
}

function close() {
  if (timer) { clearTimeout(timer); timer = null; }
  if (showing && showing.el && showing.el.parentNode) {
    showing.el.parentNode.removeChild(showing.el);
  }
  showing = null;
  // let the next one through
  setTimeout(check, 400);
}

async function accept(iv, card) {
  // Clear it first. Accepting used to just navigate away, so the invite stayed
  // in the database and the same card came back on the next page.
  handled.add(keyOf(iv));
  remember();
  try { await dismissInvite(iv.uid); } catch (e) {}

  let game = iv.game || "";
  if (!game) {
    try { game = await gameOfRoom(iv.room); } catch (e) { game = ""; }
  }
  game = String(game || "ludo").toLowerCase();
  if (!GAME_NAME[game]) game = "ludo";
  try { localStorage.setItem("khelo_room", iv.room); } catch (e) {}
  // absolute from this file's own location: a relative path would resolve
  // inside games/chess/ when the popup appears on a game page
  const root = new URL("./", import.meta.url).href;
  location.href = root + "games/" + game + "/?room=" +
                  encodeURIComponent(iv.room);
}

async function decline(iv) {
  try { await dismissInvite(iv.uid); } catch (e) {}
}

function show(iv) {
  styleOnce();
  const el = document.createElement("div");
  el.className = "kp-wrap";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-modal", "true");

  const card = document.createElement("div");
  card.className = "kp-card";

  const game = String(iv.game || "").toLowerCase();
  const gameName = GAME_NAME[game] || "a game";

  const who = document.createElement("p");
  who.className = "kp-who";
  who.textContent = iv.username || "A friend";

  const title = document.createElement("p");
  title.className = "kp-title";
  title.textContent = "invites you to " + gameName;

  const sub = document.createElement("p");
  sub.className = "kp-sub";
  sub.textContent = "Join the room and play?";

  const code = document.createElement("div");
  code.className = "kp-code";
  code.textContent = iv.room;

  const row = document.createElement("div");
  row.className = "kp-row";

  const yes = document.createElement("button");
  yes.className = "kp-btn kp-yes";
  yes.type = "button";
  yes.textContent = "Accept";

  const no = document.createElement("button");
  no.className = "kp-btn kp-no";
  no.type = "button";
  no.textContent = "Decline";

  row.appendChild(yes); row.appendChild(no);
  card.appendChild(who); card.appendChild(title); card.appendChild(sub);
  card.appendChild(code); card.appendChild(row);
  el.appendChild(card);
  document.body.appendChild(el);

  showing = { iv, el };

  yes.addEventListener("click", () => { accept(iv, card); });
  no.addEventListener("click", async () => { await decline(iv); close(); });

  // tapping the dark area declines nothing - it just hides the card, so the
  // invite stays waiting in the mail
  el.addEventListener("click", (ev) => { if (ev.target === el) close(); });

  timer = setTimeout(close, AUTO_CLOSE_MS);
}

async function check() {
  if (showing) return;
  let list = [];
  try { list = await listInvites(); } catch (e) { return; }
  if (!list || !list.length) return;

  const fresh = list.filter((iv) => iv.room && !handled.has(keyOf(iv)));
  if (!fresh.length) return;

  const iv = fresh[0];
  handled.add(keyOf(iv));
  remember();
  show(iv);
}

// An invite that has been withdrawn or already dealt with must not pop later.
function forget(room) {
  handled = new Set([...handled].filter((k) => !k.includes("|" + room + "|")));
}

let started = false;

export function start() {
  if (started) return;
  started = true;
  watch(() => { check(); });
  // the first look, in case the inbox was already full when the page opened
  setTimeout(check, 1200);
}

start();
