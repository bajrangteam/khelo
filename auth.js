// ---------------------------------------------------------------------------
// Khelo - sign in, and the profile that goes with it
//
// One module used by every page. It brings up Firebase Auth (Google), keeps a
// profile in the Realtime Database at users/{uid}, and paints a small chip in
// the top bar that says either "Sign in" or your name and picture.
// ---------------------------------------------------------------------------

const SDK = "https://www.gstatic.com/firebasejs/10.12.2";

// same project the rooms use
export const FIREBASE_CONFIG = {
  apiKey: "AIzaSyCnlICK4v4E9-mqUVcguzIn2LaIfI_D7G8",
  authDomain: "khelo-1bfaa.firebaseapp.com",
  databaseURL: "https://khelo-1bfaa-default-rtdb.asia-southeast1.firebasedatabase.app",
  projectId: "khelo-1bfaa",
  storageBucket: "khelo-1bfaa.firebasestorage.app",
  messagingSenderId: "606000164368",
  appId: "1:606000164368:web:dbba92dc91d3e846662495"
};

let app = null, authMod = null, auth = null, dbMod = null, db = null;
let currentUser = null;
let listeners = [];
let ready = false;

export const configured = () => !String(FIREBASE_CONFIG.apiKey).startsWith("PASTE");
export const user = () => currentUser;
export const signedIn = () => !!currentUser;

function fire() {
  for (const cb of listeners) {
    try { cb(currentUser); } catch (e) {}
  }
}

async function load() {
  if (auth) return;
  try {
    const [a, au, dbm] = await Promise.all([
      import(`${SDK}/firebase-app.js`),
      import(`${SDK}/firebase-auth.js`),
      import(`${SDK}/firebase-database.js`)
    ]);
    app = a.initializeApp(FIREBASE_CONFIG);
    authMod = au;
    auth = au.getAuth(app);
    dbMod = dbm;
    db = dbm.getDatabase(app);
  } catch (e) {
    throw new Error("Could not reach the database. Check your internet " +
                    "connection and try again.");
  }
}

/** Bring Firebase up and wait for the first answer about who is signed in. */
export async function init() {
  if (ready) return currentUser;
  await load();
  currentUser = auth.currentUser || null;
  await new Promise((resolve) => {
    let done = false;
    authMod.onAuthStateChanged(auth, (u) => {
      currentUser = u || null;
      fire();
      if (!done) { done = true; resolve(); }
    });
    setTimeout(() => { if (!done) { done = true; resolve(); } }, 4000);
  });
  ready = true;
  return currentUser;
}

export function onAuth(cb) {
  listeners.push(cb);
  if (ready) { try { cb(currentUser); } catch (e) {} }
}

function explain(err) {
  const code = String((err && err.code) || "");
  const msg = String((err && err.message) || err);
  if (code.indexOf("unauthorized-domain") >= 0) {
    return new Error("This address is not allowed to sign in. In Firebase, " +
      "Authentication -> Settings -> Authorized domains, add this site.");
  }
  if (code.indexOf("operation-not-allowed") >= 0) {
    return new Error("Google sign-in is switched off. In Firebase, " +
      "Authentication -> Sign-in method, enable Google.");
  }
  if (code.indexOf("popup-closed") >= 0 || code.indexOf("cancelled") >= 0) {
    return new Error("Sign-in cancelled.");
  }
  if (code.indexOf("popup-blocked") >= 0) {
    return new Error("Your browser blocked the sign-in window. Allow pop-ups " +
                     "for this site and try again.");
  }
  return new Error("Sign-in failed. " + msg);
}

export async function signIn() {
  await load();
  try {
    const provider = new authMod.GoogleAuthProvider();
    const cred = await authMod.signInWithPopup(auth, provider);
    currentUser = cred.user;
    fire();
    await touchProfile();
    return currentUser;
  } catch (e) {
    throw explain(e);
  }
}

export async function signOutUser() {
  await load();
  try { await authMod.signOut(auth); } catch (e) {}
  currentUser = null;
  fire();
}

// ---- the profile ---------------------------------------------------------

function publicRef(uid) {
  if (!db) return null;
  return dbMod.ref(db, "public/" + (uid || (currentUser && currentUser.uid)));
}

/** Keep the public card in step with the private profile. */
async function syncPublic() {
  const r = publicRef();
  if (!r || !currentUser) return;
  try {
    const p = await dbMod.get(dbMod.ref(db, "users/" + currentUser.uid));
    const v = p.exists() ? p.val() : {};
    await dbMod.update(r, {
      username: v.username || v.name || "Player",
      playerId: String(v.playerId || ""),
      photo: v.photo || "",
      at: Date.now()
    });
  } catch (e) {}
}

function profileRef() {
  if (!db || !currentUser) return null;
  return dbMod.ref(db, "users/" + currentUser.uid);
}

