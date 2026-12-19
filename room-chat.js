// ---------------------------------------------------------------------------
// Khelo - talking in any room
//
// One module for every game that has online rooms (chess, ludo, battle).
//
//   Text  - messages in rooms/{code}/chat, in the Realtime Database the games
//           already use. Nothing to set up.
//
//   Voice - a direct WebRTC call between the players. Firebase carries only the
//           introductions; the audio goes straight from device to device.
//
// A TURN relay is offered because most Indian mobile carriers put phones behind
// carrier-grade NAT, which blocks a direct connection silently - the call just
// sits on "Waiting". Set TURN_WORKER_URL to your own Worker (see
// turn-worker/README.md) and the relay is used when a direct path fails. Leave
// it empty and voice still works on the same or an open network.
// ---------------------------------------------------------------------------

const SDK = "https://www.gstatic.com/firebasejs/10.12.2";

// Your Cloudflare Worker that hands out short-lived TURN credentials.
// Empty means STUN only, which is free and needs no account.
const TURN_WORKER_URL = "";

const STUN_ONLY = [
  { urls: "stun:stun.cloudflare.com:3478" },
  { urls: "stun:stun.l.google.com:19302" },
];

let db = null, api = null, uid = null, idToken = "";
let room = null, isHost = false, myName = "Player";
let chatRef = null, unsubChat = null;
let pc = null, localStream = null;
let iceQueue = [];        // candidates that arrived before the description
let rtcUnsubs = [];       // listeners to take back off when the call ends

/** Hand over any candidate that was waiting for the other side's description. */
function flushIce() {
  if (!pc || !pc.currentRemoteDescription || !iceQueue.length) return;
  const list = iceQueue.splice(0, iceQueue.length);
  list.forEach((c) => { try { pc.addIceCandidate(c); } catch (e) {} });
}

/** Tear a half-built call down without touching the button's label. */
function resetVoice() {
  if (localStream) {
    localStream.getTracks().forEach((t) => t.stop());
    localStream = null;
  }
  if (pc) { try { pc.close(); } catch (e) {} pc = null; }
  micOn = false;
}
let iceServers = STUN_ONLY;
let el = {};                  // the bits of the panel we own
let micOn = false, mounted = false;

function randomId(n) {
  const a = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let s = "";
  for (let i = 0; i < n; i++) s += a[Math.floor(Math.random() * a.length)];
  return s;
}

function withTimeout(promise, ms, what) {
  return Promise.race([
    Promise.resolve(promise),
    new Promise((_, reject) =>
      setTimeout(() => reject(new Error(what + " timed out")), ms)),
  ]);
}

async function ready() {
  if (db) return;
  const appMod = await import(`${SDK}/firebase-app.js`);
  const dbMod = await import(`${SDK}/firebase-database.js`);
  const app = appMod.getApps().length ? appMod.getApp() : appMod.initializeApp({
    apiKey: "AIzaSyCnlICK4v4E9-mqUVcguzIn2LaIfI_D7G8",
    authDomain: "khelo-1bfaa.firebaseapp.com",
    databaseURL: "https://khelo-1bfaa-default-rtdb.asia-southeast1.firebasedatabase.app",
    projectId: "khelo-1bfaa",
  });
  api = dbMod;
  db = dbMod.getDatabase(app);
  const authMod = await import(`${SDK}/firebase-auth.js`);
  let user = authMod.getAuth(app).currentUser;
  for (let i = 0; i < 40 && !user; i++) {
    await new Promise((r) => setTimeout(r, 100));
    user = authMod.getAuth(app).currentUser;
  }
  uid = user ? user.uid : randomId(8);
  try { idToken = user ? await user.getIdToken() : ""; } catch (e) { idToken = ""; }
}

// ---- the panel -----------------------------------------------------------

