// ---------------------------------------------------------------------------
// Khelo Ludo - rooms over Firebase Realtime Database
//
// Paste your Firebase project config below (Firebase console -> Project
// settings -> Your apps -> Web app -> Config). SETUP.md has the rest.
// ---------------------------------------------------------------------------

export const FIREBASE_CONFIG = {
  apiKey: "AIzaSyCnlICK4v4E9-mqUVcguzIn2LaIfI_D7G8",
  authDomain: "khelo-1bfaa.firebaseapp.com",
  databaseURL: "https://khelo-1bfaa-default-rtdb.asia-southeast1.firebasedatabase.app",
  projectId: "khelo-1bfaa",
  storageBucket: "khelo-1bfaa.firebasestorage.app",
  messagingSenderId: "606000164368",
  appId: "1:606000164368:web:dbba92dc91d3e846662495"
};

const SDK = "https://www.gstatic.com/firebasejs/10.12.2";
const ROOM_MAX_AGE = 3 * 60 * 60 * 1000;      // rooms older than this are junk

export function configured() {
  return !String(FIREBASE_CONFIG.apiKey).startsWith("PASTE");
}

let db = null, api = null, uid = null, room = null;
let stateRef = null, playersRef = null, metaRef = null, actionsRef = null;
let unsubPlayers = null, unsubMeta = null, unsubActions = null;
let isHost = false, hostId = "";
let lastPush = 0;

export const me = () => uid;
export const roomCode = () => room;
export const hosting = () => isHost;
export const host = () => hostId;

function randomId(n) {
  const a = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let s = "";
  for (let i = 0; i < n; i++) s += a[Math.floor(Math.random() * a.length)];
  return s;
}

async function load() {
  if (db) return;
  let appMod, dbMod;
  try {
    appMod = await import(`${SDK}/firebase-app.js`);
    dbMod = await import(`${SDK}/firebase-database.js`);
  } catch (e) {
    throw new Error("Firebase could not be loaded. Check your internet " +
                    "connection, then try again.");
  }
  // leave() clears `db`, so a second room re-ran this and Firebase threw
  // "app/duplicate-app" - reuse the app that is already there
  const app = appMod.getApps().length ? appMod.getApp()
                                     : appMod.initializeApp(FIREBASE_CONFIG);
  db = dbMod.getDatabase(app);
  api = dbMod;
  uid = await signIn(app) || randomId(6);
}

// Anonymous sign-in gives a uid that survives a reload, which is what lets
// someone rejoin their own seat. It can be switched off in the console, so a
// failure just means we fall back to a throwaway id.
async function signIn(app) {
  try {
    const authMod = await import(`${SDK}/firebase-auth.js`);
    const auth = authMod.getAuth(app);
    if (auth.currentUser) return auth.currentUser.uid;
    const cred = await authMod.signInAnonymously(auth);
    return (cred && cred.user && cred.user.uid) || null;
  } catch (e) {
    return null;
  }
}

// true/false as the socket comes and goes
export function watchConnection(cb) {
  if (!db) return;
  api.onValue(api.ref(db, ".info/connected"), (snap) => cb(!!snap.val()));
}

// Take the room over when the old host disappears. The new host already has
// the board, because it was rendering the host's snapshots all along.
export function claimHost() {
  if (!metaRef) return;
  isHost = true;
  hostId = uid;
  try { api.update(metaRef, { host: uid, migratedAt: Date.now() }); } catch (e) {}
}

function explain(err) {
  const msg = String((err && err.message) || err);
  if (msg.indexOf("PERMISSION_DENIED") >= 0) {
    return new Error("The database is refusing writes. In Firebase open " +
      "Realtime Database -> Rules and allow .read and .write (test mode).");
  }
  if (msg.indexOf("does not exist") >= 0 || msg.indexOf("not found") >= 0) {
    return new Error("This project has no Realtime Database yet. Open Firebase " +
      "-> Realtime Database -> Create Database.");
  }
  return new Error("Cannot reach the database. Check databaseURL in mp.js. (" +
                   msg + ")");
}

// Old rooms pile up because nobody deletes them. Clear out the stale ones
// whenever a new room is made.
async function sweepOldRooms() {
  try {
    const snap = await api.get(api.ref(db, "rooms"));
    if (!snap.exists()) return;
    const now = Date.now();
    const jobs = [];
    snap.forEach((child) => {
      const meta = (child.val() || {}).meta || {};
      const at = typeof meta.at === "number" ? meta.at : 0;
      if (at && now - at > ROOM_MAX_AGE) {
        jobs.push(api.remove(child.ref));
      }
    });
    await Promise.all(jobs);
  } catch (e) {
    // a failed sweep is not worth bothering the player about
  }
}

