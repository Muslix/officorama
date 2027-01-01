// Besorgungen: Wer jemandem schreibt, geht hin, und wer einen Zettel fürs schwarze Brett hat, geht dorthin. Hier steht,
// wer als Nächstes wohin geht, wie lange er dort bleibt und welche Zettel liegen bleiben. Reine Logik über den Menschen aus
// `crew.mjs`; Zeit und Wege kommen von dort. Schreibt der Nutzer, kommt seine Figur „Du“ dafür zur Tür herein.

import { GUEST_PLACE, PLACES } from "./floorplan.mjs";
import { wordsOf } from "../sentences.mjs";
import { OUTSIDE } from "./paths.mjs";

/** So viele Gänge hat eine Person höchstens vor sich, den laufenden mitgezählt (Spec 2). */
export const MOST = 3;
/** So lange bleibt eine Sprechblase stehen, in Sekunden. */
export const TALK = 8;
/** Warten schon andere, reicht es zum Lesen auch so. */
export const HURRIED = 5;
/** Einen Zettel hinlegen. */
export const LAYING = 1.4;
/** Einen Zettel ans Brett hängen, und nach wie vielen Sekunden davon er hängt. */
export const HANGING = 1.8;
/** Mit leerem Kontext beginnt es mit einem Kaffee. */
export const DRINKING = 6;
/** Den Müll bringt sie höchstens so oft hinaus, in Sekunden: Wer vieles nacheinander löscht, wischt dazwischen. */
export const TRASH_EVERY = 45;
const PRESSED = 0.9;
const BOARD_PLACE = "brett";
const COFFEE_PLACES = PLACES.filter(({ id }) => id.startsWith("kaffee_")).map(({ id }) => id);
/** Der Nutzer, als Absender wie als Figur. */
export const YOU = "du";
/** So lange nach dem Stand kommt spätestens das Ereignis dazu: Bis dahin liegt noch kein Zettel da. */
const LATE = 0.5;

/** Wer sich meldet oder angehalten ist, bleibt dabei, auch wenn jemand mit ihm spricht: Das ist wichtiger. */
const UNMOVED = new Set(["meldet", "haelt", "haelt_inne"]);

/** Woran man eine Nachricht in Stand und Ereignis wiedererkennt. Die Zeit allein reicht nicht, sie geht nur auf die Sekunde. */
const letterOf = ({ zeit, von, an, text }) => JSON.stringify([zeit, von, an, text]);
const away = (person) => person.zustand === "weg";
const speaking = ({ visit }) => Boolean(visit) && visit.since !== null && !visit.note;

export class Errands {
  /** Wessen Sprechblase der Nutzer gerade liest: Sie bleibt so lange stehen. */
  reading = null;
  #members;
  #people = new Map();
  #sent = 0;
  /** Je Person, die nicht da ist: seit wann, und ihre Zettel, je Kennung der Nachricht, seit wann wir sie kennen. */
  #notes = new Map();
  #invite;
  /** Je Person, wann sie zuletzt mit dem Müll losging. */
  #emptied = new Map();
  /** Im Meeting geht niemand los. Was inzwischen geschrieben wird, bleibt in der Schlange. */
  #resting = false;

  /**
   * @param {Map<string, object>} members die Menschen im Raum, wie `crew.mjs` sie führt
   * @param {(id: string) => object} invite stellt einen Besucher vor die Tür, der nur für seine Gänge hereinkommt
   */
  constructor(members, invite) {
    this.#members = members;
    this.#invite = invite;
  }

