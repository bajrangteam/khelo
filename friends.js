// ---------------------------------------------------------------------------
// Khelo - friends
//
//   friends/{uid}/{friendUid}      the people on my list
//   requests/{uid}/{fromUid}       friend requests waiting for me  (the inbox)
//   sent/{uid}/{toUid}             requests I have sent
//   invites/{uid}/{fromUid}        game invites waiting for me     (the inbox)
//   presence/{uid}                 heartbeat, so friends can see who is on
// ---------------------------------------------------------------------------

import { getDb, findPlayer, ensurePlayerId } from "./auth.js?v=78";

const PRESENCE_MS = 45000;      // how often we say "still here"
const ONLINE_WINDOW = 90000;    // a beat older than this is treated as gone

let conn = null;
let heartbeat = null;
let watching = [];

async function ready() {
  if (conn) return conn;
  conn = await getDb();
  return conn;
}

function stamp() { return Date.now(); }

/** Say we are here, and which room we are in (or "" when not in one). */
export async function setPresence(room) {
  const c = await ready();
  if (!c) return;
  const ref = c.api.ref(c.db, "presence/" + c.uid);
  const write = () => c.api.set(ref, { at: stamp(), room: room || "" }).catch(() => {});
  await write();
  // the database clears it for us if the tab dies
  try { c.api.onDisconnect(ref).remove(); } catch (e) {}
  if (!heartbeat) heartbeat = setInterval(write, PRESENCE_MS);
}

export async function clearPresence() {
  const c = await ready();
  if (!c) return;
  if (heartbeat) { clearInterval(heartbeat); heartbeat = null; }
  try { await c.api.remove(c.api.ref(c.db, "presence/" + c.uid)); } catch (e) {}
}

function online(last) {
  return !!last && (Date.now() - Number(last.at || 0)) < ONLINE_WINDOW;
}

/** My friend list, with online state and the room they are in. */
export async function listFriends() {
  const c = await ready();
  if (!c) return [];
  let mine = {};
  try {
    const snap = await c.api.get(c.api.ref(c.db, "friends/" + c.uid));
    if (snap.exists()) mine = snap.val() || {};
  } catch (e) { return []; }

  const ids = Object.keys(mine);
  if (!ids.length) return [];

  const out = await Promise.all(ids.map(async (id) => {
    let p = {};
    try {
      const s = await c.api.get(c.api.ref(c.db, "presence/" + id));
      if (s.exists()) p = s.val() || {};
    } catch (e) {}
    return {
      uid: id,
      username: (mine[id] && mine[id].username) || "Player",
      playerId: (mine[id] && mine[id].playerId) || "",
      online: online(p),
      room: p.room || ""
    };
  }));

  out.sort((a, b) => (b.online ? 1 : 0) - (a.online ? 1 : 0) ||
                     a.username.localeCompare(b.username));
  return out;
}

/** Friend requests waiting for me. */
export async function listRequests() {
  const c = await ready();
  if (!c) return [];
  try {
    const snap = await c.api.get(c.api.ref(c.db, "requests/" + c.uid));
    if (!snap.exists()) return [];
    const v = snap.val() || {};
    return Object.keys(v).map((id) => ({
      uid: id, username: (v[id] && v[id].username) || "Player",
      playerId: (v[id] && v[id].playerId) || "",
      at: (v[id] && v[id].at) || 0
    })).sort((a, b) => b.at - a.at);
  } catch (e) { return []; }
}

/** Game invites waiting for me. */
export async function listInvites() {
  const c = await ready();
  if (!c) return [];
  try {
    const snap = await c.api.get(c.api.ref(c.db, "invites/" + c.uid));
    if (!snap.exists()) return [];
    const v = snap.val() || {};
    return Object.keys(v).map((id) => ({
      uid: id, username: (v[id] && v[id].username) || "Player",
      room: (v[id] && v[id].room) || "", at: (v[id] && v[id].at) || 0,
      game: (v[id] && v[id].game) || ""
    })).filter((x) => x.room).sort((a, b) => b.at - a.at);
  } catch (e) { return []; }
}

/** Everyone who has sent me a request, so the button can say "Requested". */
export async function listSent() {
  const c = await ready();
  if (!c) return {};
  try {
    const snap = await c.api.get(c.api.ref(c.db, "sent/" + c.uid));
    return snap.exists() ? (snap.val() || {}) : {};
  } catch (e) { return {}; }
}