const CSS = `
.kc-wrap { display: flex; flex-direction: column; gap: 8px; margin-top: 4px; }
.kc-log {
  max-height: 150px; min-height: 60px; overflow-y: auto;
  display: flex; flex-direction: column; gap: 6px; padding: 8px 10px;
  border-radius: 10px; background: rgba(12,9,6,0.55);
  border: 1px solid rgba(255,235,210,0.10); -webkit-overflow-scrolling: touch;
}
.kc-msg { font-size: 13px; line-height: 1.35; color: #f0e8dc; word-break: break-word; }
.kc-msg.kc-mine { text-align: right; }
.kc-who {
  display: inline-block; margin-right: 6px; font-size: 11px;
  font-weight: 700; color: #9d8d78;
}
.kc-body { display: inline; }
.kc-row { display: flex; gap: 8px; }
.kc-input {
  flex: 1 1 auto; min-width: 0; padding: 10px 12px; font: inherit; font-size: 14px;
  color: #f4ecdf; background: rgba(18,13,9,0.9);
  border: 1px solid rgba(255,235,210,0.16); border-radius: 9px;
}
.kc-input::placeholder { color: #7f7264; }
.kc-input:focus {
  outline: none; border-color: rgba(47,168,79,0.7);
  box-shadow: 0 0 0 2px rgba(47,168,79,0.18);
}
.kc-send {
  flex: 0 0 auto; padding: 10px 16px; font: inherit; font-size: 13px;
  font-weight: 700; color: #06210f; background: #2fa84f; border: 0;
  border-radius: 9px; cursor: pointer;
}
.kc-mic {
  display: flex; align-items: center; justify-content: center; gap: 9px;
  width: 100%; padding: 11px 14px; font: inherit; font-size: 13px;
  font-weight: 700; color: #efe4d6; background: rgba(38,27,18,0.95);
  border: 1px solid rgba(255,235,210,0.16); border-radius: 9px; cursor: pointer;
}
.kc-mic-on {
  background: rgba(24,74,40,0.95); border-color: rgba(47,168,79,0.65);
  color: #d9ffe6;
}
.kc-dot {
  width: 9px; height: 9px; border-radius: 50%; background: #6b5d4d; flex: 0 0 auto;
}
.kc-dot-live {
  background: #34d058;
  animation: kcPulse 1.8s ease-out infinite;
}
.kc-dot-muted { background: #e0a03a; }
@keyframes kcPulse {
  0% { box-shadow: 0 0 0 0 rgba(52,208,88,0.55); }
  70% { box-shadow: 0 0 0 9px rgba(52,208,88,0); }
  100% { box-shadow: 0 0 0 0 rgba(52,208,88,0); }
}
@media (prefers-reduced-motion: reduce) { .kc-dot-live { animation: none; } }

/* a way to talk once the match has started */
.kc-fab {
  position: fixed; right: 14px; bottom: 14px; z-index: 60;
  width: 52px; height: 52px; border-radius: 50%; border: 0;
  background: #2fa84f; color: #06210f; font-size: 22px; line-height: 1;
  cursor: pointer; display: none; align-items: center; justify-content: center;
  box-shadow: 0 6px 18px rgba(0,0,0,0.45);
}
.kc-fab.kc-on { display: flex; }
.kc-fab:active { transform: translateY(1px); }

.kc-sheet {
  position: fixed; left: 0; right: 0; bottom: 0; z-index: 61;
  padding: 14px 14px 18px;
  background: rgba(18, 13, 9, 0.98);
  border-top: 1px solid rgba(255, 235, 210, 0.22);
  border-radius: 16px 16px 0 0;
  transform: translateY(110%);
  transition: transform 180ms ease;
  max-height: 76vh; overflow-y: auto;
}
.kc-sheet.kc-up { transform: translateY(0); }
.kc-sheet-head {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 8px;
}
.kc-sheet-title {
  font-size: 12px; font-weight: 800; letter-spacing: 0.06em;
  text-transform: uppercase; color: #9d8d78;
}
.kc-sheet-close {
  border: 0; background: transparent; color: #c9b79f;
  font-size: 22px; line-height: 1; cursor: pointer; padding: 0 4px;
}
@media (prefers-reduced-motion: reduce) { .kc-sheet { transition: none; } }
`;