  /** Ein neuer Stand. `first`: Was schon geschrieben ist, liegt schon da. */
  show(people, now, first) {
    if (!first) for (const person of people) if (this.#justFresh(person)) this.#fetchCoffee(person.id);
    if (!first) for (const person of people) if (this.#justTidied(person)) this.#takeOut(person.id, now);
    this.#people = new Map(people.map((person) => [person.id, person]));
    for (const person of people.filter(away)) {
      const before = this.#notes.get(person.id);
      // Solange es dieselbe Abwesenheit ist, bleibt liegen, was schon da liegt, auch was vor dem Weggehen geschrieben ist.
      const letters = before?.seit === person.seit ? before.letters : new Map();
      const written = (person.nachrichten ?? []).filter(({ an, zeit }) => an === person.id && Date.parse(zeit) >= Date.parse(person.seit));
      for (const letter of written.map(letterOf)) if (!letters.has(letter)) letters.set(letter, first ? -Infinity : now);
      this.#notes.set(person.id, { seit: person.seit, letters });
    }
  }

  /** Jemand hat geschrieben. Kommt der Absender von außerhalb, geht hier niemand los, es sei denn, es ist der Nutzer. */
  send(message) {
    const letter = { to: message.an, text: wordsOf(message), letter: letterOf(message) };
    if (message.von === YOU) return this.#visit(letter);
    const sender = this.#members.get(message.von);
    if (!sender?.goal || message.von === message.an) return;
    // Wer beim Schreiben schon weg ist, bekommt einen Zettel, auch wenn er laut Stand erst einen Moment danach ging.
    this.#leaveNote(letter);
    this.#queue(sender, letter);
  }

  /** Der Nutzer hat geschrieben. Sagt er allen dasselbe, sagt er es einmal, und die anderen schauen dabei auf. */
  #visit(letter) {
    if (!this.#spot(letter)) return;
    this.#leaveNote(letter);
    const you = this.#members.get(YOU) ?? this.#invite(YOU);
    // Einen Zettel hört niemand: Er zählt nur für den, auf dessen Tisch er liegt.
    const heard = ({ to }) => !away(this.#people.get(to));
    const same = heard(letter) && [you.visit, ...you.letters].find((other) => other?.text === letter.text && !other.note && heard(other));
    if (same) same.also = [...(same.also ?? []), letter.to];
    else this.#queue(you, letter);
  }

  /** Ein neuer Zettel fürs schwarze Brett. Ist niemand im Raum, der ihn aufhängt, hängt er gleich. */
  hang(id, pin) {
    const member = this.#members.get(id);
    if (member?.goal?.place) this.#queue(member, { to: null, pin });
  }

  /** Ein Zettel für den Kasten unter dem Brett. */
  drop(id, slip) {
    const member = this.#members.get(id);
    if (member?.goal?.place) this.#queue(member, { to: null, pin: slip, slip: true });
  }

  /** Ihr Kontext ist leer, seit wir zuletzt hinsahen. */
  #justFresh({ id, frisch }) {
    const before = this.#people.get(id);
    return Boolean(before) && frisch?.schritt === "frisch" && (before.frisch?.schritt !== "frisch" || before.frisch.zeit !== frisch.zeit);
  }

  /** Sie hat etwas gelöscht, seit wir zuletzt hinsahen. */
  #justTidied({ id, entsorgt }) {
    const before = this.#people.get(id);
    return Boolean(before && entsorgt) && before.entsorgt !== entsorgt;
  }

  /** Wer putzt, trägt danach einen Müllsack zur Tür hinaus. Wer sich meldet oder angehalten ist, bleibt. */
  #takeOut(id, now) {
    const member = this.#members.get(id);
    const waits = member?.visit?.trash || member?.letters.some(({ trash }) => trash);
    if (!member?.goal?.mops || UNMOVED.has(member.goal.act) || waits || now - (this.#emptied.get(id) ?? -Infinity) < TRASH_EVERY) return;
    this.#emptied.set(id, now);
    this.#queue(member, { to: null, trash: true });
  }

  /** Papiere weg, Kaffee holen, zurück an denselben Tisch. */
  #fetchCoffee(id) {
    const member = this.#members.get(id);
    if (member?.goal?.place) this.#queue(member, { to: null, coffee: true });
  }

  #queue(member, errand) {
    this.#sent += 1;
    member.letters.push({ ...errand, number: this.#sent });
    while (member.letters.length + (member.visit ? 1 : 0) > MOST) member.letters.shift();
  }

  /** Welche Zettel fürs Brett noch jemand in der Hand hat. Fällt ein Gang weg, hängt der Zettel trotzdem. */
  carried(now) {
    const hangs = (visit) => visit.since !== null && now - visit.since >= PRESSED;
    const errands = [...this.#members.values()].flatMap(({ visit, letters }) => [...(visit && !hangs(visit) ? [visit] : []), ...letters]);
    return new Set(errands.map(({ pin }) => pin).filter(Boolean));
  }

  /** Alle sind sofort am Ziel. Jeder offene Gang gilt als erledigt, als geschrieben wurde: Wer da schon weg war, hat seinen Zettel. */
  settle() {
    this.reading = null;
    for (const { letters } of this.#notes.values()) for (const letter of letters.keys()) letters.set(letter, -Infinity);
  }

  /**
   * Ob alle Gänge ruhen. Wer dabei schon spricht oder einen Zettel aufhängt, ist damit fertig; wer erst unterwegs ist, geht
   * danach noch einmal los.
   */
  rest(on) {
    this.#resting = on;
    if (!on) return;
    for (const member of this.#members.values()) {
      const { visit } = member;
      if (!visit) continue;
      this.#finish(member);
      if (visit.since === null) member.letters.unshift(visit);
    }
  }

  /** Was sich für eine Person seit dem letzten Schritt geändert hat. Danach stimmt `member.visit`. */
  step(member, now) {
    if (!member.goal) {
      // Die Sitzung ist zu Ende: Alles bleibt liegen, die Person geht zur Tür.
      this.#finish(member);
      member.letters = [];
      return;
    }
    if (this.#resting) return;
    const last = member.visit?.to;
    if (member.visit) this.#carryOn(member, now);
    if (!member.visit) this.#next(member, last);
  }

  /** Was jemand an seinem Ziel tut, und zu wem er dabei schaut. */
  act(member) {
    const { visit, goal } = member;
    if (visit) {
      const act = visit.since === null ? (goal.act === "meldet" ? "meldet" : "ruht") : visit.coffee ? "kaffee" : visit.slip ? "legt_hin" : visit.pin ? "haengt_auf" : visit.note ? "legt_hin" : "spricht";
      return { act, towards: visit.note ? null : (this.#members.get(visit.to)?.place ?? null) };
    }
    const guest = this.#speaker(member);
    if (guest && !UNMOVED.has(goal.act)) return { act: "hoert_zu", towards: guest.visit.spot };
    return { act: goal.act, towards: null };
  }

  /** Mitten im Gespräch steht niemand auf, es sei denn, seine Sitzung ist zu Ende. */
  held = (member) => Boolean(this.#speaker(member));

  /** Ob jemand zu ihr will: Dann zieht sie nicht weiter. */
  awaited = ({ id }) => [...this.#members.values()].some(({ visit, letters }) => visit?.to === id || letters.some(({ to }) => to === id));

  /** Mit wem jemand gerade an einem Tisch steht und spricht, ob er redet oder zuhört. */
  partner = (member) => (speaking(member) ? member.visit.to : (this.#guests(member).find(speaking)?.id ?? null));

  /** Was gerade gesagt wird, je Person, die spricht. */
  speeches() {
    return new Map([...this.#members.values()].filter(speaking).map(({ id, visit }) => [id, visit.text]));
  }

  /**
   * Wie viele Zettel auf welchem Tisch liegen. Was noch jemand in der Hand hat, liegt nicht da; wer zurückkommt, nimmt
   * seine Zettel weg, sobald er sitzt.
   */
  notes(now) {
    const carried = new Set([...this.#members.values()].flatMap(({ visit, letters }) => [...(visit ? [visit] : []), ...letters]).map(({ letter }) => letter));
    const found = new Map();
    for (const [id, { letters }] of this.#notes) {
      const person = this.#people.get(id);
      if (!person || (!away(person) && this.#members.get(id)?.home !== false)) {
        this.#notes.delete(id);
        continue;
      }
      const lying = [...letters].filter(([letter, since]) => now - since >= LATE && !carried.has(letter)).length;
      if (lying && person.tisch) found.set(person.tisch, lying);
    }
    return found;
  }

  #carryOn(member, now) {
    const { visit } = member;
    const other = this.#members.get(visit.to);
    if (visit.since !== null) {
      const long = visit.coffee ? DRINKING : visit.pin ? HANGING : visit.note ? LAYING : this.#pressed(member) ? HURRIED : TALK;
      const left = !visit.note && !other?.goal;
      if (left || (now - visit.since >= long && (visit.note || this.reading !== member.id))) this.#finish(member);
      return;
    }
    // Wer unterwegs ist, richtet sich danach, wo der andere jetzt hingehört.
    const spot = this.#spot(visit);
    if (spot !== visit.spot) {
      this.#finish(member);
      if (spot && !this.#taken(spot, member)) member.visit = { ...visit, spot };
      else if (spot) member.letters.unshift(visit);
      return;
    }
    if (member.state !== "here" || member.place !== spot) return;
    const note = Boolean(visit.pin || visit.coffee) || away(this.#people.get(visit.to));
    if (!note && !atSeat(other)) return;
    Object.assign(visit, { note, since: now });
    this.#leaveNote(visit);
  }

  /** Ist der Empfänger nicht da, hat er jetzt diesen Zettel. Zu sehen ist er erst, wenn ihn niemand mehr trägt. */
  #leaveNote({ to, letter }) {
    const person = this.#people.get(to);
    if (person && away(person)) this.#notes.get(to).letters.set(letter, -Infinity);
  }

  #finish(member) {
    member.visit = null;
    if (this.reading === member.id) this.reading = null;
  }

  /** Der nächste Gang, vom eigenen Platz oder gleich vom letzten Besuch aus. */
  #next(member, last) {
    // An jemanden, den es hier nicht gibt oder der keinen Platz hat, geht niemand.
    member.letters = member.letters.filter((letter) => this.#spot(letter));
    // Ein Besucher wohnt vor der Tür: Er darf auch von dort los und auf dem Weg hinaus noch einmal umkehren.
    if (!member.letters.length || !(member.home || member.visitor) || member.state === "rising") return;
    // Wer zuhört, bleibt dabei, auch wenn er laut Stand inzwischen woanders hingehört.
    if (this.#speaker(member)) return;
    const home = atSeat(member);
    const guests = this.#guests(member);
    if (home) member.round = 0;
    // Wer schon am Tisch steht, kommt zuerst dran; nach drei Besuchen hintereinander geht man dafür nach Hause.
    if (home ? guests.some(({ state }) => state === "here") : guests.length && member.round >= MOST) return;
    const ready = (letter) =>
      !this.#taken(this.#spot(letter), member) && !this.#waitsFor(letter.to, member) && !(home && guests.some(({ visit }) => visit.number < letter.number));
    const next = member.letters.find((letter) => letter.to === last && ready(letter)) ?? member.letters.find(ready);
    if (!next) return;
    member.letters = member.letters.filter((letter) => letter !== next);
    member.round += 1;
    member.visit = { ...next, spot: this.#spot(next), since: null, note: false };
  }

  /** Der Platz einer Person: wo sie laut Stand hingehört; ist sie nicht da, ihr Tisch. */
  #seat(id) {
    const person = this.#people.get(id);
    if (!person) return null;
    return away(person) ? person.tisch : (this.#members.get(id)?.goal?.place ?? null);
  }

  /** Wo jemand für diese Besorgung steht: neben dem Empfänger, vor dem Brett, vor der Tür oder, wo in der Kaffeeecke gerade Platz ist. */
  #spot = ({ to, pin, coffee, trash, spot }) => {
    if (trash) return OUTSIDE;
    if (coffee) return spot ?? COFFEE_PLACES.find((place) => !this.#taken(place, null)) ?? null;
    return pin ? BOARD_PLACE : (GUEST_PLACE.get(this.#seat(to)) ?? null);
  };

  #taken(spot, member) {
    if (spot === OUTSIDE) return false;
    return [...this.#members.values()].some((other) => other !== member && (other.visit?.spot === spot || (other.state !== "walking" && other.place === spot)));
  }

  /** Wer zu dieser Person unterwegs ist oder schon bei ihr steht. */
  #guests = ({ id }) => [...this.#members.values()].filter(({ visit }) => visit?.to === id);

  /** Wer gerade mit ihr spricht, notfalls quer durch den Raum mit allen zugleich. */
  #speaker = (member) => this.#guests(member).find(speaking) ?? this.#caller(member);

  #caller({ id }) {
    const you = this.#members.get(YOU);
    return you && speaking(you) && you.visit.also?.includes(id) ? you : null;
  }

  /** Ob `id`, vielleicht über andere, selbst auf diese Person wartet. Sonst stünden alle an leeren Tischen. */
  #waitsFor(id, member) {
    for (let next = this.#members.get(id)?.visit; next; next = this.#members.get(next.to)?.visit) if (next.to === member.id) return true;
    return false;
  }

  /** Ob es sich staut: Der Sprecher hat noch mehr vor, oder jemand will zu einem der beiden. */
  #pressed(member) {
    const both = [member.id, member.visit.to];
    return member.letters.length > 0 || [...this.#members.values()].some(({ id, visit, letters }) => id !== member.id && [visit, ...letters].some((letter) => both.includes(letter?.to)));
  }
}

const atSeat = (member) => Boolean(member?.goal) && !member.visit && member.state === "here" && member.place === member.goal.place;