/** Ask someone to be friends. Returns { ok, error? }. */
export async function sendRequest(toUid, myName) {
  const c = await ready();
  if (!c) return { ok: false, error: "Sign-in has not finished yet. " +
                                       "Reload the page and try again." };
  if (toUid === c.uid) return { ok: false, error: "That is you." };

  let myId = "";
  try { myId = await ensurePlayerId(); } catch (e) {}

  try {
    const already = await c.api.get(c.api.ref(c.db, "friends/" + c.uid + "/" + toUid));
    if (already.exists()) return { ok: false, error: "Already on your friend list." };
  } catch (e) {}

  const name = myName || "Player";
  try {
    await c.api.set(c.api.ref(c.db, "requests/" + toUid + "/" + c.uid),
                    { username: name, playerId: myId, at: stamp() });
    await c.api.set(c.api.ref(c.db, "sent/" + c.uid + "/" + toUid), { at: stamp() });
    return { ok: true };
  } catch (e) {
    return { ok: false, error: "Could not send the request. Try again." };
  }
}

/** Accept a request: both lists get the other person. */
export async function acceptRequest(fromUid, fromName, myName, fromId) {
  const c = await ready();
  if (!c) return { ok: false, error: "Sign in first." };
  let myId = "";
  try { myId = await ensurePlayerId(); } catch (e) {}
  try {
    await c.api.set(c.api.ref(c.db, "friends/" + c.uid + "/" + fromUid),
                    { username: fromName || "Player", playerId: fromId || "", at: stamp() });
    await c.api.set(c.api.ref(c.db, "friends/" + fromUid + "/" + c.uid),
                    { username: myName || "Player", playerId: myId, at: stamp() });
    await c.api.remove(c.api.ref(c.db, "requests/" + c.uid + "/" + fromUid));
    await c.api.remove(c.api.ref(c.db, "sent/" + fromUid + "/" + c.uid));
    return { ok: true };
  } catch (e) {
    return { ok: false, error: "Could not accept that request." };
  }
}

/** Reject a request: it disappears, and they may ask again later. */
export async function rejectRequest(fromUid) {
  const c = await ready();
  if (!c) return { ok: false, error: "Sign in first." };
  try {
    await c.api.remove(c.api.ref(c.db, "requests/" + c.uid + "/" + fromUid));
    await c.api.remove(c.api.ref(c.db, "sent/" + fromUid + "/" + c.uid));
    return { ok: true };
  } catch (e) {
    return { ok: false, error: "Could not reject that request." };
  }
}

/** Drop somebody from my list (theirs keeps us, so they can re-add). */
export async function removeFriend(uid) {
  const c = await ready();
  if (!c) return { ok: false };
  try {
    await c.api.remove(c.api.ref(c.db, "friends/" + c.uid + "/" + uid));
    return { ok: true };
  } catch (e) { return { ok: false }; }
}

/** Invite a friend into the room I am sitting in. */
export async function inviteToRoom(friendUid, room, myName, game) {
  const c = await ready();
  if (!c || !room) return { ok: false, error: "Open a room first." };
  try {
    // The game matters: without it the guest was dropped into Ludo whatever
    // the invite was for.
    await c.api.set(c.api.ref(c.db, "invites/" + friendUid + "/" + c.uid),
                    { room: String(room).toUpperCase(), username: myName || "Player",
                      game: String(game || "ludo").toLowerCase(),
                      at: stamp() });
    return { ok: true };
  } catch (e) {
    return { ok: false, error: "Could not send the invite." };
  }
}

/**
 * Which game a room belongs to.
 *
 * Older invites, and any invite sent by a page that had not been reloaded,
 * carry no game at all. Rather than guess (the guess used to be Ludo, which is
 * how a chess invite opened Ludo), ask the room itself.
 */
export async function gameOfRoom(room) {
  if (!room) return "";
  const c = await ready();
  if (!c) return "";
  try {
    const snap = await c.api.get(
      c.api.ref(c.db, "rooms/" + String(room).toUpperCase() + "/meta/game"));
    return snap.exists() ? String(snap.val()) : "";
  } catch (e) {
    return "";
  }
}

export async function dismissInvite(fromUid) {
  const c = await ready();
  if (!c) return;
  try { await c.api.remove(c.api.ref(c.db, "invites/" + c.uid + "/" + fromUid)); } catch (e) {}
}

/** Live updates: calls back whenever anything in my inbox changes. */
export function watch(cb) {
  ready().then((c) => {
    if (!c) return;
    const paths = ["friends/" + c.uid, "requests/" + c.uid, "invites/" + c.uid];
    paths.forEach((p) => {
      const ref = c.api.ref(c.db, p);
      const fn = () => { cb(); };
      try {
        const un = c.api.onValue(ref, fn);
        watching.push(typeof un === "function" ? un : ref);
      } catch (e) {}
    });
  }).catch(() => {});
}

export function stopWatching() {
  watching.forEach((un) => {
    try {
      if (typeof un === "function") un();
      else if (un && typeof un.off === "function") un.off();
    } catch (e) {}
  });
  watching = [];
}

export { findPlayer };
