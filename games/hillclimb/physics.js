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
    if (terrainBody) { WORLD.destroyBody(terrainBody); terrainBody = null; }
    var body = WORLD.createBody();
    for (var i = 1; i < points.length; i++) {
      var a = toM(points[i - 1][0], points[i - 1][1]);
      var b = toM(points[i][0], points[i][1]);
      if (a.x === b.x && a.y === b.y) continue;
      body.createFixture(planck.Edge(a, b), { friction: 1.1 });
    }
    terrainBody = body;
  }

  function buildCar(x, y) {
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
      linearDamping: 0.02,
      angularDamping: 0.6,
    });
    chassis.createFixture(planck.Box(1.15, 0.34), {
      density: 1.0, friction: 0.4, restitution: 0.05,
    });

    function wheel(dx) {
      var w = WORLD.createDynamicBody({
        position: planck.Vec2(cx + dx, cy - 0.52),
        angularDamping: 0.2,
      });
      w.createFixture(planck.Circle(0.42), {
        density: 1.4, friction: 1.6, restitution: 0.05,
      });
      return w;
    }
    var rear = wheel(-0.78);
    var front = wheel(0.78);

    // WheelJoint = a suspension spring plus a motor. axis (0,1) means the
    // wheel may slide up and down against the spring but not sideways.
    var jr = WORLD.createJoint(planck.WheelJoint({
      motorSpeed: 0, maxMotorTorque: 30, enableMotor: true,
      frequencyHz: 4.2, dampingRatio: 0.7,
    }, chassis, rear, rear.getPosition(), planck.Vec2(0, 1)));
    var jf = WORLD.createJoint(planck.WheelJoint({
      motorSpeed: 0, maxMotorTorque: 30, enableMotor: true,
      frequencyHz: 4.2, dampingRatio: 0.7,
    }, chassis, front, front.getPosition(), planck.Vec2(0, 1)));

    car = { chassis: chassis, rear: rear, front: front,
            motorRear: jr, motorFront: jf };
  }

  function reset(x, y) {
    if (!ok()) return false;
    buildCar(x, y);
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
    }
    ready = true;
    return true;
  }

  function step(dt, throttle) {
    if (!ready || !WORLD || !car) return null;
    // Box2D is happiest at a fixed step; run the frame in slices of 1/120 s
    var slice = 1 / 120;
    var left = Math.min(dt, 0.05);
    var speed = -throttle * 38;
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

  window.phys = {
    ok: ok,
    ensure: ensure,
    reset: reset,
    step: step,
    PPM: PPM,
  };
})();