/** Write the name and picture Google gave us, without touching the stats. */
/**
 * A short number every player carries, like a Free Fire UID.
 *
 * It is claimed the same way a username is: the number is written to
 * uids/{number} = my uid, and the rules refuse the write if somebody else
 * already holds it. Eight digits, retried a few times in case of a clash.
 */
export async function ensurePlayerId() {
  const r = profileRef();
  if (!r) return "";
  let have = "";
  try {
    const snap = await dbMod.get(dbMod.ref(db, "users/" + currentUser.uid + "/playerId"));
    if (snap.exists()) have = String(snap.val() || "");
  } catch (e) {}
  if (have) {
    // older accounts already have a number but no public card yet
    try { await syncPublic(); } catch (e) {}
    return have;
  }

  for (let i = 0; i < 6; i++) {
    const n = String(Math.floor(10000000 + Math.random() * 90000000));
    const claim = dbMod.ref(db, "uids/" + n);
    try {
      const snap = await dbMod.get(claim);
      if (snap.exists() && snap.val() !== currentUser.uid) continue;
      await dbMod.set(claim, currentUser.uid);       // the rules guard the race
    } catch (e) {
      continue;
    }
    try {
      await dbMod.update(r, { playerId: n });
      await syncPublic();
      return n;
    } catch (e) {
      return "";
    }
  }
  return "";
}

export async function touchProfile() {
  const r = profileRef();
  if (!r) return;
  try {
    const cur = await loadProfile();
    const patch = {
      photo: currentUser.photoURL || "",
      at: Date.now()
    };
    // the Google display name used to overwrite the username the player had
    // chosen, so a name picked on the profile page reverted on the next sign-in
    if (!cur || !cur.username) {
      patch.name = currentUser.displayName || "Player";
    }
    await dbMod.update(r, patch);
  } catch (e) {}
  try { await ensurePlayerId(); } catch (e) {}
  try { await syncPublic(); } catch (e) {}
}

export async function loadProfile() {
  const r = profileRef();
  if (!r) return null;
  try {
    const snap = await dbMod.get(r);
    return snap.exists() ? snap.val() : null;
  } catch (e) {
    return null;
  }
}

export async function saveProfile(patch) {
  const r = profileRef();
  if (!r) return false;
  try { await dbMod.update(r, patch); return true; } catch (e) { return false; }
}

/**
 * Add one finished game to the player's record.
 * `game` is "ludo", "battle", ... and `won` says whether they won.
 */
export async function recordGame(game, won) {
  const r = profileRef();
  if (!r) return false;
  try {
    const snap = await dbMod.get(r);
    const p = (snap.exists() ? snap.val() : {}) || {};
    const s = p.stats || {};
    const by = s.byGame || {};
    const g = by[game] || { games: 0, wins: 0, streak: 0, best: 0 };

    g.games += 1;
    if (won) {
      g.wins += 1;
      g.streak = (g.streak || 0) + 1;
      g.best = Math.max(g.best || 0, g.streak);
    } else {
      g.streak = 0;
    }
    by[game] = g;

    const games = Object.keys(by).reduce((n, k) => n + (by[k].games || 0), 0);
    const wins = Object.keys(by).reduce((n, k) => n + (by[k].wins || 0), 0);
    const best = Object.keys(by).reduce((n, k) => Math.max(n, by[k].best || 0), 0);
    const streak = won ? (s.streak || 0) + 1 : 0;

    await dbMod.update(r, {
      stats: { games, wins, streak, best: Math.max(best, streak), byGame: by },
      at: Date.now()
    });
    return true;
  } catch (e) {
    return false;
  }
}

// ---- the username --------------------------------------------------------

// 3-20 characters, letters, numbers and underscore. Nothing else, so a name
// is always safe to show and always easy to type.
const USERNAME_RE = /^[A-Za-z0-9_]{3,20}$/;

/** True when `name` is something we are willing to store as a username. */
export function validUsername(name) {
  return USERNAME_RE.test(String(name || "").trim());
}

/** The name this player picked, remembered locally so every page can show it. */
export function cachedUsername() {
  try { return localStorage.getItem("khelo_username") || ""; } catch (e) { return ""; }
}

function rememberUsername(n) {
  try {
    if (n) localStorage.setItem("khelo_username", n);
    else localStorage.removeItem("khelo_username");
  } catch (e) {}
}

/**
 * Claim a username. Two people can never hold the same one: the name is
 * reserved under usernames/{lowercase name}, and the database rules refuse a
 * write there if somebody else already owns it.
 *
 * Returns { ok: true, username } or { ok: false, error }.
 */
