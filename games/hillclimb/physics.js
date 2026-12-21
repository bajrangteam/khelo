// ---------------------------------------------------------------------------
// Khelo Hill Climb - the car, on Box2D
//
// planck.js is Box2D (v2.4) rewritten in JavaScript: same solver, same joints,
// same tuning. It is a plain <script> - no WASM, no build step, no special
// MIME type or CORS headers, which is what a static GitHub Pages site needs.
// (box2d-wasm is ~2x faster in a benchmark of 820 colliding boxes, but a car
// with two wheels and a hill does not need it, and it wants
// application/wasm plus cross-origin isolation for its threaded build.)
//
// The car is a chassis with two wheels on WheelJoints - Box2D's suspension
// joint. That is what gives a hill-climb car its springy, bouncy feel, and it
// is the part the old two-wheel rod model could not do.
// ---------------------------------------------------------------------------

(function () {
  "use strict";

  var PPM = 42;              // pixels per metre
  var WORLD = null;
  var car = null;            // { chassis, rear, front, motorRear, motorFront }
  var terrainBody = null;
  var terrainKey = "";
  var ready = false;

  function ok() {
    // a real boolean: Python's `not p.ok()` on a JS function is confusing
    return typeof planck !== "undefined" && !!planck.World;
  }

  // screen pixels (y down) <-> metres (y up)
  function toM(px, py) { return planck.Vec2(px / PPM, -py / PPM); }
  function xOf(b) { return b.getPosition().x * PPM; }
  function yOf(b) { return -b.getPosition().y * PPM; }

  function buildTerrain(points) {
    // points: [[screenX, screenY], ...] sampled from the game's own terrain
    //
    // One Chain, not a row of separate Edges. Box2D's own manual warns that a
    // body sliding over the seam between two edges can catch on it, and that
    // is exactly what was happening: the car climbed to ~x=540 and then stuck
    // against nothing visible, wheels spinning.
    if (terrainBody) { WORLD.destroyBody(terrainBody); terrainBody = null; }
    var body = WORLD.createBody();
    var verts = [];
    for (var i = 0; i < points.length; i++) {
      var m = toM(points[i][0], points[i][1]);
      var last = verts[verts.length - 1];
      if (last && Math.abs(last.x - m.x) < 1e-6 && Math.abs(last.y - m.y) < 1e-6) {
        continue;
      }
      verts.push(m);
    }
    if (verts.length >= 2) {
      body.createFixture(planck.Chain(verts, false), { friction: 1.1 });
    }
    terrainBody = body;
  }

  var carStats = null;      // the vehicle's own numbers, sent by the game

  function buildCar(x, y, angle) {
    var st = carStats || {};
    var wheelR = (st.wheel_r || 17) / PPM;
    var halfBase = (st.wheelbase || 64) / PPM / 2;
    var torque = st.torque || 90;
    var topSpeed = st.max_speed || 275;
    if (car) {
      [car.chassis, car.rear, car.front].forEach(function (b) {
        try { WORLD.destroyBody(b); } catch (e) {}
      });
      car = null;
    }
    var cx = x / PPM, cy = -y / PPM;

    // the body: a low, wide box, so it tips over if you land badly
    var chassis = WORLD.createDynamicBody({
      position: planck.Vec2(cx, cy),
      angle: angle || 0,        // lie flat on the slope instead of dropping in
      linearDamping: 0.02,
      angularDamping: 3.2,       // resist the wheelie that flipped the car
    });
    chassis.createFixture(planck.Box(halfBase + 0.36, 0.34), {
      density: 1.0, friction: 0.4, restitution: 0.05,
    });

    var ca = Math.cos(angle || 0), sa = Math.sin(angle || 0);
    function wheel(dx) {
      // the wheel sits 0.52 m "below" the chassis, along the chassis's own
      // down direction, so a car on a slope still has square wheels
      var w = WORLD.createDynamicBody({
        position: planck.Vec2(cx + dx * halfBase * ca + 0.52 * sa,
                              cy + dx * halfBase * sa - 0.52 * ca),
        angularDamping: 0.2,
      });
      w.createFixture(planck.Circle(wheelR), {
        density: 1.4, friction: 1.7, restitution: 0.05,
      });
      return w;
    }
    var rear = wheel(-0.78);
    var front = wheel(0.78);

    // WheelJoint = a suspension spring plus a motor. axis (0,1) means the
    // wheel may slide up and down against the spring but not sideways.
    var jr = WORLD.createJoint(planck.WheelJoint({
      motorSpeed: 0, maxMotorTorque: torque, enableMotor: true,
      frequencyHz: 4.2, dampingRatio: 0.7,
    }, chassis, rear, rear.getPosition(), planck.Vec2(0, 1)));
    var jf = WORLD.createJoint(planck.WheelJoint({
      // the front wheel free-rolls: driving both at full torque doubled the
      // pull and flipped the car over backwards
      motorSpeed: 0, maxMotorTorque: 0, enableMotor: false,
      frequencyHz: 4.2, dampingRatio: 0.7,
    }, chassis, front, front.getPosition(), planck.Vec2(0, 1)));

    car = { chassis: chassis, rear: rear, front: front,
            motorRear: jr, motorFront: jf };
  }

  function reset(x, y, angle, stats) {
    if (!ok()) return false;
    if (stats) {
      carStats = typeof stats === "string" ? JSON.parse(stats) : stats;
      // the level says how heavy its gravity is; Box2D was on a fixed -16
      if (carStats.gravity && WORLD) {
        WORLD.setGravity(planck.Vec2(0, -carStats.gravity / PPM));
      }
    }
    buildCar(x, y, angle || 0);
    return true;
  }

  function ensure(points, key) {
    if (!ok()) return false;
    if (!WORLD) {
      WORLD = new planck.World({ gravity: planck.Vec2(0, -16) });
    }
    if (key !== terrainKey) {
      terrainKey = key;
      buildTerrain(points || []);
      watchContacts();
    }
    ready = true;
    return true;
  }

  function step(dt, throttle) {
    if (!ready || !WORLD || !car) return null;
    // Box2D is happiest at a fixed step; run the frame in slices of 1/120 s
    var slice = 1 / 120;
    var left = Math.min(dt, 0.05);
    // the wheel's top speed in rad/s, from the vehicle's top speed in px/s
    var topRad = (carStats && carStats.max_speed ? carStats.max_speed : 275) / PPM / 0.42;
    var speed = -throttle * topRad;
    car.motorRear.setMotorSpeed(speed);
    car.motorFront.setMotorSpeed(speed);
    car.motorRear.enableMotor(true);
    car.motorFront.enableMotor(true);
    while (left > 0) {
      var h = Math.min(slice, left);
      WORLD.step(h, 8, 3);
      left -= h;
    }
    var p = car.chassis.getPosition();
    var rp = car.rear.getPosition();
    var fp = car.front.getPosition();
    return {
      x: p.x * PPM, y: -p.y * PPM,
      a: car.chassis.getAngle(),
      rx: rp.x * PPM, ry: -rp.y * PPM,
      fx: fp.x * PPM, fy: -fp.y * PPM,
      ra: car.rear.getAngle(), fa: car.front.getAngle(),
      vx: car.chassis.getLinearVelocity().x * PPM,
      vy: -car.chassis.getLinearVelocity().y * PPM,
    };
  }

  // -------------------------------------------------------------------------
  // Obstacles
  //
  // Designs taken from three MIT-licensed browser games, all of which drive
  // Box2D the same way this file does:
  //   annapurnageeks/rattletrap   - smashable crates, rope bridges
  //   nearbycoder/hapless-wheels  - mines, seesaws, trampolines, boost pads
  //   markcastle/fliprunner       - planks that shake and fall
  // Every one is an ordinary Box2D body or joint, so the car really hits it.
  // -------------------------------------------------------------------------
  var props = [];            // { body, kind, w, h, r, dead, anchors }
  var propByBody = new Map();
  var events = [];           // things that happened this frame, for the game

  // Every body a prop owns, including the anchors a jointed prop hangs from.
  // Those were never destroyed, so each run left them in the world for ever.
  function forgetProp(p) {
    if (propByBody.get(p.body) === p) propByBody.delete(p.body);
    (p.anchors || []).forEach(function (b) {
      try { WORLD.destroyBody(b); } catch (e) {}
    });
  }

  function removeProp(p) {
    p.dead = true;
    forgetProp(p);
    try { WORLD.destroyBody(p.body); } catch (e) {}
    var i = props.indexOf(p);
    if (i >= 0) props.splice(i, 1);
  }

  function addProp(spec) {
    if (!WORLD) return null;
    var x = spec.x, y = spec.y, kind = spec.kind;
    var body = null;

    if (kind === "tyre" || kind === "barrel") {
      // a cylinder lying on its side: a circle body, so it rolls
      var r = kind === "barrel" ? 0.30 : 0.36;
      body = WORLD.createDynamicBody({
        position: planck.Vec2(x / PPM, -y / PPM),
        angularDamping: kind === "barrel" ? 0.55 : 0.35,
        linearDamping: 0.05,
      });
      body.createFixture(planck.Circle(r), {
        density: kind === "barrel" ? 1.2 : 1.6,
        friction: kind === "barrel" ? 0.7 : 1.3,
        restitution: 0.15,
      });
      props.push({ body: body, kind: kind, r: r * PPM, dead: false });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "crate") {
      // a box that breaks: the fixture is destroyed on a hard enough hit
      body = WORLD.createDynamicBody({
        position: planck.Vec2(x / PPM, -y / PPM),
        angularDamping: 0.5,
      });
      var hw = (spec.w || 46) / PPM / 2, hh = (spec.h || 46) / PPM / 2;
      var fx = body.createFixture(planck.Box(hw, hh), {
        density: 0.8, friction: 0.8, restitution: 0.05,
      });
      var p = { body: body, kind: kind, w: hw * 2 * PPM, h: hh * 2 * PPM,
                dead: false, fx: fx };
      props.push(p);
      propByBody.set(body, p);

    } else if (kind === "mine") {
      body = WORLD.createBody({ position: planck.Vec2(x / PPM, -y / PPM) });
      body.createFixture(planck.Circle(0.34), {
        isSensor: true,   // it does not block the car, it goes off
      });
      props.push({ body: body, kind: kind, r: 0.34 * PPM, dead: false });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "plank") {
      // fliprunner: touch it and it shakes, then the bolt gives way
      var pw = (spec.w || 120) / PPM / 2;
      // createDynamicBody overwrites def.type, so a "static" plank was really
      // dynamic and dropped to the ground the moment it spawned
      body = WORLD.createBody({
        position: planck.Vec2(x / PPM, -y / PPM),
        type: "static",
      });
      body.createFixture(planck.Box(pw, 0.09), { friction: 1.0 });
      props.push({ body: body, kind: kind, w: pw * 2 * PPM, h: 8,
                   dead: false });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "seesaw") {
      // hapless-wheels: a plank on one revolute joint in the middle
      var sw = (spec.w || 150) / PPM / 2;
      var pivot = WORLD.createBody({ position: planck.Vec2(x / PPM, -y / PPM) });
      body = WORLD.createDynamicBody({
        position: planck.Vec2(x / PPM, -y / PPM),
        angularDamping: 0.4,
      });
      body.createFixture(planck.Box(sw, 0.10), { density: 1.0, friction: 1.0 });
      WORLD.createJoint(planck.RevoluteJoint({}, pivot, body,
                        body.getPosition()));
      props.push({ body: body, kind: kind, w: sw * 2 * PPM, h: 9, dead: false,
                   anchors: [pivot] });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "trampoline") {
      // a plank on a spring: land on it and it throws you back
      var tw = (spec.w || 120) / PPM / 2;
      var anchor = WORLD.createBody({ position: planck.Vec2(x / PPM, -y / PPM) });
      body = WORLD.createDynamicBody({
        position: planck.Vec2(x / PPM, -y / PPM),
        angularDamping: 0.9,
      });
      body.createFixture(planck.Box(tw, 0.08), {
        density: 0.6, friction: 0.9, restitution: 0.2,
      });
      WORLD.createJoint(planck.PrismaticJoint({
        enableLimit: true, lowerTranslation: -0.28, upperTranslation: 0.05,
        enableMotor: false,
      }, anchor, body, body.getPosition(), planck.Vec2(0, 1)));
      WORLD.createJoint(planck.DistanceJoint({
        frequencyHz: 5.5, dampingRatio: 0.25,
        length: 0.001,
      }, anchor, body));
      props.push({ body: body, kind: kind, w: tw * 2 * PPM, h: 8, dead: false,
                   anchors: [anchor] });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "rock") {
      // a boulder is a static polygon: solid, unclimbable, and it is part of
      // the ground rather than a painted bump
      var rw = (spec.w || 44) / PPM / 2, rh = (spec.h || 20) / PPM;
      body = WORLD.createBody({ position: planck.Vec2(x / PPM, -y / PPM) });
      body.createFixture(planck.Polygon([
        planck.Vec2(-rw, -rh), planck.Vec2(-rw * 0.6, rh * 0.5),
        planck.Vec2(0, rh), planck.Vec2(rw * 0.6, rh * 0.5),
        planck.Vec2(rw, -rh),
      ]), { friction: 1.0 });
      props.push({ body: body, kind: "rock", w: rw * 2 * PPM, h: rh * PPM,
                   dead: false });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "log") {
      // a fallen log rolls when the car hits it
      var lr = (spec.h || 16) / PPM;
      body = WORLD.createDynamicBody({
        position: planck.Vec2(x / PPM, -y / PPM),
        angularDamping: 0.6,
      });
      body.createFixture(planck.Circle(lr), {
        density: 1.1, friction: 1.2, restitution: 0.05,
      });
      props.push({ body: body, kind: "log", r: lr * PPM, dead: false });
      propByBody.set(body, props[props.length - 1]);

    } else if (kind === "bridge") {
      // annapurnageeks/rattletrap: a rope bridge is a row of plank bodies
      // linked by revolute joints, pinned at both ends. It sags, it swings,
      // and a heavy landing makes it dance.
      var planks = Math.max(5, Math.min(10, Math.round((spec.w || 340) / 44)));
      var span = (spec.w || 340) / PPM;
      var seg = span / planks;
      var prev = null;
      var bridgeAnchors = [];
      for (var i = 0; i < planks; i++) {
        var t = (i + 0.5) / planks;
        var bx = (x / PPM) - span / 2 + seg * (i + 0.5);
        // a little sag in the middle, so it hangs instead of standing flat
        var by = (-y / PPM) - Math.sin(t * Math.PI) * (spec.sag || 0.35);
        var plankBody = WORLD.createDynamicBody({
          position: planck.Vec2(bx, by),
          angularDamping: 0.7,
        });
        plankBody.createFixture(planck.Box(seg * 0.46, 0.07), {
          density: 0.9, friction: 1.1, restitution: 0.02,
        });
        if (i === 0) {
          // the far end is bolted to the world
          var anchor = WORLD.createBody({ position: plankBody.getPosition() });
          bridgeAnchors.push(anchor);
          WORLD.createJoint(planck.RevoluteJoint({}, anchor, plankBody,
                            plankBody.getPosition()));
        } else {
          WORLD.createJoint(planck.RevoluteJoint({}, prev, plankBody,
                            plankBody.getPosition()));
        }
        if (i === planks - 1) {
          var anchor2 = WORLD.createBody({ position: plankBody.getPosition() });
          bridgeAnchors.push(anchor2);
          WORLD.createJoint(planck.RevoluteJoint({}, anchor2, plankBody,
                            plankBody.getPosition()));
        }
        props.push({ body: plankBody, kind: "plank", w: seg * PPM, h: 8,
                     dead: false, anchors: bridgeAnchors });
        propByBody.set(plankBody, props[props.length - 1]);
        prev = plankBody;
      }

    } else if (kind === "boost") {
      body = WORLD.createBody({ position: planck.Vec2(x / PPM, -y / PPM) });
      body.createFixture(planck.Box((spec.w || 90) / PPM / 2, 0.12),
                         { isSensor: true });
      props.push({ body: body, kind: kind, w: (spec.w || 90), h: 12, dead: false });
      propByBody.set(body, props[props.length - 1]);
    }
    return body;
  }

  function buildProps(list) {
    props.forEach(function (p) {
      forgetProp(p);
      try { if (p.body) WORLD.destroyBody(p.body); } catch (e) {}
    });
    props = [];
    propByBody = new Map();
    events = [];
    // a JSON string, because a Python list arrives as a PyProxy and its
    // entries are not plain objects here
    var arr = list;
    if (typeof list === "string") {
      try { arr = JSON.parse(list); } catch (e) { arr = []; }
    }
    (arr || []).forEach(addProp);
  }

  function carBody() { return car ? car.chassis : null; }

  function propStates() {
    // what the page needs to draw each prop
    return props.map(function (p) {
      var pos = p.body.getPosition();
      return {
        kind: p.kind, dead: p.dead,
        x: pos.x * PPM, y: -pos.y * PPM,
        a: p.body.getAngle(),
        w: p.w || 0, h: p.h || 0, r: p.r || 0,
      };
    });
  }

  function drainEvents() {
    var e = events;
    events = [];
    // a JSON string, for the same reason the props go in as one
    return JSON.stringify(e);
  }

  // watch for the moments that matter: a crate hit hard, a mine touched
  function watchContacts() {
    if (!WORLD.__kheloContacts) {
      WORLD.__kheloContacts = true;
      WORLD.on("begin-contact", function (contact) {
        var a = contact.getFixtureA().getBody();
        var b = contact.getFixtureB().getBody();
        var carB = car ? car.chassis : null;
        var isCar = (a === carB || b === carB);
        var mine = null, crate = null, boost = null;
        // a Map, not a scan: with 200 props and hundreds of contacts a step
        // the old forEach made this quadratic
        var pa = propByBody.get(a), pb = propByBody.get(b);
        [pa, pb].forEach(function (p) {
          if (!p) return;
          if (p.kind === "mine") mine = p;
          if (p.kind === "crate") crate = p;
          if (p.kind === "boost") boost = p;
        });
        if (!isCar) return;          // props touching props do nothing to the player
        if (boost && !boost.dead) {
          var cb = car.chassis;
          var fwd = cb.getWorldVector(planck.Vec2(1, 0));
          cb.applyLinearImpulse(planck.Vec2(fwd.x * 6, fwd.y * 6),
                                cb.getWorldCenter(), true);
          events.push({ kind: "boost", x: boost.body.getPosition().x * PPM,
                        y: -boost.body.getPosition().y * PPM });
        }
        if (mine && !mine.dead) {
          mine.dead = true;
          events.push({ kind: "mine", x: mine.body.getPosition().x * PPM,
                        y: -mine.body.getPosition().y * PPM });
        }
        if (crate && !crate.dead) {
          // only a real hit breaks it, not a gentle nudge
          var v = crate.body.getLinearVelocity();
          var speed = Math.hypot(v.x, v.y);
          var other = (crate.body === a) ? b : a;
          var ov = other.getLinearVelocity();
          var rel = Math.hypot(v.x - ov.x, v.y - ov.y);
          if (rel > 4.5) {
            var at = crate.body.getPosition();
            events.push({ kind: "crate", x: at.x * PPM, y: -at.y * PPM });
            // it used to keep colliding: the flag hid the drawing but the
            // fixture stayed, so you hit an invisible wall
            removeProp(crate);
          }
        }
      });
    }
  }

  window.phys = {
    ok: ok,
    ensure: ensure,
    reset: reset,
    step: step,
    props: buildProps,
    propStates: propStates,
    events: drainEvents,
    PPM: PPM,
  };
})();
