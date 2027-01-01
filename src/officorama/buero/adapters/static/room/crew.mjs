// Die Menschen im Raum: wer sitzt, geht, kommt und das Büro verlässt. Kennt weder Bildschirm noch Uhr:
// Die Zeit kommt in kleinen Schritten von außen. Der Stand bestimmt das Ziel, hier entsteht nur der Weg dorthin.
// Wer jemandem schreibt, macht vorher einen Gang zu ihm: Das regelt `errands.mjs`.

import { wallOf } from "../kanban.mjs";
import { notesOf } from "../knowledge.mjs";
import { latestOf, slipsSince } from "../observations.mjs";
import { Errands } from "./errands.mjs";
import { GUEST_PLACE, isGuestPlace } from "./floorplan.mjs";
import { goals } from "./goals.mjs";
import { farewell, helping } from "./helping.mjs";
import { Meeting } from "./meeting.mjs";
import { goneAfter, OUTSIDE, placeOf, pointAt, RISE, trackBetween, trackFrom } from "./paths.mjs";
import { FADE, poseOf, RESULT_DOWN } from "./motions.mjs";
import { dwell, fetchFrom, IN_HAND, isMopPlace, nextSpot, shine, STROKES, takesMop } from "./mopping.mjs";
import { decisionKey, Pinned } from "./pinned.mjs";

/** Eine Tätigkeit sieht man mindestens so lange, sonst flackert die Figur. */
export const SHORTEST = 0.3;
/** Erst wenn ein neues Ziel so lange gilt, steht jemand dafür auf. */
export const DECIDED = 0.6;
/** Aufräumen, bevor jemand nach Hause geht. */
export const PACKING = 1;
/** So lange dauert der Abschied: aufräumen, ein Ergebnis hinlegen oder nur den Laptop zuklappen. */
const PARTING = { packt: PACKING, bringt: 1.6, klappt_zu: 0.8 };
/** So lange liegt das Ergebnis eines Helfers auf dem Tisch, bevor es jemand wegräumt. */
export const RESULT_LIES = 20;
/** So nah kommen zwei einander im Gang nicht. */
export const APART = 0.42;

/** So lange ist jemand mit dem Müll vor der Tür. */
export const DUMPING = 1.2;

const DELAYS = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5];
const SIDES = [1, 0, -1];