export async function setUsername(raw) {
  // check the shape first: a bad name should not need a round trip
  const name = String(raw || "").trim();
  if (!name) return { ok: false, error: "Type a username." };
  if (!validUsername(name)) {
    return { ok: false, error: "Use 3 to 20 letters, numbers or underscore." };
  }

  try { await load(); } catch (e) { return { ok: false, error: e.message }; }
  if (!currentUser) return { ok: false, error: "Sign in first." };

  const key = name.toLowerCase();
  const claimRef = dbMod.ref(db, "usernames/" + key);

  // is it free?
  try {
    const snap = await dbMod.get(claimRef);
    if (snap.exists() && snap.val() !== currentUser.uid) {
      return { ok: false, error: "That username is already taken." };
    }
  } catch (e) {
    return { ok: false, error: "Could not check that name. Try again." };
  }

  // take it - the rules are the real guard, in case two people race
  try {
    await dbMod.set(claimRef, currentUser.uid);
  } catch (e) {
    return { ok: false, error: "That username is already taken." };
  }

  // let go of the previous one
  let old = "";
  try {
    const p = await loadProfile();
    old = (p && p.username) ? String(p.username).toLowerCase() : "";
  } catch (e) {}
  if (old && old !== key) {
    try { await dbMod.remove(dbMod.ref(db, "usernames/" + old)); } catch (e) {}
  }

  try {
    await dbMod.update(dbMod.ref(db, "users/" + currentUser.uid),
                       { username: name, name: name });
  } catch (e) {
    return { ok: false, error: "Saved the name but not the profile. Try again." };
  }

  rememberUsername(name);
  await syncPublic();
  fire();
  return { ok: true, username: name };
}

// ---- sharing the connection ---------------------------------------------

/** The database handle, for the modules that keep their own data. */
export async function getDb() {
  await load();
  // the first answer about who is signed in arrives a moment after the page
  // loads, so wait for it rather than reporting "not signed in" too early
  if (!ready) { try { await init(); } catch (e) {} }
  if (!db || !currentUser) return null;
  return { db, api: dbMod, uid: currentUser.uid, user: currentUser };
}

/** Look up a player by username, or by the number they were given. */
export async function findPlayer(query) {
  try {
    await load();
  } catch (e) {
    return { error: e.message || "Could not reach the database." };
  }
  if (!db || !dbMod) return { error: "Not connected. Check your internet." };
  const raw = String(query || "").trim();
  if (!raw) return null;

  const isNumber = /^[0-9]{6,12}$/.test(raw);
  const path = isNumber ? "uids/" + raw : "usernames/" + raw.toLowerCase();

  let uid = "";
  try {
    const snap = await dbMod.get(dbMod.ref(db, path));
    if (!snap.exists()) return null;          // genuinely nobody
    uid = snap.val();
  } catch (e) {
    const m = String((e && e.message) || e);
    if (m.indexOf("PERMISSION_DENIED") >= 0) {
      return { error: "The database refused the lookup. Update the rules " +
                      "(Realtime Database -> Rules) and try again." };
    }
    return { error: "Lookup failed. " + m };
  }

  // the profile itself is private, so read the small public card instead
  let v = {};
  try {
    const p = await dbMod.get(dbMod.ref(db, "public/" + uid));
    if (p.exists()) v = p.val() || {};
  } catch (e) {}

  return {
    uid,
    playerId: String(v.playerId || (isNumber ? raw : "")),
    username: v.username || raw,
    photo: v.photo || "",
    name: v.username || ""
  };
}

/** Kept for older callers: a username only. */
export async function findByUsername(name) {
  return findPlayer(name);
}

// ---- the little chip in the top bar -------------------------------------

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
}

/**
 * Paint a sign-in chip into `mount`.
 *   mount  - an element to fill
 *   opts.link - the profile page url, relative to the current page
 */
export function mountChip(mount, opts) {
  if (!mount) return;
  const link = (opts && opts.link) || "profile.html";

  function paint(u) {
    mount.innerHTML = "";
    if (u) {
      const a = el("a", "auth-chip");
      a.href = link;
      a.title = u.displayName || "Your profile";
      if (u.photoURL) {
        const img = el("img", "auth-avatar");
        img.src = u.photoURL;
        img.alt = "";
        img.referrerPolicy = "no-referrer";
        a.appendChild(img);
      } else {
        a.appendChild(el("span", "auth-initial",
                         (u.displayName || "P").charAt(0).toUpperCase()));
      }
      const chosen = cachedUsername();
      a.appendChild(el("span", "auth-name",
                       chosen || (u.displayName || "You").split(" ")[0]));
      mount.appendChild(a);
    } else {
      const b = el("button", "auth-chip auth-signin", "Sign in");
      b.type = "button";
      b.addEventListener("click", async () => {
        b.disabled = true;
        b.textContent = "Signing in…";
        try {
          await signIn();
        } catch (e) {
          b.disabled = false;
          b.textContent = "Sign in";
          alert(e.message);
        }
      });
      mount.appendChild(b);
    }
  }

  onAuth(paint);
  if (!ready) init().catch(() => {});
  paint(currentUser);
}