function styleOnce() {
  if (document.getElementById("kc-style")) return;
  const s = document.createElement("style");
  s.id = "kc-style";
  s.textContent = CSS;
  document.head.appendChild(s);
}

/**
 * Put the talk panel inside `container`. Safe to call once per page; calling
 * again with the same container does nothing.
 */
let sheet = null, fab = null, homeSlot = null;

/** A round button that opens the panel during a match. */
function floatOnce() {
  if (fab) return;
  fab = document.createElement("button");
  fab.className = "kc-fab";
  fab.type = "button";
  fab.setAttribute("aria-label", "Talk");
  fab.textContent = "\uD83D\uDCAC";
  document.body.appendChild(fab);

  sheet = document.createElement("div");
  sheet.className = "kc-sheet";
  const head = document.createElement("div");
  head.className = "kc-sheet-head";
  const title = document.createElement("span");
  title.className = "kc-sheet-title";
  title.textContent = "Talk";
  const close = document.createElement("button");
  close.className = "kc-sheet-close";
  close.type = "button";
  close.setAttribute("aria-label", "Close");
  close.textContent = "\u00d7";
  head.appendChild(title); head.appendChild(close);
  sheet.appendChild(head);
  document.body.appendChild(sheet);

  close.addEventListener("click", () => {
    sheet.classList.remove("kc-up");
    if (homeSlot && el.wrap) homeSlot.appendChild(el.wrap);
  });
  fab.addEventListener("click", () => {
    if (!el.wrap) return;
    sheet.appendChild(el.wrap);
    sheet.classList.add("kc-up");
    if (el.input) el.input.focus();
  });
}

export function attach(container) {
  if (!container || mounted) return;
  homeSlot = container;
  styleOnce();
  container.innerHTML = "";

  const wrap = document.createElement("div");
  wrap.className = "kc-wrap";

  const log = document.createElement("div");
  log.className = "kc-log";

  const row = document.createElement("div");
  row.className = "kc-row";
  const input = document.createElement("input");
  input.className = "kc-input";
  input.type = "text";
  input.maxLength = 240;
  input.placeholder = "Say something…";
  input.autocomplete = "off";
  const send = document.createElement("button");
  send.className = "kc-send";
  send.type = "button";
  send.textContent = "Send";
  row.appendChild(input); row.appendChild(send);

  const mic = document.createElement("button");
  mic.className = "kc-mic";
  mic.type = "button";
  const dot = document.createElement("span");
  dot.className = "kc-dot";
  const mtext = document.createElement("span");
  mtext.textContent = "Start voice";
  mic.appendChild(dot); mic.appendChild(mtext);

  const note = document.createElement("div");
  note.className = "kc-note";
  note.style.cssText = "font-size:11px;font-weight:700;display:none;";

  wrap.appendChild(log); wrap.appendChild(row); wrap.appendChild(mic);
  wrap.appendChild(note);
  container.appendChild(wrap);

  el = { wrap, log, input, send, mic, dot, mtext, note };
  floatOnce();

  send.addEventListener("click", () => {
    sendChat(input.value, myName);
    input.value = "";
    input.focus();
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") { ev.preventDefault(); send.click(); }
  });
  mic.addEventListener("click", onMic);
  mounted = true;
}

function setMic(state) {
  const words = {
    off: "Start voice", asking: "Allow the microphone…",
    connecting: "Connecting…", waiting: "Waiting for the other player…",
    live: "Voice on", muted: "Muted", failed: "Voice failed - tap to retry",
    denied: "Microphone blocked", unsupported: "This browser cannot call",
  };
  if (!el.mtext) return;
  el.mtext.textContent = words[state] || state;
  el.mic.className = "kc-mic" +
    (state === "live" || state === "muted" ? " kc-mic-on" : "");
  el.dot.className = "kc-dot" +
    (state === "live" ? " kc-dot-live" : "") +
    (state === "muted" ? " kc-dot-muted" : "");
}

