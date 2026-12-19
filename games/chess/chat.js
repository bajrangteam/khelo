// ---------------------------------------------------------------------------
// Khelo Chess - talking in a room
//
// Two things live here:
//
//   Text  - messages in rooms/{code}/chat, in the same Realtime Database the
//           game already uses. Nothing new to set up.
//
//   Voice - a direct WebRTC call between the two players. Firebase only carries
//           the introductions (offer, answer, network addresses); after that the
//           audio goes straight from phone to phone.
//
// Why a TURN server is offered at all: most Indian mobile carriers put users
// behind carrier-grade NAT, which blocks a direct connection outright and does
// so silently - the call just sits on "connecting". A TURN relay fixes that.
// Set TURN_WORKER_URL below to your own Worker (see turn-worker/README.md) and
// the relay is used when a direct path fails. Leave it empty and the call still
// works between two devices on the same or an open network.
// ---------------------------------------------------------------------------

const SDK = "https://www.gstatic.com/firebasejs/10.12.2";

// Your Cloudflare Worker that hands out short-lived TURN credentials.
// Empty means "STUN only", which is free and needs no account.
const TURN_WORKER_URL = "";

const STUN_ONLY = [
  { urls: "stun:stun.cloudflare.com:3478" },
  { urls: "stun:stun.l.google.com:19302" },
];

let db = null, api = null, uid = null, room = null, idToken = "";
let chatRef = null, unsubChat = null;
let rtcRef = null, unsubOffer = null, unsubAnswer = null, unsubIce = null;
let pc = null, localStream = null, remoteAudio = null;
let isHost = false;
let iceServers = STUN_ONLY;

function randomId(n) {
  const a = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let s = "";
  for (let i = 0; i < n; i++) s += a[Math.floor(Math.random() * a.length)];
  return s;
}

async function ready() {
  if (db) return { api, db, uid };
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
  if (!user) {
    // the game has already signed in anonymously; wait a moment for it
    for (let i = 0; i < 40 && !user; i++) {
      await new Promise((r) => setTimeout(r, 100));
      user = authMod.getAuth(app).currentUser;
    }
  }
  uid = user ? user.uid : randomId(8);
  // the TURN worker checks this, so it is fetched while we are here
  try { idToken = user ? await user.getIdToken() : ""; } catch (e) { idToken = ""; }
  return { api, db, uid };
}

/** Point the module at a room. */
export async function open(code, hostFlag) {
  await ready();
  room = String(code || "").toUpperCase();
  isHost = !!hostFlag;
  chatRef = api.ref(db, `rooms/${room}/chat`);
  rtcRef = api.ref(db, `rooms/${room}/rtc`);
  return room;
}

export function close() {
  if (unsubChat) { unsubChat(); unsubChat = null; }
  stopVoice();
  chatRef = null; rtcRef = null; room = null;
}

export const myId = () => uid;

// ---- text ----------------------------------------------------------------

export function watchChat(cb) {
  if (!chatRef) return;
  if (unsubChat) unsubChat();
  unsubChat = api.onValue(api.query(chatRef, api.limitToLast(60)), (snap) => {
    const out = [];
    snap.forEach((child) => {
      const v = child.val() || {};
      out.push({ id: child.key, name: v.n || "Player", text: v.t || "",
                 at: +v.at || 0, mine: child.key.indexOf(uid) === 0 });
    });
    cb(out);
  });
}

export function sendChat(text, name) {
  if (!chatRef) return;
  const body = String(text || "").trim().slice(0, 240);
  if (!body) return;
  const r = api.push(chatRef);
  api.set(r, { n: String(name || "Player").slice(0, 20), t: body,
               at: Date.now() });
}

// ---- voice ---------------------------------------------------------------

async function getIceServers() {
  if (!TURN_WORKER_URL) return STUN_ONLY;
  try {
    // refresh the token first: it expires after an hour
    try {
      const appMod = await import(`${SDK}/firebase-app.js`);
      const authMod = await import(`${SDK}/firebase-auth.js`);
      const u = authMod.getAuth(appMod.getApp()).currentUser;
      if (u) idToken = await u.getIdToken();
    } catch (e) {}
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
    // no relay today: fall back to a direct path rather than no call at all
  }
  return STUN_ONLY;
}

