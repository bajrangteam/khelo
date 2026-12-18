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
    throw new Error("Could not reach Google sign-in. Check your internet " +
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

function profileRef() {
  if (!db || !currentUser) return null;
  return dbMod.ref(db, "users/" + currentUser.uid);
}

/** Write the name and picture Google gave us, without touching the stats. */
export async function touchProfile() {
  const r = profileRef();
  if (!r) return;
  try {
    await dbMod.update(r, {
      name: currentUser.displayName || "Player",
      photo: currentUser.photoURL || "",
      at: dbMod.serverTimestamp ? Date.now() : Date.now()
    });
  } catch (e) {}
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
      a.appendChild(el("span", "auth-name", (u.displayName || "You").split(" ")[0]));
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