function renderLine(m) {
  const d = document.createElement("div");
  d.className = "kc-msg" + (m.mine ? " kc-mine" : "");
  const who = document.createElement("span");
  who.className = "kc-who";
  who.textContent = m.mine ? "You" : m.name;
  const body = document.createElement("span");
  body.className = "kc-body";
  body.textContent = m.text;
  d.appendChild(who); d.appendChild(body);
  return d;
}

// ---- text ----------------------------------------------------------------

export function watchChat() {
  if (!chatRef) return;
  if (unsubChat) unsubChat();
  unsubChat = api.onValue(api.query(chatRef, api.limitToLast(60)), (snap) => {
    if (!el.log) return;
    const out = [];
    snap.forEach((child) => {
      const v = child.val() || {};
      // a push key never starts with the uid, so every message looked like
      // somebody else's; the sender is stored in the message now
      const mine = v.u ? v.u === uid : String(child.key).indexOf(uid) === 0;
      out.push({ id: child.key, name: v.n || "Player", text: v.t || "",
                 at: +v.at || 0, mine: mine });
    });
    const atBottom = el.log.scrollHeight - el.log.scrollTop -
                     el.log.clientHeight < 40;
    el.log.innerHTML = "";
    out.forEach((m) => el.log.appendChild(renderLine(m)));
    if (atBottom) el.log.scrollTop = el.log.scrollHeight;
  });
}

let pending = [];          // messages typed before the connection was up

function say(state, msg) {
  if (!el.note) return;
  el.note.textContent = msg || "";
  el.note.style.display = msg ? "block" : "none";
  el.note.style.color = state === "bad" ? "#ff9d99" : "#9d8d78";
}

export function sendChat(text, name) {
  const body = String(text || "").trim().slice(0, 240);
  if (!body) return;

  if (!chatRef) {
    // not connected yet: hold the message and try again in a moment rather
    // than dropping it silently
    pending.push({ body, name });
    if (pending.length === 1) {
      say("ok", "Connecting…");
      setTimeout(function () {
        if (chatRef) flushPending();
        else if (pending.length) say("bad", "Not connected to the room. Try again.");
      }, 2500);
    }
    return;
  }
  flushPending();
  pushOne(body, name);
}

function flushPending() {
  const list = pending.splice(0, pending.length);
  list.forEach(function (m) { pushOne(m.body, m.name); });
  if (list.length) say("ok", "");
}

function pushOne(body, name) {
  if (!chatRef) return;
  try {
    const r = api.push(chatRef);
    Promise.resolve(api.set(r, {
      n: String(name || myName || "Player").slice(0, 20),
      t: body, at: Date.now(),
      u: uid || "",          // who wrote it; a push key is random
    })).then(function () {
      say("ok", "");
    }).catch(function (e) {
      // almost always the database rules: chat/ is not allowed
      say("bad", "Message blocked by the database rules.");
    });
  } catch (e) {
    say("bad", "Could not send the message.");
  }
}

// ---- voice ---------------------------------------------------------------

async function getIceServers() {
  if (!TURN_WORKER_URL) return STUN_ONLY;
  try {
    const appMod = await import(`${SDK}/firebase-app.js`);
    const authMod = await import(`${SDK}/firebase-auth.js`);
    const u = authMod.getAuth(appMod.getApp()).currentUser;
    if (u) idToken = await u.getIdToken();
  } catch (e) {}
  try {
    const res = await fetch(TURN_WORKER_URL, {
      cache: "no-store",
      headers: idToken ? { Authorization: "Bearer " + idToken } : {},
    });
    if (!res.ok) throw new Error("no credentials");
    const data = await res.json();
    if (data && Array.isArray(data.iceServers) && data.iceServers.length) {
      return data.iceServers;
    }
  } catch (e) {
    // no relay today: try a direct path rather than no call at all
  }
  return STUN_ONLY;
}

export function voiceSupported() {
  return !!(window.RTCPeerConnection && navigator.mediaDevices &&
            navigator.mediaDevices.getUserMedia);
}

