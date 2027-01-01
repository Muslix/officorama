// Ruft `requestAnimationFrame` nur in jedem dritten Bild auf, also 20-mal je Sekunde. Seltener geht nicht: Ein Schritt
// zählt höchstens 50 ms (`STEP` in `room/pace.mjs`), sonst ginge die Bewegung langsamer als die Uhr.
(() => {
  const EVERY = 50;
  const SLACK = 8; // Ein halbes Bild: Die Zeiten der Bilder schwanken etwas.
  const next = window.requestAnimationFrame.bind(window);
  let waiting = new Map();
  let count = 0;
  let last = -Infinity;
  let asked = false;

  function frame(time) {
    if (time - last < EVERY - SLACK) {
      next(frame);
      return;
    }
    last = time;
    asked = false;
    const due = waiting;
    waiting = new Map();
    for (const [id, call] of due) if (due.has(id)) call(time);
  }

  window.requestAnimationFrame = (call) => {
    waiting.set(++count, call);
    if (!asked) next(frame);
    asked = true;
    return count;
  };
  window.cancelAnimationFrame = (id) => void waiting.delete(id);
})();
