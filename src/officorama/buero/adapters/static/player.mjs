// Spielt Klänge ab, höchstens einen zugleich. Ausgepackt statt gestreamt: Nur so läuft eine Schleife ohne Lücke weiter und beginnt ein zweiter Klang genau dort, wo der erste war.

/** Das Ohr hört Lautstärke nicht gleichmäßig: Die Hälfte des Reglers soll halb so laut klingen. */
export const loudness = (percent) => (percent / 100) ** 2;

export class Player {
  #world;
  #context = null;
  #gain = null;
  /** Was gerade klingt; `null`, wenn nichts. */
  #source = null;
  /** Ausgepackte Klänge je Adresse. */
  #known = new Map();
  /** Seit wann `at` zählt, auf der Uhr des Kontexts. */
  #since = 0;
  #at = 0;
  #turn = 0;
  /** Bricht ab, was noch lädt. @type {AbortController | null} */
  #loading = null;
  /** Bis der Klang ausgepackt ist, der gerade dran ist. Das lässt sich nicht abbrechen. */
  #unpacking = null;
  #volume = 0;
  /** Adresse des gewählten Klangs. */
  address = null;
  /** @type {"still" | "loading" | "playing" | "broken"} */
  state = "still";
  loop = false;

  /**
   * @param {object} world
   * @param {() => AudioContext} world.context
   * @param {(address: string, signal: AbortSignal) => Promise<ArrayBuffer>} world.load
   * @param {() => void} world.changed
   */
  constructor(world) {
    this.#world = world;
  }

  /** Der gewählte Klang, sobald er da ist. @returns {AudioBuffer | null} */
  get buffer() {
    return this.#known.get(this.address) ?? null;
  }

  /** Wo es gerade ist, in Sekunden. */
  get position() {
    if (this.state !== "playing") return this.#at;
    const { duration } = this.buffer;
    const now = this.#at + this.#context.currentTime - this.#since;
    return this.loop ? now % duration : Math.min(now, duration);
  }

  /** @param {string[]} [keep] Klänge, die gleich wieder dran sein können; alle anderen gibt er her */
  async play(address, at = 0, keep = []) {
    const mine = this.#halt();
    this.address = address;
    this.#at = at;
    for (const each of this.#known.keys()) if (each !== address && !keep.includes(each)) this.#known.delete(each);
    if (!this.#context) {
      this.#context = this.#world.context();
      this.#gain = this.#context.createGain();
      this.#gain.gain.value = loudness(this.#volume);
      this.#gain.connect(this.#context.destination);
    }
    const context = this.#context;
    // Schließt der Nutzer, während der Ton noch anläuft, sagt der Browser es ab. Das ist kein Fehler.
    context.resume().catch(() => {});
    if (!this.buffer) {
      this.#loading = new AbortController();
      this.#become("loading");
      let buffer = null;
      try {
        const packed = await this.#world.load(address, this.#loading.signal);
        // Einer nach dem anderen: Wer schnell weitergeht, packt nicht jeden übersprungenen aus.
        await this.#unpacking;
        if (mine !== this.#turn) return;
        const work = context.decodeAudioData(packed);
        this.#unpacking = work.catch(() => {});
        buffer = await work;
      } catch {
        // Beschädigt oder inzwischen weg: Das steht dann da.
      }
      if (mine !== this.#turn) return;
      if (!buffer?.duration) return this.#become("broken");
      this.#known.set(address, buffer);
    }
    // Ist der zweite Klang kürzer, beginnt er vorn.
    this.#start(this.#at < this.buffer.duration ? this.#at : 0);
  }

  pause() {
    const at = this.position;
    this.#halt();
    this.#at = at;
    this.#rest();
  }

  seek(seconds) {
    if (!this.buffer) return;
    const at = Math.min(Math.max(0, seconds), this.buffer.duration);
    if (this.state === "playing") {
      this.#halt();
      return this.#start(at < this.buffer.duration ? at : 0);
    }
    this.#at = at;
    this.#world.changed();
  }

  setLoop(on) {
    if (this.state === "playing") {
      this.#at = this.position;
      this.#since = this.#context.currentTime;
      this.#source.loop = on;
    }
    this.loop = on;
    this.#world.changed();
  }

  /** @param {number} percent 0 bis 100; bis es jemand sagt, ist es stumm */
  setVolume(percent) {
    this.#volume = percent;
    if (this.#gain) this.#gain.gain.value = loudness(percent);
  }

  /** Still und wieder am Anfang. */
  stop() {
    this.#halt();
    this.#at = 0;
    this.#rest();
  }

  /** Nichts klingt mehr, und kein Klang behält Speicher. */
  leave() {
    this.#halt();
    this.#context?.close();
    this.#context = this.#gain = this.#unpacking = this.address = null;
    this.#known.clear();
    this.#at = 0;
    this.#become("still");
  }

  #start(at) {
    const source = this.#context.createBufferSource();
    source.buffer = this.buffer;
    source.loop = this.loop;
    source.connect(this.#gain);
    source.onended = () => {
      if (this.#source !== source) return;
      this.#source = null;
      this.#at = 0;
      this.#rest();
    };
    source.start(0, at);
    this.#source = source;
    this.#at = at;
    this.#since = this.#context.currentTime;
    this.#become("playing");
  }

  /** @returns {number} der wievielte Wunsch das ist: Was vorher lud, zählt nicht mehr */
  #halt() {
    this.#loading?.abort();
    this.#loading = null;
    const source = this.#source;
    this.#source = null;
    source?.stop();
    return ++this.#turn;
  }

  /** Ein Kontext, der weiterläuft, rechnet auch Stille. */
  #rest() {
    this.#context?.suspend();
    this.#become("still");
  }

  #become(state) {
    this.state = state;
    this.#world.changed();
  }
}