async function onMic() {
  if (!voiceSupported()) { setMic("unsupported"); return; }
  if (pc && localStream) {
    // Always toggle. This used to be wrapped in `if (micOn)`, so the first tap
    // set micOn to false and every tap after that did nothing at all - the
    // microphone could be muted but never brought back.
    const live = toggleMute();
    if (live === null) return;          // no track to switch
    micOn = live;
    setMic(live ? "live" : "muted");
    return;
  }
  if (!db || !api || !room) {
    // the room connection is not up, so there is nowhere to exchange the
    // handshake. Say so instead of spinning on "Connecting…"
    setMic("failed");
    say("bad", "Not connected to the room yet. Wait a moment and tap again.");
    return;
  }
  micOn = true;
  try {
    await startVoice();
  } catch (e) {
    // nothing used to catch this, so any failure left the button spinning -
    // and a half-built pc meant every later tap did nothing at all
    resetVoice();
    setMic("failed");
    say("bad", "Voice could not start: " + (e && e.message ? e.message : "unknown"));
  }
}

function micProblem(e) {
  const name = (e && e.name) || "";
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return "Microphone permission was refused. Open the padlock in the " +
           "address bar, allow the microphone, then reload.";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "No microphone found on this device.";
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return "Another app is using the microphone. Close it and try again.";
  }
  if (name === "OverconstrainedError") {
    return "This microphone does not accept the audio settings.";
  }
  if (!navigator.mediaDevices) {
    return "This browser does not offer microphone access. The site must be " +
           "opened over https.";
  }
  return "Microphone could not start" +
         (e && e.message ? ": " + e.message : ".");
}

