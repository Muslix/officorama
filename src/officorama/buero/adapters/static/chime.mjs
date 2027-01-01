// Der kurze Ton, wenn in „Für dich“ etwas dazukommt (Spec 11). Gerechnet statt abgespielt: Das spart eine Datei.

import { inOneWindow } from "./one-window.mjs";

/** Beginn in Sekunden und Tonhöhe in Hertz. */
const NOTES = [[0, 587], [0.13, 880]];
const [LOUD, SILENT, LASTS] = [0.12, 0.0001, 0.45];

/** Für etwas Neues: Sind mehrere Fenster offen, klingt nur eines. Der Ton gilt für alle, und zweimal zugleich wäre er doppelt so laut. */
export function chimeOnce() {
  // Ein Fenster, das nicht klingen darf, nimmt den anderen den Ton nicht weg.
  if (!navigator.userActivation.hasBeenActive) return;
  inOneWindow("ton", chime);
}

export function chime() {
  // Solange der Nutzer die Seite nicht angefasst hat, lässt der Browser keinen Ton zu.
  if (!navigator.userActivation.hasBeenActive) return;
  const context = new AudioContext();
  for (const [begins, frequency] of NOTES) {
    const start = context.currentTime + begins;
    const tone = new OscillatorNode(context, { frequency });
    const volume = new GainNode(context, { gain: SILENT });
    volume.gain.setValueAtTime(SILENT, start);
    volume.gain.exponentialRampToValueAtTime(LOUD, start + 0.015);
    volume.gain.exponentialRampToValueAtTime(SILENT, start + LASTS);
    tone.connect(volume).connect(context.destination);
    tone.start(start);
    tone.stop(start + LASTS);
  }
  // Offen gelassen, rechnet er im Leerlauf weiter.
  setTimeout(() => context.close(), 1500);
}