export async function enter(code, name) {
  await load();
  const wanted = String(code || "").trim().toUpperCase();

  if (wanted) {
    const snap = await api.get(api.ref(db, `rooms/${wanted}/meta`));
    if (!snap.exists()) throw new Error("No room called " + wanted);
    room = wanted;
    isHost = false;
    hostId = String((snap.val() || {}).host || "");
    // Chess is a game for two: turn the third arrival away instead of
    // quietly starting a three-way room nobody can play in.
    //
    // The count comes from snapshot.size. The current Realtime Database
    // DataSnapshot does not have numChildren() - that was the older typings -
    // and calling it threw "numChildren is not a function" the moment a guest
    // accepted an invite.
    const seats = await api.get(api.ref(db, `rooms/${wanted}/players`));
    const taken = typeof seats.size === "number" ? seats.size
                : Object.keys((seats.exists() && seats.val()) || {}).length;
    const mine = seats.exists() && seats.hasChild(uid);
    if (taken >= 2 && !mine) {
      throw new Error("That room is already full.");
    }
  } else {
    // pick a code nobody is using
    for (let attempt = 0; attempt < 6; attempt++) {
      const candidate = randomId(5);
      const taken = await api.get(api.ref(db, `rooms/${candidate}/meta`));
      if (taken.exists()) continue;
      room = candidate;
      break;
    }
    if (!room) throw new Error("Could not find a free room code. Try again.");
    isHost = true;
    hostId = uid;
    await sweepOldRooms();
    await api.set(api.ref(db, `rooms/${room}/meta`), {
      host: uid, state: "lobby", game: "chess", at: Date.now()
    });
  }

  playersRef = api.ref(db, `rooms/${room}/players`);
  stateRef = api.ref(db, `rooms/${room}/players/${uid}`);
  metaRef = api.ref(db, `rooms/${room}/meta`);
  actionsRef = api.ref(db, `rooms/${room}/actions`);

  // onDisconnect has to be armed BEFORE we appear, or a crash in between
  // leaves a ghost player that nobody can clear
  try {
    await api.onDisconnect(stateRef).remove();
  } catch (e) {
    // not fatal - the player just lingers if they drop
  }

  try {
    await api.set(stateRef, {
      name: (name || "Player").slice(0, 20),
      seat: -1, connected: 1, joined: Date.now()
    });
  } catch (err) {
    throw explain(err);
  }
  return room;
}

export function watchPlayers(cb) {
  if (!playersRef) return;
  unsubPlayers = api.onValue(playersRef, (snap) => {
    const out = [];
    snap.forEach((child) => {
      // the room holds everyone, including us - callers want the others
      if (child.key === uid) return;
      const v = child.val() || {};
      out.push({
        id: child.key,
        name: v.name || "Player",
        seat: typeof v.seat === "number" ? v.seat : -1,
        connected: !!v.connected,
        joined: +v.joined || 0
      });
    });
    cb(out);
  });
}

export function watchMeta(cb) {
  if (!metaRef) return;
  unsubMeta = api.onValue(metaRef, (snap) => {
    const v = snap.val() || {};
    if (!snap.exists() && !isHost) {
      // the host has closed the room
      cb({ closed: true });
      return;
    }
    if (v.host) hostId = String(v.host);
    cb(v);
  });
}

// A guest cannot run the game, so it asks the host to roll or move for it.
export function sendAction(payload) {
  if (!actionsRef) return;
  const r = api.push(actionsRef);
  // A rejected write used to vanish: the move looked played on this device
  // and the other player never heard about it. Report it on the page and fire
  // an event, so whichever the page listens for, somebody sees it.
  try {
    Promise.resolve(api.set(r, {
      payload: String(payload), from: uid, at: Date.now()
    })).catch((e) => {
      const msg = String((e && e.message) || e || "the database refused it");
      console.error("khelo: the move did not reach the host", e);
      if (typeof window !== "undefined" && window.kheloNetError) {
        window.kheloNetError("Move could not be sent: " + msg);
      }
      try {
        window.dispatchEvent(new CustomEvent("khelo-move-failed", { detail: msg }));
      } catch (err) {}
    });
  } catch (e) {
    console.error("khelo: the move did not reach the host", e);
  }
}

// The host picks those up, applies them, and clears them away.
export function watchActions(cb) {
  if (!actionsRef) return;
  // Both clients hear every action. If both removed them, whichever listener
  // ran first would eat it and the host would never apply the move. Only the
  // host consumes and clears.
  unsubActions = api.onValue(actionsRef, (snap) => {
    if (!isHost) return;
    snap.forEach((child) => {
      const v = child.val() || {};
      if (v.payload && v.from !== uid) cb(String(v.payload));
      api.remove(child.ref);
    });
  });
}

/** Which game a room belongs to, read from the room itself. */
export async function gameOfRoom(code) {
  try {
    await load();
    const snap = await api.get(api.ref(db, `rooms/${String(code).toUpperCase()}/meta/game`));
    return snap.exists() ? String(snap.val()) : "";
  } catch (e) {
    return "";
  }
}

/** The guest asks the host to republish the position. */
export function askResync() {
  if (!metaRef || isHost) return;
  api.update(metaRef, { resync: Date.now() }).catch(() => {});
}

export function publishMeta(m) {
  if (!metaRef || !isHost) return;
  api.update(metaRef, m);
}

export function setRoomState(s) {
  publishMeta({ state: s });
}

export function pushState(s) {
  if (!stateRef) return;
  const now = Date.now();
  if (now - lastPush < 95) return;
  lastPush = now;
  api.update(stateRef, { t: now });
}

export async function leave() {
  if (unsubPlayers) { unsubPlayers(); unsubPlayers = null; }
  if (unsubMeta) { unsubMeta(); unsubMeta = null; }
  if (unsubActions) { unsubActions(); unsubActions = null; }
  try {
    if (stateRef) {
      await api.onDisconnect(stateRef).cancel();
      await api.remove(stateRef);
    }
    // the host tidies the whole room away on the way out
    if (isHost && metaRef) await api.remove(api.ref(db, `rooms/${room}`));
  } catch (e) {}
  db = null; api = null; room = null; stateRef = null;
  playersRef = null; metaRef = null; actionsRef = null;
  isHost = false; hostId = "";
}
