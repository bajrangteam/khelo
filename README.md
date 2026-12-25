# 🎮 Khelo

A little browser **arcade of games written in Python** — no installs, no server.
Each game is plain Python running client-side through
[Pyodide](https://pyodide.org) (Python compiled to WebAssembly), served as
static files, so the whole thing hosts on GitHub Pages.

**▶ Play: <https://bajrangteam.github.io/khelo/>**

---

## The games

| Game | What it is | Controls |
|---|---|---|
| 🐦 **[Khelo Fly](https://bajrangteam.github.io/khelo/games/fly/)** | Flappy-Bird-style flyer — tap to flap, dodge the pipes, best score saved | `Space` / `↑` / `W` / tap / click |
| 🚙 **[Khelo Climb](https://bajrangteam.github.io/khelo/games/hillclimb/)** | Hill-climb driving — 5 locations, 4 vehicles, coins, fuel and obstacles | `→` / `D` = gas, `←` / `A` = brake, or on-screen pedals |
| 🧩 **[Khelo Puzzles](https://bajrangteam.github.io/khelo/games/puzzle/)** | 10 logic puzzles of increasing difficulty, one new kind per level, each with a hint | click / tap, type for the word puzzles |
| 🎲 **[Khelo Ludo](https://bajrangteam.github.io/khelo/games/ludo/)** | The classic board game — 2, 3 or 4 players, or 2 against 2 | tap the dice, then tap a token |
| 🔤 **[Khelo Word](https://bajrangteam.github.io/khelo/games/word/)** | The five letter word game — a daily word for everyone, plus unlimited practice, streaks and a shareable result | type, or tap the on-screen keyboard |
| 🎯 **[Khelo Battleground](https://bajrangteam.github.io/khelo/games/battle/)** | A 3D third-person battle royale on a map shaped like India — nine bots, a closing blue zone, last one standing | `WASD` + drag to look + click, or a stick and a FIRE button |

The dashboard at the root lists them all and links into each game.

## Playing on a phone

Every game is built for touch as well as a keyboard:

- **Full-screen button** in the top bar of each game — one tap fills the screen
  (and asks for landscape on the wide games where the browser allows it).
- **The canvas always keeps its exact shape.** It is fitted to whatever space is
  left and letterboxed rather than stretched or cropped, so taps land where you
  meant them to.
- **On-screen keyboard** for the two puzzle levels that need typing (Riddle and
  Number Sequence) — no physical keyboard required.
- **Rotate hint** on the landscape games (Climb, Puzzles) when you're holding the
  phone upright; Fly is portrait and needs no turning.
- **Tap-friendly controls** — gas/brake pedals in Climb, tap-to-flap in Fly, and a
  canvas-tap Menu button so you are never stuck without an `Esc` key.
- **Finger-sized targets.** The buttons in the page chrome are 48 CSS px square,
  the [Material Design 3](https://m3.material.io/) minimum, with 8 px between
  them. The controls drawn *inside* the canvas quietly grow their hit area to the
  same size, so a button that looks small is still easy to hit.
- **Type that stays readable.** The canvas has a fixed drawing resolution, so on
  a small screen everything drawn on it shrinks with it. The page tells the
  Python how big the canvas really is, and the game scales its type back up — a
  label ends up about the same physical size on a phone as on a laptop.
- **Safe areas.** The bars respect the notch and the home indicator.

The values come from [Material Design 3](https://m3.material.io/foundations/design-tokens)
for the touch targets and spacing, and from [Open Props](https://open-props.style/)
(MIT) for the spacing and radius scale. Both are wired in as CSS custom
properties at the top of each stylesheet, so the whole arcade can be restyled
from one block.

## Khelo Battleground

A third-person battle royale, in 3D, on a map shaped like India — towns,
roads, bridges and all.

- **A real map, not a drawing.** The landmass is the actual mainland outline,
  taken from [DataMeet's open India boundary data](https://github.com/datameet/maps)
  (CC0) and simplified to 189 points. Nothing here is sketched by hand.
- **Real 3D.** Python builds a heightfield mesh from that outline plus fractal
  noise — beaches, rolling hills, rocky peaks — and
  [three.js](https://threejs.org) (MIT) draws it with a sea around it, 1,600 trees,
  4,600 grass tufts and scattered boulders. The coast is a hard wall: you cannot
  walk into water.
- **Towns.** Ten settlements of eight to sixteen buildings each, with pitched
  roofs and the odd taller tower. They are solid — you cannot walk through a wall.
- **Roads and bridges.** Eleven roads link the towns, bending gently and
  following the ground. Where a road meets water it becomes a bridge, with a
  deck, railings and support posts.
- **A map you can read.** The minimap in the corner shows the whole country, the
  towns, the roads, every crate, the closing zone and which way you are facing.
- **A third-person camera** that sits behind your soldier, and steps in when a
  tree would block the view.
- **Nine bots** that wander, chase you when they spot you, and shoot back.
- **The zone.** A blue wall closes onto a shrinking circle, exactly like the
  genre it comes from. Stand outside it and you lose health fast.
- **HUD** with health, ammo, kills, the alive count, the zone timer and a
  minimap of the whole country.
- **Controls.** Desktop: `WASD` to move, click once to grab the mouse and then
  move it to look, click or `Space` to fire. Phone: a stick appears under your
  left thumb, drag the right side to look, `FIRE` bottom-right, with RUN / DUCK /
  RELOAD / SWAP along the bottom. `R` reloads, `Q` swaps weapon, `P` pauses.

All the logic is Python — terrain generation, bots, bullets, the zone and the
camera all run in `game.py` under Pyodide. three.js only draws what Python
tells it to.

## Khelo Word

The five letter word game, the one that started the whole daily-puzzle boom.

- **A word a day.** Everyone playing on the same day gets the same word, so you
  can compare results. There is also a **Practice** mode with a fresh word every
  time.
- **Six guesses.** Each tile turns over and tells you what it found: **green**
  for the right letter in the right place, **amber** for a letter that is in the
  word somewhere else, **grey** for a letter the word does not have. Repeated
  letters are only marked as often as they actually occur.
- **A real word list.** 5,757 common five letter words can be the answer, and
  14,947 words are accepted as guesses, so a real word is never rejected.
- **Streaks and stats.** Games played, win rate, current and best streak, and a
  guess distribution, all kept in your browser.
- **Share it.** One button copies an emoji grid to the clipboard — the squares
  show how you did without giving the word away.
- **Both keyboards.** Type on a real keyboard, or tap the on-screen one, which
  colours itself in as you learn letters.

## Khelo Ludo

The classic race home, with the full board and the full rules.

- **Two modes.** *Single-Single* — everyone for themselves, and you choose **2, 3
  or 4 players** on the next screen. *Team-Team* — always 4 players, **Red +
  Yellow against Green + Blue**.
- **Real Ludo rules.** Roll a 6 to bring a token out of your yard. Land on an
  opponent and it goes back to their yard. The four coloured start squares and
  the four star squares are safe. A 6, a capture or getting a token home all earn
  you another roll.
- **A loaded die.** This one is not fair, on purpose: a **6 comes up 30%** of the
  time, a **1 and a 4 come up 15%** each, and **2, 3 and 5 share the remaining
  40% equally** (13.33% each). Tokens come out of the yard quickly, so the game
  keeps moving instead of stalling.
- **A real 3D die.** The die is rendered with [three.js](https://threejs.org)
  (MIT) — a rounded cube with pip textures, proper lighting and a soft shadow.
  On every roll it drops in from above, tumbling on all three axes for **two
  seconds**, bounces twice and settles on the number you rolled. Tokens hop
  square by square along the ring, a captured token walks all the way back to
  its yard rather than teleporting, and confetti celebrates the win.
- **Sound for everything.** The die rattle and its landing clack, the wooden tock
  of a token moving, the whoosh of a capture, a chime for a token reaching home,
  and a fanfare for the win — all synthesised, so there are no audio files.
- **Five token designs** — Ball, Gem, Ring, Star and Hex — picked on the set-up
  screen before you start.
- **Your own names.** Tap a player's name on the set-up screen and type it, and
  it then shows in small text above every one of that player's tokens.
- **Playable solo on one screen** — every player takes their turn on the same
  device, so it works as a pass-and-play game on a phone.

## Khelo Puzzles levels

**20 levels**, a different kind of puzzle each time, unlocked one at a time and
saved in your browser. Every level carries a **GOAL** line on screen saying
exactly what you are being asked to do, and a **Hint** button that floats its
advice in a card right above the button.

| # | Puzzle | What you do |
|---|---|---|
| 1 | Lights Out (3×3) | Switch every light off |
| 2 | Memory Match | Find the matching pairs |
| 3 | Number Sequence | Work out the next term |
| 4 | Riddle | Answer a classic riddle |
| 5 | Sliding Puzzle (3×3) | Order the tiles |
| 6 | Tower of Hanoi (3 discs) | Move the stack, big never on small |
| 7 | Crack the Code | **Deduce** a 3-digit code from the clues |
| 8 | Mini Sudoku (4×4) | Fill every row, column and box with 1-4 |
| 9 | Nonogram (5×5) | Reveal the hidden picture from the clues |
| 10 | N-Queens (6×6) | Place 6 queens with no two attacking |
| 11 | Futoshiki (4×4) | Latin square with < and > between neighbours |
| 12 | Lights Out + (4×4) | The bigger board |
| 13 | Memory Match + | Five pairs, ten tiles |
| 14 | Sliding Puzzle + (4×4) | The 15-puzzle |
| 15 | Tower of Hanoi + (4 discs) | 15 moves minimum |
| 16 | Logic Grid (3×3) | Deduce who owns which pet from the clues |
| 17 | Nonogram + (6×6) | A bigger hidden picture |
| 18 | N-Queens + (7×7) | Seven queens |
| 19 | Futoshiki + (5×5) | Five symbols per line |
| 20 | Logic Grid + (4×4) | Four of each |

### Every puzzle is solvable by logic

Nothing here needs guessing:

- **Crack the Code** (level 7) replaced the old guess-the-code game. All the
  clues are on screen from the start, and there is exactly one code that fits
  every clue - you deduce it. The tests verify each generated puzzle is
  uniquely deducible.
- **Futoshiki** is generated so that its solution is provably the *only* one
  satisfying the signs.
- **Logic Grid** puzzles are hand-written and checked to have exactly one
  arrangement consistent with their clues.
- Lights Out, the sliding puzzle and the crack-the-code puzzles are all
  generated *from* a valid solution, so they can never be unsolvable.

### Stuck? The solution shows itself

Every level watches for wrong tries. Make **10** of them and the solution opens by
itself: the solved board on the left (with the answer marked where it matters,
like the tiles to press in Lights Out), and a plain-language explanation on the
right of **what the answer was and how to get there**.

A wrong try means a move that genuinely sets you back, not just a slow one:

| Level | What counts as a wrong try |
|---|---|
| Lights Out | a press that leaves more lights on than before |
| Memory Match | flipping two tiles that do not match |
| Number Sequence / Riddle | a wrong answer you submit |
| Sliding Puzzle | sliding a tile further from its home square |
| Tower of Hanoi | trying to drop a bigger disc on a smaller one |
| Code Breaker | a guess that is not the code |
| Mini Sudoku | placing a digit that is not the answer for that cell |
| Nonogram | filling a cell that should stay empty (or the reverse) |
| N-Queens | trying to place a queen on an attacked square |

The HUD shows a `wrong tries n / 10` counter once you have any. **Keep trying**
dismisses the solution and gives you a fresh count; **Back to levels** returns to
the menu. Solving a level the normal way still unlocks the next one — seeing the
solution does not.

## Khelo Climb features

- 🗺️ **5 locations** — Sunset Hills, Desert Dunes, Frozen Peaks, Volcano Run and
  low-gravity Moon Base, each with its own terrain, scenery and target distance.
- 🚗 **4 vehicles** — Rusty Jeep, Dirt Bike, Monster Truck and Turbo Car, with
  different power, grip and stability. Unlock them with coins.
- 💰 **Coins** — collect them along the track (and for finishing a level) to
  build a wallet, saved in your browser.
- ⛽ **Fuel + refill cans** — the tank drains while you're on the gas; grab the
  red cans to keep going.
- 🕹️ **Air control** — while airborne, gas lifts the nose and brake drops it.
  Flatten out before you land, or over-rotate and flip.
- 🪨 **Obstacles that change as you progress** — every location has its own set
  of 2–5 obstacle types (rocks, fallen logs, cacti, launch ramps, boulders, ice
  blocks, oil barrels, traffic cones, tyre stacks and spike strips). New types
  are introduced as you unlock new locations, and each new one gets a short
  demo before the level starts.
- ⚠️ **Spike strips end runs** — the lethal obstacle: crawl over them slowly,
  or launch off a ramp and clear them. Hit one at speed and it's game over.
- 🛞 **Different surfaces** — each location has its own grip, so Frozen Peaks is
  slippery while Sunset Hills bites.
- 📊 **In-game HUD** — location, distance to target with a progress bar, coins,
  wallet, best distance, fuel and a speedometer.
- 🏁 **Level progression** — reach the target to unlock the next location.
- 🖥️ **In-game menu** — pick a location and vehicle and buy new vehicles, all
  drawn in Python on the canvas.

## How it works

```
index.html (dashboard)
   └── games/<name>/
         ├── game.py       ← ALL the game logic, in Python
         ├── index.html    ← loads Pyodide, runs game.py, drives the loop
         └── style.css
```

Each game's `game.py` owns the whole simulation and talks to the HTML5 canvas
and the Web Audio API through Pyodide's `js` bridge. The page's JavaScript only
does two things: run the `requestAnimationFrame` loop and forward input.

```
update(dt)  →  advance the simulation
draw()      →  render one frame
```

## Repository layout

```
khelo/
├── index.html                 # the dashboard (lists every game)
├── style.css
├── games/
│   ├── fly/
│   │   ├── game.py            # Khelo Fly
│   │   ├── index.html
│   │   ├── style.css
│   │   └── test_game.py       # headless logic tests
│   └── hillclimb/
│       ├── game.py            # Khelo Climb
│       ├── index.html
│       ├── style.css
│       └── test_climb.py
├── README.md
└── LICENSE
```

## Run it locally

The pages load `game.py` with `fetch`, so they must be served over HTTP
(opening the HTML files directly won't work):

```bash
python3 -m http.server 5173
# then open http://localhost:5173
```

The first load downloads the Python runtime (~10 MB) once; the browser caches
it after that.

## Run the tests

Each game ships a headless harness that stubs out the browser and drives the
real `game.py` — no browser needed:

```bash
python3 games/fly/test_game.py
python3 games/hillclimb/test_climb.py
python3 games/puzzle/test_puzzle.py
python3 games/ludo/test_ludo.py
python3 games/word/test_word.py
python3 games/battle/test_battle.py
```

## Add a new game

1. Create `games/<name>/` with `game.py`, `index.html`, `style.css`.
   Start from an existing game — copy a folder and edit.
2. In `game.py`, define `update(dt)` and `draw()`, and expose any input
   functions you need (e.g. `flap()`, `gas(down)`).
3. Copy a `card` block in the root `index.html` and point it at the new folder.

## Deploy to GitHub Pages

Settings → Pages → Source: **Deploy from a branch**, branch **`main`**,
folder **`/ (root)`**. The dashboard goes live at
`https://<user>.github.io/khelo/`.

## Tweaking

The feel of each game is in the "Tunables" block at the top of its `game.py` —
gravity, speeds, gaps, spawn rates, fuel, and the difficulty curve.

## License

MIT — see [LICENSE](LICENSE).

<!-- rebuild nudge -->

<!-- rebuild nudge -->

<!-- rebuild nudge -->

<!-- rebuild nudge -->

## Getting found by Google

The site ships with everything a crawler looks for:

| File | What it does |
|---|---|
| `robots.txt` | Lets every crawler in, and points at the sitemap |
| `sitemap.xml` | All seven pages, with priority and change frequency |
| `sitemap.txt` | The same list in plain text |
| `og-image.png` | The 1200x630 card shown when a link is shared |
| `favicon.svg` + PNGs | Tab icon at every size, plus the iOS home screen icon |

Every page also carries a canonical URL, a description, Open Graph and Twitter
tags, and `VideoGame` structured data, so a search result can show the game's
name, that it is free, and that it runs in a browser.

### The one step only you can do

1. Open [Google Search Console](https://search.google.com/search-console) and
   add a **URL prefix** property for `https://bajrangteam.github.io/khelo/`.
2. Verify it. The easiest way is the HTML tag: copy the
   `<meta name="google-site-verification" ...>` line Google gives you and paste
   it into `index.html` where it says *Google Search Console*.
3. Submit `https://bajrangteam.github.io/khelo/sitemap.xml` under **Sitemaps**.

Indexing usually takes a few days. Bing has the same flow at
[Bing Webmaster Tools](https://www.bing.com/webmasters).

## Accounts

Every page carries a **Sign in** chip in its top bar. Signing in with Google
gives you a profile page that keeps your record:

| | |
|---|---|
| `auth.js` | The shared module: sign in, sign out, and the profile record |
| `profile.html` | Your games, wins, win rate and streaks, plus a per-game breakdown |
| `database.rules.json` | In the repo root: the rules for both the rooms and the profiles |

You pick a **username** on your profile page. Two people can never hold the
same one: the name is reserved under `usernames/{lowercase name}` and the
database rules refuse the write if somebody else owns it, so the check cannot
be raced. If a name is taken, Save shows an error and nothing is written.

Signing in is **optional for playing** and **required for online rooms** - an
account is what keeps your seat yours if the page reloads.

The profile lives in the Realtime Database at `users/{uid}` and only you can
read or write it. Two steps are needed in the Firebase console before sign-in
works:

1. **Authentication -> Sign-in method -> Google -> Enable**
2. **Authentication -> Settings -> Authorized domains -> add** `bajrangteam.github.io`

`games/ludo/SETUP.md` walks through both.
## Friends

`friends.html` is the hub: your list, who is online, and a mailbox.

| What | How it works |
|---|---|
| Add a friend | Search their username **or their UID**, then "Add friend" |
| Friend request | Lands in their mailbox; they Accept or Reject it |
| Accept | Both friend lists get the other person, the request disappears |
| Reject | The request disappears and they may ask again later |
| Invite to play | Pick a friend from your list while you are in a room |
| Join an invite | "Join" in the mailbox opens the game straight into that room |

No more sending room codes round: an invite carries the code, and the link
opens the room for them.

Every player also carries an eight-digit **UID** (like a Free Fire ID), claimed under `uids/{number}` and stored as `playerId` on the profile. Search accepts either a username or that number.

Online dots come from a heartbeat at `presence/{uid}`, which the database
clears by itself if a tab closes. A beat older than 90 seconds is treated as
offline.

Data lives in the Realtime Database:

```
friends/{uid}/{friendUid}    my list
requests/{uid}/{fromUid}     friend requests waiting for me
sent/{uid}/{toUid}           requests I have sent
invites/{uid}/{fromUid}      game invites waiting for me
presence/{uid}               heartbeat and current room
public/{uid}                 a small card (username, UID) anyone signed in may read
```

The profile at `users/{uid}` stays private; a small `public/{uid}` card holds just the username and UID so that a search can show who you found.

`database.rules.json` in the repo root covers all of it — paste it into
Firebase, Realtime Database, Rules.

## A note for whoever edits this next

`style.css`, `auth.js` and `friends.js` are linked with a version:
`style.css?v=4`, `auth.js?v=4`. **Bump that number everywhere, in every page and inside `friends.js`, whenever you
change one of those files.** Two different specifiers for the same file (`auth.js` and `auth.js?v=5`) make the browser load it twice, as two separate modules with two separate ideas of who is signed in - which shows up as "Sign in first" on a page that is plainly signed in. Without it, a browser that cached the old copy
keeps using it - which looks exactly like a fix that did not work, or a page
that stops loading because it imports a function the cached file does not have.

**Bump that number everywhere, in every page and inside `friends.js`, whenever you
change one of those files.** Two different specifiers for the same file (`auth.js` and `auth.js?v=5`) make the browser load it twice, as two separate modules with two separate ideas of who is signed in - which shows up as "Sign in first" on a page that is plainly signed in.

## Khelo Chess

`games/chess/` is a complete chess game written in Python and drawn on a canvas.

- **Real rules** - castling, en passant, promotion (with a picker), check, checkmate, stalemate, the fifty move rule and insufficient material. The move generator matches the published perft numbers exactly (20 / 400 / 8902 / 197281), which is the standard way to prove a chess engine is correct.
- **A computer that thinks** - alpha-beta search with piece-square tables. Level 1 is deliberately careless so a beginner can win; level 3 looks three moves ahead.
- **Six board designs**, view options, sounds, a helper, and playing as white, black or alternately - all kept in localStorage.
- **Rooms** exactly like Ludo: create or join with a code, invite friends from the list inside the room, and the host's board is published to everybody.

`games/chess/test_chess.py` holds the checks: `python3 games/chess/test_chess.py`.

## Credits

Open-source work this project reuses, with thanks:

- **planck.js** (MIT) — Box2D rewritten in JavaScript. Runs the hill climb car
  and its obstacles: `games/hillclimb/physics.js`.
- **annapurnageeks/rattletrap** (MIT) — smashable crates and rope-bridge
  designs for the hill climb obstacles.
- **nearbycoder/hapless-wheels** (MIT) — mines, seesaws, trampolines and boost
  pads.
- **markcastle/fliprunner** (MIT) — planks that shake and then fall.
- **jonradoff/chessmata** (CC0) — the 3D chess pieces.


