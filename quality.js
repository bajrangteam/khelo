// ---------------------------------------------------------------------------
// Khelo - how sharp should this device draw?
//
// A canvas at devicePixelRatio 2 has four times the pixels of one at 1. On a
// cheap phone that is the difference between 25 fps and 50. These two hints
// are the standard, cheap way to guess the device's class before a single
// frame is drawn; nothing here is a hard rule, it is a starting point.
//
//   navigator.hardwareConcurrency - logical cores (every browser)
//   navigator.deviceMemory        - GB of RAM, rounded (Chrome only)
//
// A game reads window.KHELO_DPR instead of devicePixelRatio and multiplies it
// by its own cap, so nothing changes on a good phone.
// ---------------------------------------------------------------------------
(function () {
  var cores = navigator.hardwareConcurrency || 0;
  var mem = navigator.deviceMemory || 0;
  var small = (cores > 0 && cores <= 4) || (mem > 0 && mem <= 4);
  // also honour a phone that has asked for less motion
  var calm = window.matchMedia &&
             window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.KHELO_DPR = (small || calm) ? 1 : 2;
  window.KHELO_LOW = !!(small || calm);
})();