export class Crew {
  now = 0;
  /** Wie weit die Tür offen steht, 0 bis 1. */
  door = 0;
  /** @type {Map<string, object>} */
  members = new Map();
  errands = new Errands(this.members, (id) => this.#invite(id));
  /** Was an den Tafeln hängt. */
  pinned = new Pinned();
  /** Das Meeting, solange es läuft. Es geht Gängen und dem Ziel aus dem Stand vor. */
  meeting = null;
  /** Die beschlossene Änderung als Zettel und wer ihn aufhängt: Er kommt erst nach dem Meeting ans Brett. */
  #decision = null;
  #goals = new Map();
  /** Der letzte Beitrag, den wir kennen; `null` ohne Board. */
  #slips = null;
  /** Helfer im Raum, siehe `helping.mjs`. Sie stehen neben dem Team: Kein Gang, kein Meeting und keine Zählung kennt sie. */
  #helpers = new Map();
  /** Je Tisch, für wen dort kein Hocker mehr frei war. */
  more = [];
  /** Ergebnisse, die Helfer hingelegt haben: Platz und Zeit. */
  #results = new Map();
  /** Stellen, an denen eben gewischt wurde, und wann das zu Ende war. */
  #wiped = new Map();
  #opened = false;

  /** Ein neuer Stand. Beim ersten Mal sind alle schon da, danach kommt herein, wer neu ist. */
  show(office, now) {
    const first = !this.#opened;
    this.#opened = true;
    this.#goals = goals(office, now, this.#goals);
    for (const [id, goal] of this.#goals) {
      const member = this.members.get(id);
      if (!member) this.members.set(id, first ? seated(id, goal, this.now) : outside(id, goal, this.now));
      else if (member.goal?.place !== goal.place) Object.assign(member, { goal, wanted: this.now });
      else member.goal = goal;
    }
    for (const [id, member] of this.members) {
      if (!this.#goals.has(id) && member.goal && !member.visitor && !member.helper) Object.assign(member, { goal: null, wanted: this.now });
    }
    for (const member of this.members.values()) if (member.goal) member.gear = member.goal.mops ? (member.gear ?? member.goal.seat) : null;
    this.#showHelpers(office, now, first);
    this.errands.show(office.personen, this.now, first);
    const hung = this.pinned.show(office.team ?? null, this.now, first, wallOf(office), notesOf(office));
    for (const { key, person } of hung) this.errands.hang(person, key);
    // Wer dafür schon ans Brett geht, geht nicht noch einmal.
    const slips = first ? [] : slipsSince(office.board, this.#slips);
    for (const { key, person } of slips) if (hung.every((each) => each.person !== person)) this.errands.drop(person, key);
    this.#slips = latestOf(office.board);
    this.meeting?.seat();
    this.pinned.step(this.now, this.#carried());
  }

  /** Helfer kommen und gehen wie alle anderen, nur ohne Rucksack und auf ihrem Hocker. */
  #showHelpers(office, now, first) {
    const helpers = [...this.members.values()].filter(({ helper }) => helper);
    const sitting = new Map(helpers.filter((member) => member.state !== "walking" && !outdoors(member)).map(({ id, place }) => [id, place]));
    const { goals: next, more } = helping(office, now, this.#helpers, sitting);
    this.#helpers = next;
    this.more = more;
    for (const [id, goal] of next) {
      const { helper, person } = goal;
      const member = this.members.get(id);
      if (!member) this.members.set(id, { ...(first ? seated(id, goal, this.now) : outside(id, goal, this.now)), helper, person });
      else Object.assign(member, member.goal?.place === goal.place ? {} : { wanted: this.now }, { goal, helper, person });
    }
    const known = new Map([...office.personen.flatMap(({ helfer }) => helfer ?? []), ...(office.gaeste ?? [])].map((helper) => [helper.id, helper]));
    for (const member of helpers) {
      if (next.has(member.id)) continue;
      // Fertig ist einer, der eben noch arbeitete. Steht er nicht mehr im Stand, weiß niemand, wie es ausging.
      member.helper = known.get(member.helper.id) ?? member.helper;
      if (member.goal) Object.assign(member, { goal: null, wanted: this.now });
    }
    // Wer nur auf seinen Helfer wartet, sieht ihm zu.
    for (const [id, goal] of this.#goals) goal.watches = goal.act === "denkt" && goal.place === goal.seat ? ([...next].find(([, { person }]) => person === id)?.[0] ?? null) : null;
  }

  /** Was gerade auf welchem Platz als Ergebnis liegt. */
  results() {
    for (const [place, since] of this.#results) if (this.now - since >= RESULT_LIES) this.#results.delete(place);
    return [...this.#results.keys()];
  }

  /**
   * Alle kommen an den Tisch. Läuft schon eines, beginnt es von vorn.
   * @param {object} review `rueckblick` aus dem Stand
   * @param {boolean} fresh ob es zum ersten Mal läuft: Dann hängt die Leitung die Änderung danach ans Brett
   */
  meet(review, fresh) {
    if (fresh && review.aenderung) {
      this.#decision = { key: decisionKey(review), person: review.beitraege.find(({ art }) => art === "aenderung")?.person ?? null };
      this.#handOver();
    }
    this.errands.rest(true);
    this.meeting = new Meeting(review, this.members);
    this.pinned.step(this.now, this.#carried());
  }

  /** Wer die Änderung aufhängt, hat sie als Gang vor sich. Ist die Person nicht da, hängt sie nach dem Meeting von selbst. */
  #handOver() {
    const { key, person } = this.#decision;
    if (person && !this.errands.carried(this.now).has(key)) this.errands.hang(person, key);
  }

  /** Alles gesagt oder übersprungen: Jeder geht dorthin, wo er laut Stand hingehört. */
  adjourn() {
    Object.assign(this, { meeting: null });
    this.#decision = null;
    this.errands.rest(false);
  }

  /** Was gerade gesagt wird, je Person, die spricht: am Besprechungstisch oder an einem anderen Tisch. */
  speeches = () => this.meeting?.speeches() ?? this.errands.speeches();

  /** Zettel, die noch nicht hängen. */
  #carried = () => new Set([...this.errands.carried(this.now), ...(this.#decision ? [this.#decision.key] : [])]);

  #act(member) {
    const { act, towards } = this.meeting?.act(member) ?? this.errands.act(member);
    const helper = act === "denkt" ? this.members.get(member.goal?.watches) : null;
    return helper?.goal && helper.state === "here" && !outdoors(helper) ? { act: "schaut_zu", towards: helper.place } : { act, towards };
  }

  /** Jemand, der nur etwas sagen will. Er gehört zu keinem Tisch und ist fort, sobald er alles gesagt hat. */
  #invite(id) {
    const visitor = { ...outside(id, { seat: OUTSIDE, place: OUTSIDE, act: "ruht" }, this.now), visitor: true };
    this.members.set(id, visitor);
    return visitor;
  }

  /** Alle stehen oder sitzen sofort dort, wo sie hingehören, im Meeting am Tisch. Wer nur zu Besuch ist, ist gleich wieder fort. */
  settle() {
    for (const [id, { goal, visitor, helper, person }] of this.members) {
      // Ohne Bewegung steht, wer wischen würde, mit dem Mopp an seinem Tisch.
      const place = this.meeting?.place(id) ?? (goal?.mops && takesMop(goal.place) ? GUEST_PLACE.get(goal.seat) : null);
      if (!goal || visitor) this.members.delete(id);
      else this.members.set(id, { ...(place === OUTSIDE ? outside(id, goal, this.now) : seated(id, goal, this.now, place)), helper, person });
    }
    this.#results.clear();
    this.#wiped.clear();
    this.errands.settle();
    this.pinned.settle();
    // Alle anderen Gänge sind damit erledigt, dieser steht noch bevor.
    if (this.#decision) this.#handOver();
    this.pinned.step(this.now, this.#carried());
    this.door = 0;
  }

  step(seconds) {
    this.now += seconds;
    this.meeting?.step(seconds, this.errands.reading);
    if (this.meeting?.over) this.adjourn();
    for (const member of [...this.members.values()]) this.#advance(member);
    this.pinned.step(this.now, this.#carried());
    const near = [...this.members.values()].some((member) => member.state === "walking" && this.now > member.starts - 0.2 && this.position(member)[1] < 0.9);
    this.door = Math.max(0, Math.min(1, this.door + (near ? 6 : -3) * seconds));
  }

  /** Wohin jemand jetzt will: zum Meeting, zu dem, dem er etwas sagt, an seinen Platz oder nach Hause. */
  #target(member) {
    const { goal, gear, state, target, visit } = member;
    const called = (goal && this.meeting?.place(member.id)) || visit?.spot;
    const to = called || (goal?.place ?? OUTSIDE);
    // Mit Mopp und Eimer geht sie erst zu Ende, bevor sie beides für etwas anderes abstellt.
    if (gear === IN_HAND) return state === "walking" && goal && !carriesTo(member, to) ? target : to;
    // Steht beides noch woanders, holt sie es zuerst, auch wenn sie nach Hause geht.
    return gear && !called && gear !== to && carriesTo(member, to) ? fetchFrom(gear) : to;
  }

  #advance(member) {
    const { now } = this;
    this.errands.step(member, now);
    if (member.state === "rising" && now >= member.starts) turn(member, now, { state: "walking" });
    if (member.state === "walking") {
      if (now >= member.starts + member.track.duration) this.#arrive(member);
      else if (now > member.starts && member.target !== this.#target(member)) this.#replan(member);
      return;
    }
    if (member.state === "rising") return;
    if (outdoors(member) && (member.visitor ? !member.visit && !member.letters.length : !member.goal)) {
      // Wieder fort, bevor die Tür aufging, oder ein Besucher, der alles gesagt hat.
      this.members.delete(member.id);
      return;
    }
    if (member.goal && (member.place === this.#target(member) || this.errands.held(member))) {
      const { act, towards } = this.#act(member);
      if (act === "wischt" && member.act === act && now - member.began >= dwell(member.place) && this.#moveOn(member)) return;
      if (now - member.since >= SHORTEST && (member.act !== act || member.towards !== towards)) this.#turnTo(member, act, towards);
      return;
    }
    if (member.goal) {
      // Für eine Nachricht steht man gleich auf und geht danach gleich zurück, an einen anderen Platz erst, wenn es dabei bleibt.
      const decided = member.visit || isGuestPlace(member.place) || now - member.wanted >= DECIDED;
      if (!decided || now - member.since < SHORTEST) return;
      // Vor dem Kaffee kommen die Papiere der letzten Karte weg.
      if (!member.visit?.coffee || placeOf(member.place).pose !== "sit") this.#leave(member);
      else if (member.act !== "packt") turn(member, now, { act: "packt", began: now, towards: null });
      else if (now - member.began >= PACKING) this.#leave(member);
    } else if (PARTING[member.act]) {
      if (member.act === "bringt" && now - member.began >= RESULT_DOWN) this.#results.set(member.place, now);
      if (now - member.began >= PARTING[member.act]) this.#leave(member);
    } else if (placeOf(member.place).pose === "sit") turn(member, now, { act: member.helper ? farewell(member.helper, member.place) : "packt", began: now, towards: null });
    else this.#leave(member);
  }

  /** Beim Putzen ein Stück weiter, außer jemand kommt gerade zu ihr. Das neue Ziel steht im selben Eintrag, den auch `goals.mjs` als voriges bekommt. */
  #moveOn(member) {
    if (!isMopPlace(member.place) || this.errands.awaited(member)) return false;
    const others = [...this.members.values()].filter((other) => other !== member && other.goal?.mops).map(({ goal }) => goal.place);
    member.goal.place = nextSpot(member.place, others);
    member.wanted = this.now - DECIDED;
    return true;
  }

  /** Wo der Boden noch glänzt, und wie stark: Platz und Stufe. */
  wiped() {
    const found = new Map();
    for (const [place, since] of this.#wiped) {
      const level = shine(this.now - since);
      if (level) found.set(place, level);
      else this.#wiped.delete(place);
    }
    for (const { act, state, place, began } of this.members.values()) {
      if (act === "wischt" && state === "here" && isMopPlace(place) && this.now - began >= STROKES / 3) found.set(place, shine(0));
    }
    return found;
  }

  /** Eine andere Tätigkeit am selben Ort. Wer nur kurz zugehört hat, macht dort weiter, wo er war. */
  #turnTo(member, act, towards) {
    const { now } = this;
    const { paused } = member;
    const change = { act, towards, began: paused?.act === act ? paused.began : now, paused: null };
    if (act === "hoert_zu") change.paused = { act: member.act, began: member.began };
    turn(member, now, change);
  }

  /** Steht auf und geht los, sobald der Gang frei ist. */
  #leave(member) {
    if (this.now < member.waits) return;
    const up = outdoors(member) ? 0 : RISE;
    const to = this.#target(member);
    const ambles = member.gear === IN_HAND && isMopPlace(member.place) && isMopPlace(to);
    const { track, delay } = this.#free(member, DELAYS, up, (side) => trackBetween(member.place, to, side, ambles));
    if (delay > 0) {
      // Bis der Gang frei ist, tut man weiter, was man tat.
      member.waits = this.now + delay;
      return;
    }
    if (member.act === "wischt" && isMopPlace(member.place)) this.#wiped.set(member.place, this.now);
    const sack = to === OUTSIDE && Boolean(member.visit?.trash);
    const bag = carriesBag(member) && (outdoors(member) ? !member.home : to === OUTSIDE && !sack);
    turn(member, this.now, { state: up ? "rising" : "walking", track, starts: this.now + up, target: to, bag, sack, gear: gearFor(member, to), home: member.home && (to !== OUTSIDE || sack) });
  }

  #replan(member) {
    const to = this.#target(member);
    const gone = goneAfter(member.track, this.now - member.starts);
    const { track } = this.#free(member, [0], 0, (side) => trackFrom(member.track, gone, to, side));
    const sack = to === OUTSIDE && Boolean(member.visit?.trash);
    turn(member, this.now, { track, starts: this.now, target: to, bag: member.bag || (carriesBag(member) && to === OUTSIDE && !sack), sack, home: member.home && (to !== OUTSIDE || sack) });
  }

  /** Die erste Bahn, auf der man niemandem zu nahe kommt; gibt es keine, die mit dem meisten Abstand. */
  #free(member, delays, up, trackOn) {
    const others = [...this.members.values()].filter((other) => other !== member && other.track);
    const tracks = SIDES.map(trackOn);
    let best = null;
    for (const delay of delays) {
      for (const track of tracks) {
        const starts = this.now + up + delay;
        const space = others.reduce((least, other) => Math.min(least, room(track, starts, other)), Infinity);
        if (space >= APART) return { track, delay };
        if (!best || space > best.space) best = { track, delay: 0, space };
      }
    }
    return best;
  }

  #arrive(member) {
    if (member.target === OUTSIDE && member.goal && member.sack) {
      // Der Müll ist draußen, und sie kommt gleich zurück.
      turn(member, this.now, { state: "here", place: OUTSIDE, act: "ruht", towards: null, began: this.now, track: null, sack: false, visit: null, waits: this.now + DUMPING });
      return;
    }
    if (member.target === OUTSIDE) {
      // Wer in der Tür zurückgerufen wird, kommt gleich wieder herein.
      if (member.visitor) Object.assign(member, outside(member.id, member.goal, this.now), { letters: member.letters });
      else if (member.goal) this.members.set(member.id, { ...outside(member.id, member.goal, this.now), helper: member.helper, person: member.person });
      else this.members.delete(member.id);
      return;
    }
    const { goal, target: place } = member;
    const { act, towards } = goal ? this.#act(member) : { act: "ruht", towards: null };
    turn(member, this.now, { state: "here", place, act, towards, began: this.now, track: null, bag: false, sack: false, gear: arrivedWith(member, place), home: true });
  }

  position(member) {
    return positionAt(member, this.now);
  }

  /** Wie viele da sind, aber keinen Platz mehr gefunden haben. */
  homeless(people) {
    return people.filter(({ id, zustand }) => zustand !== "weg" && !this.#goals.has(id)).length;
  }

  /** Alle, die man sehen kann: Wer noch vor der Tür wartet, gehört nicht dazu. */
  visible() {
    return [...this.members.values()].filter((member) => !outdoors(member));
  }

  pose(member) {
    return poseOf(member, this.now);
  }
}

/** Wer hier arbeitet, kommt und geht mit Rucksack; ein Helfer bringt nur den Zettel mit seinem Auftrag mit. */
const carriesBag = ({ visitor, helper }) => !visitor && !helper;
/** Ob sie Mopp und Eimer dorthin mitnimmt: zum Wischen, an ihren Tisch und nach Hause. */
const carriesTo = ({ goal }, to) => !goal || takesMop(to) || to === goal.seat;

/** Wo Mopp und Eimer sind, wenn sie losgeht: Was neben ihr steht, nimmt sie mit oder stellt es dort ab. */
function gearFor(member, to) {
  const { gear, place, goal } = member;
  if (!gear) return null;
  if (gear !== IN_HAND) return gear === place && carriesTo(member, to) ? IN_HAND : gear;
  return carriesTo(member, to) || (goal && place === OUTSIDE) ? gear : place;
}

/** Und wenn sie ankommt: Am Tisch stellt sie es ab, wo es stand, nimmt sie es wieder. */
function arrivedWith({ gear, goal, visit }, place) {
  if (gear === IN_HAND) return goal && place === goal.seat ? place : gear;
  return gear && !visit && fetchFrom(gear) === place ? IN_HAND : gear;
}

const outdoors = ({ place, state }) => place === OUTSIDE && state === "here";

/** Jemand, der schon an seinem Platz ist. */
const seated = (id, goal, now, stool = null) => ({
  id, goal, wanted: now, waits: 0, state: "here", place: stool ?? goal.place, act: goal.act, towards: null, paused: null, began: now, since: now, fade: 0, track: null, before: null, bag: false, home: true,
  letters: [], visit: null, round: 0, helper: null, person: null, sack: false,
  gear: goal.mops ? (takesMop(goal.place) && (!stool || stool === GUEST_PLACE.get(goal.seat)) ? IN_HAND : goal.seat) : null,
});
/** Jemand, der gleich zur Tür hereinkommt. */
const outside = (id, goal, now) => ({ ...seated(id, goal, now), place: OUTSIDE, act: "ruht", home: false, gear: goal.mops ? IN_HAND : null, wanted: now - DECIDED, since: now - SHORTEST });

/** Wechselt, was eine Person tut, und merkt sich die Haltung davor, damit der Körper nicht springt. */
function turn(member, now, change) {
  const before = outdoors(member) ? null : poseOf(member, now);
  const fade = { rising: RISE, walking: 0.12, here: RISE }[change.state] ?? FADE;
  Object.assign(member, change, { before, fade, since: now });
}

function positionAt(member, time) {
  if (!member.track) return placeOf(member.place).at;
  return pointAt(member.track, goneAfter(member.track, time - member.starts));
}

/** Kleinster Abstand zweier Bahnen, solange beide unterwegs sind. */
function room(track, starts, other) {
  let least = Infinity;
  const until = Math.min(starts + track.duration, other.starts + other.track.duration);
  for (let time = starts; time <= until; time += 0.08) {
    const [a, b] = [pointAt(track, goneAfter(track, time - starts)), positionAt(other, time)];
    least = Math.min(least, Math.hypot(a[0] - b[0], a[1] - b[1]));
  }
  return least;
}