async function startVoice() {
  setMic("asking");
  const wanted = { audio: { echoCancellation: true, noiseSuppression: true,
                            autoGainControl: true }, video: false };
  try {
    localStream = await navigator.mediaDevices.getUserMedia(wanted);
  } catch (e) {
    // Some phones refuse the echo-cancelling options but are happy with a
    // plain audio request. Try that before giving up.
    if (e && (e.name === "OverconstrainedError" ||
              e.name === "NotSupportedError" ||
              e.name === "TypeError")) {
      try {
        localStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch (e2) {
        setMic("denied");
        say("bad", micProblem(e2));
        return;
      }
    } else {
      setMic("denied");
      say("bad", micProblem(e));
      return;
    }
  }

  iceServers = await getIceServers();
  setMic("connecting");
  pc = new RTCPeerConnection({ iceServers });
  localStream.getTracks().forEach((t) => pc.addTrack(t, localStream));

  pc.ontrack = (ev) => {
    let a = document.getElementById("kc-audio");
    if (!a) {
      a = document.createElement("audio");
      a.id = "kc-audio"; a.autoplay = true;
      a.style.display = "none";
      document.body.appendChild(a);
    }
    a.srcObject = ev.streams[0];
    a.play().catch(() => {});
  };
  pc.onconnectionstatechange = () => {
    if (!pc) return;
    const s = pc.connectionState;
    if (s === "connected") setMic("live");
    else if (s === "failed") setMic("failed");
    else if (s === "disconnected") setMic("waiting");
  };

  // One name per side, used by every part of the handshake. The addresses
  // used to be written under the player's Firebase uid while the other side
  // listened under "host"/"guest", so they were never seen and the call sat on
  // "Waiting for the other player" for ever.
  const role = isHost ? "host" : "guest";
  const mineIce = api.ref(db, `rooms/${room}/rtc/${role}/ice`);
  pc.onicecandidate = (ev) => {
    if (ev.candidate) api.push(mineIce, ev.candidate.toJSON());
  };

  const their = isHost ? "guest" : "host";
  if (isHost) {
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    try {
      // a write to a database that cannot be reached never resolves and never
      // rejects - it just hangs, and the button sat on "Connecting…" for ever
      await withTimeout(api.set(api.ref(db, `rooms/${room}/rtc/host`), {
        offer: { type: offer.type, sdp: offer.sdp }, at: Date.now(),
      }), 8000, "the offer");
    } catch (e) {
      setMic("failed");
      say("bad", "Could not reach the room database (" +
                 (e && e.message ? e.message : "no answer") +
                 "). Check the Firebase rules.");
      return;
    }
    rtcUnsubs.push(api.onValue(api.ref(db, `rooms/${room}/rtc/guest/answer`), async (snap) => {
      const v = snap.val();
      if (!v || !pc || pc.currentRemoteDescription) return;
      try { await pc.setRemoteDescription(new RTCSessionDescription(v)); } catch (e) {}
      flushIce();
    }));
  } else {
    rtcUnsubs.push(api.onValue(api.ref(db, `rooms/${room}/rtc/host/offer`), async (snap) => {
      const v = snap.val();
      if (!v || !pc || pc.currentRemoteDescription) return;
      try {
        await pc.setRemoteDescription(new RTCSessionDescription(v));
        const ans = await pc.createAnswer();
        await pc.setLocalDescription(ans);
        try {
          await withTimeout(api.set(api.ref(db, `rooms/${room}/rtc/guest/answer`),
                        { type: ans.type, sdp: ans.sdp, at: Date.now() }),
                        8000, "the answer");
        } catch (e) {
          setMic("failed");
          say("bad", "Could not reach the room database (" +
                     (e && e.message ? e.message : "no answer") + ").");
        }
      } catch (e) {}
      flushIce();
    }));
  }
  // Candidates can arrive before the other side's description is in place.
  // addIceCandidate throws then, and the candidate was lost for good - one of
  // the ways the call sat on "Connecting" until the watchdog fired.
  rtcUnsubs.push(api.onValue(api.ref(db, `rooms/${room}/rtc/${their}/ice`), (snap) => {
    snap.forEach((child) => {
      const c = child.val();
      if (!c || !pc) return;
      if (!pc.currentRemoteDescription) { iceQueue.push(c); return; }
      try { pc.addIceCandidate(c); } catch (e) {}
    });
  }));
  flushIce();

  setMic("waiting");

  // if the handshake never completes, say so rather than waiting silently
  if (watchdog) clearTimeout(watchdog);
  watchdog = setTimeout(function () {
    if (!pc || pc.connectionState === "connected") return;
    setMic("failed");
    say("bad", "Could not reach the other player. Both sides must tap Start " +
               "voice, and mobile data usually needs a relay.");
  }, 20000);
}

let watchdog = null;

export function toggleMute() {
  if (!localStream) return null;
  const t = localStream.getAudioTracks()[0];
  if (!t) return null;
  t.enabled = !t.enabled;
  return t.enabled;
}

function stopVoice() {
  if (watchdog) { clearTimeout(watchdog); watchdog = null; }
  // every listener this call added has to come back off, or a later room's
  // handshake is written into a pc that belongs to the previous one
  rtcUnsubs.forEach((un) => { try { un(); } catch (e) {} });
  rtcUnsubs = [];
  iceQueue = [];
  resetVoice();
  setMic("off");
}

// ---- opening and closing a room -----------------------------------------

/** Join the room's conversation. Call when a room opens. */
export async function open(code, hostFlag, name) {
  room = String(code || "").toUpperCase();
  isHost = !!hostFlag;
  myName = name || myName;
  // the button appears at once: if the connection is slow the player should
  // still see that there is a way to talk
  if (fab) fab.classList.add("kc-on");
  await ready();
  chatRef = api.ref(db, `rooms/${room}/chat`);
  watchChat();
  return room;
}

/** Leave it. Call when the room closes. */
export function close() {
  if (unsubChat) { unsubChat(); unsubChat = null; }
  stopVoice();
  if (db && api && room) {
    try {
      const role = isHost ? "host" : "guest";
      api.remove(api.ref(db, `rooms/${room}/rtc/${role}`));
      if (isHost) api.remove(api.ref(db, `rooms/${room}/rtc/guest`));
    } catch (e) {}
  }
  if (el.log) el.log.innerHTML = "";
  pending = [];
  if (el.note) el.note.style.display = "none";
  if (fab) fab.classList.remove("kc-on");
  if (sheet) {
    sheet.classList.remove("kc-up");
    if (homeSlot && el.wrap) homeSlot.appendChild(el.wrap);
  }
  chatRef = null;
  room = null;
}

export const myId = () => uid;