export function voiceSupported() {
  return !!(window.RTCPeerConnection && navigator.mediaDevices &&
            navigator.mediaDevices.getUserMedia);
}

/**
 * Start a call. `onState` is told what is happening so the button can say it:
 * "asking", "waiting", "connecting", "live", "muted", "failed", "off".
 */
export async function startVoice(onState, onRemote) {
  if (!voiceSupported()) { onState("unsupported"); return; }
  if (pc) return;
  try {
    onState("asking");
    localStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true,
               autoGainControl: true },
      video: false,
    });
  } catch (e) {
    onState("denied");
    return;
  }

  iceServers = await getIceServers();
  onState("connecting");
  pc = new RTCPeerConnection({ iceServers });
  localStream.getTracks().forEach((t) => pc.addTrack(t, localStream));

  pc.ontrack = (ev) => {
    if (onRemote) onRemote(ev.streams[0]);
  };
  pc.onconnectionstatechange = () => {
    if (!pc) return;
    const s = pc.connectionState;
    if (s === "connected") onState("live");
    else if (s === "failed") onState("failed");
    else if (s === "disconnected") onState("waiting");
  };

  // this device's network addresses
  const myIce = api.ref(db, `rooms/${room}/rtc/${uid}/ice`);
  pc.onicecandidate = (ev) => {
    if (ev.candidate) api.push(myIce, ev.candidate.toJSON());
  };

  const mine = api.ref(db, `rooms/${room}/rtc/${uid}`);
  const theirs = api.ref(db, `rooms/${room}/rtc/${isHost ? "guest" : "host"}`);

  if (isHost) {
    // the host offers; one side must, or both wait for each other for ever
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    await api.set(api.ref(db, `rooms/${room}/rtc/host`), {
      offer: { type: offer.type, sdp: offer.sdp }, at: Date.now(),
    });
    unsubAnswer = api.onValue(api.ref(db, `rooms/${room}/rtc/guest/answer`),
      async (snap) => {
        const v = snap.val();
        if (!v || !pc || pc.currentRemoteDescription) return;
        try { await pc.setRemoteDescription(new RTCSessionDescription(v)); }
        catch (e) {}
      });
  } else {
    // the guest answers
    unsubOffer = api.onValue(api.ref(db, `rooms/${room}/rtc/host/offer`),
      async (snap) => {
        const v = snap.val();
        if (!v || !pc || pc.currentRemoteDescription) return;
        try {
          await pc.setRemoteDescription(new RTCSessionDescription(v));
          const ans = await pc.createAnswer();
          await pc.setLocalDescription(ans);
          await api.set(api.ref(db, `rooms/${room}/rtc/guest/answer`),
                        { type: ans.type, sdp: ans.sdp, at: Date.now() });
        } catch (e) {}
      });
  }

  // the other side's addresses
  unsubIce = api.onValue(api.ref(db, `rooms/${room}/rtc/${isHost ? "guest" : "host"}/ice`),
    (snap) => {
      snap.forEach((child) => {
        const c = child.val();
        if (c && pc) { try { pc.addIceCandidate(c); } catch (e) {} }
      });
    });

  onState("waiting");
}

export function toggleMute() {
  if (!localStream) return null;
  const t = localStream.getAudioTracks()[0];
  if (!t) return null;
  t.enabled = !t.enabled;
  return t.enabled;
}

export function stopVoice() {
  if (unsubOffer) { unsubOffer(); unsubOffer = null; }
  if (unsubAnswer) { unsubAnswer(); unsubAnswer = null; }
  if (unsubIce) { unsubIce(); unsubIce = null; }
  if (localStream) {
    localStream.getTracks().forEach((t) => t.stop());
    localStream = null;
  }
  if (pc) {
    try { pc.close(); } catch (e) {}
    pc = null;
  }
  // clear our half of the handshake so the next call starts clean
  if (db && api && room) {
    try {
      api.remove(api.ref(db, `rooms/${room}/rtc/${uid}`));
      if (isHost) api.remove(api.ref(db, `rooms/${room}/rtc/guest`));
    } catch (e) {}
  }
}

export const voiceOn = () => !!pc;
