// Hält die Verbindung zum Server: lädt den Stand, hört den Strom und beginnt nach jedem Abbruch neu.
// Kennt weder Browser noch Uhr, beides kommt von außen, damit `node --test` alles prüfen kann.

const FIRST_PAUSE = 1000;
const LONGEST_PAUSE = 10_000;

/**
 * Durch sie geht jede Anfrage der Seite. Schließt das Büro, warten alle hier: Der Server nimmt dann nichts mehr an, und
 * der Browser schriebe jede als Fehler auf. Bleibt es doch offen, gehen sie hinaus, als wäre nichts gewesen.
 */
export class Gate {
  #opens = null;

  shut() {
    this.#opens ??= Promise.withResolvers();
  }

  open() {
    this.#opens?.resolve();
    this.#opens = null;
  }

  /** Endet, sobald sie offen ist. */
  async passed() {
    // Zwischen dem Öffnen und hier kann sie schon wieder zu sein.
    while (this.#opens) await this.#opens.promise;
  }
}

/** Pause vor dem nächsten Versuch in Millisekunden: verdoppelt sich, höchstens zehn Sekunden. */
export function pause(failures) {
  return Math.min(FIRST_PAUSE * 2 ** failures, LONGEST_PAUSE);
}

/**
 * @param {object} world
 * @param {() => Promise<object>} world.loadState `GET /api/stand`; schlägt fehl, wenn der Server fehlt
 * @param {() => EventSource} world.openStream `GET /api/strom`
 * @param {(milliseconds: number) => Promise<void>} world.wait
 * @param {object} page
 * @param {(state: object) => void} page.showState
 * @param {(event: object) => void} page.showEvent
 * @param {(connected: boolean) => void} page.showConnection
 * @param {AbortSignal} [signal] beendet die Verbindung für immer
 */
export async function stayConnected(world, page, signal) {
  let failures = 0;
  while (!signal?.aborted) {
    try {
      // Erst laden, dann hören: Der Strom beginnt selbst mit einem Stand, dazwischen fehlt nichts.
      page.showState(await world.loadState());
      await listen(world.openStream(), page, signal, () => {
        failures = 0;
        page.showConnection(true);
      });
    } catch {
      // Der Server antwortet nicht. Das ist derselbe Fall wie ein abgebrochener Strom.
    }
    if (signal?.aborted) return;
    page.showConnection(false);
    await world.wait(pause(failures));
    failures += 1;
  }
}

/** Endet, sobald der Strom abbricht. Der eigene Neuversuch von EventSource gibt bei Fehlern auf. */
function listen(stream, page, signal, opened) {
  return new Promise((resolve) => {
    const end = () => {
      stream.close();
      signal?.removeEventListener("abort", end);
      resolve();
    };
    stream.addEventListener("open", opened);
    stream.addEventListener("stand", (message) => page.showState(JSON.parse(message.data)));
    stream.addEventListener("ereignis", (message) => page.showEvent(JSON.parse(message.data)));
    stream.addEventListener("error", end);
    signal?.addEventListener("abort", end);
  });
}
