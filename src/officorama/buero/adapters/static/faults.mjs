// Fehler in der Seite melden, damit sie auch im Protokoll des Programms stehen (Spec 3.14). Reine Logik.
// Lädt nichts anderes: Sonst nähme ein Fehler dort auch die Meldung mit.

/** Mehr meldet eine Seite nicht, bis sie neu lädt. Ein Fehler in jedem Bild füllte sonst das Protokoll. */
export const MOST = 20;
const [KIND, MESSAGE, STACK] = [100, 1000, 5000];

export class FaultReports {
  #known = new Set();

  /** @param {(fault: {art: string, meldung: string, stapel: string}) => void} send */
  constructor(send) {
    this.send = send;
  }

  /** @param {unknown} thrown was geworfen wurde; das muss kein `Error` sein @param {string} where Stelle, falls der Fehler keine nennt */
  report(thrown, where = "") {
    const known = thrown instanceof Error;
    const fault = {
      art: (known ? thrown.name : "Error").slice(0, KIND),
      meldung: (known ? thrown.message : String(thrown)).slice(0, MESSAGE),
      stapel: ((known && thrown.stack) || where).slice(0, STACK),
    };
    const key = `${fault.art} ${fault.stapel}`;
    if (this.#known.has(key) || this.#known.size >= MOST) return;
    this.#known.add(key);
    this.send(fault);
  }

  /** Ein Ereignis `error`: ein Fehler im Skript oder eine Datei, die nicht lud. */
  heard({ error, message, filename, lineno, colno, target }) {
    if (error || message) return this.report(error ?? message, `${filename}:${lineno}:${colno}`);
    // Lädt ein Bild nicht, sagt es die Seite an seiner Stelle selbst.
    const file = target?.tagName === "SCRIPT" ? target.src : target?.rel === "stylesheet" ? target.href : "";
    if (file) this.report(`${file} lud nicht`, `${file}:0`); // kein Text: Steht nur im Protokoll.
  }
}
