// Das Büro auf der Seite: Canvas für den Raum, darüber HTML für alles, was man lesen soll.

import { button, create, keyed, newsMark, say, write } from "../dom.mjs";
import { spoken } from "../inquiry.mjs";
import { unusual } from "../models.mjs";
import { eveningSign } from "../evening.mjs";
import { freshSign } from "../fresh.mjs";
import { reliefSign } from "../relief.mjs";
import { helperLine, helperName } from "../helpers.mjs";
import { condition } from "../sentences.mjs";
import { standstill } from "../steering.mjs";
import { vacancies } from "../starting.mjs";
import { countOfQuestions } from "../team.mjs";
import { language, text } from "../texts.mjs";
import { helperLook, look } from "./colours.mjs";
import { YOU } from "./errands.mjs";
import { FRAMES, TURNTABLE } from "./floorplan.mjs";
import { helperOf } from "./helping.mjs";
import { outline, spread, TIP } from "./labels.mjs";
import { boardAt, boardCentre, deskAt, hanging, onJar, onSlipBox, personAt, SHELF_FACE, shelfAt } from "./pointing.mjs";
import { cleaners } from "./mopping.mjs";
import { Room } from "./room.mjs";
import { HELPER_SIZE } from "./motions.mjs";
import { anchor, beside, besideBoards, faceUnder } from "./scene.mjs";
import { wallSigns } from "./signs.mjs";
import { hang } from "./wall.mjs";

/** Unter dem Raum steht das letzte Ereignis. */
const MARGIN = { top: 8, right: 12, bottom: 34, left: 12 };
/** Bis zu so vielen Personen ist Platz für breite Schilder, die nichts abkürzen. */
const FEW = 3;

/** Sagt das Meeting noch dasselbe? Dann bleibt die Leiste, wie sie ist. */
const sameStatus = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/**
 * @param {HTMLElement} stage leeres Element, das den Platz für den Raum vorgibt
 * @param {object} actions
 * @param {(person: string) => void} actions.pick jemand wurde angeklickt, am Schild oder an der Figur
 * @param {(helper: string) => void} actions.pickHelper ein Helfer wurde angeklickt
 * @param {(board: "tasks" | "board" | "rules" | "git" | "ideas") => void} actions.open eine Tafel oder das Glas mit den Ideen wurde angeklickt
 * @param {(role: string) => void} actions.start ein leerer Tisch wurde angeklickt; `role` liegt dort nahe
 * @param {(status: ReturnType<import("./meeting.mjs").Meeting["status"]> | null, review: object | null) => void} actions.meeting wie weit
 *   das Meeting ist; `null`, wenn keines läuft, mit seinem Rückblick, wenn es gerade zu Ende ging
 * @param {(entry: string | null) => void} actions.browse das Regal wurde angeklickt oder eines der Bilder darauf
 * @param {() => void} actions.listen der Plattenspieler wurde angeklickt
 * @param {HTMLElement} actions.middle was manchmal mitten vor dem Raum steht; ihm weichen die Schilder aus
 */
export function officeView(stage, { pick, pickHelper, open, start, browse, listen, meeting, middle }) {
  const canvas = create("canvas");
  canvas.setAttribute("aria-hidden", "true");
  const signs = wallSigns(open);
  const path = create("p", "", "path");
  const missing = create("div", "", "folder-missing");
  missing.append(say(create("p"), { text: "office.folder_gone" }), path, say(create("p"), { text: "office.folder_back" }));
  const people = create("ul", "", "people");
  const vacant = say(create("ul", "", "people vacant"), { label: "office.empty_desks" });
  const helping = say(create("ul", "", "people aides"), { label: "aide.in_room" });
  const guests = create("p", "", "guests");
  const you = visitor((reading) => read(reading));
  /** Regal und Bilder für Tastatur und Vorleseprogramme. Die Maus trifft das Bild dahinter, sonst käme niemand mehr an Leute, die davor sitzen. */
  const shelf = button("", "on-shelf", () => browse(null));
  const frames = FRAMES.map((_, index) => button("", "on-shelf", () => browse(media.newest[index].id)));
  const player = button("", "on-shelf", listen);
  /** Alles davon, worauf die Maus zeigen kann. */
  const parts = [shelf, ...frames, player];
  /** Was im Regal steht, aus `Shelves`; `null`, solange es leer ist. */
  let media = null;
  stage.replaceChildren(canvas, ...signs.nodes, ...parts, vacant, helping, people, you.row.parentNode, guests, missing);
  const room = new Room(canvas);

  /** Was `middle` gerade verdeckt. */
  let blocked = [];
  let words = "";
  let theme = "light";
  let moving = true;
  /** Ob eine andere Ansicht darüber liegt. Dann steht das Zeichnen, und danach sind alle gleich dort, wo sie hingehören. */
  let covered = false;
  let pending = 0;
  /** Größe, Platz und Raum der Schilder; `null`, wenn neu zu messen ist. */
  let layout = null;
  let tags = [];
  /** Die leeren Tische, jeder mit seinem Knopf. */
  let places = [];
  /** Die Helfer im Raum und, wo es zu viele sind, je Tisch ein „+2“. */
  let aides = [];
  let crowds = [];
  /** Wovon die Schilder der Helfer zuletzt handelten. */
  let helperWords = "";
  let selected = null;
  /** Das letzte Bild, um zu wissen, auf wen die Maus zeigt. */
  let seen = null;
  /** Büros, deren Meeting noch niemand gesehen hat: Es beginnt, sobald der Nutzer hinsieht. */
  const unseen = new Set();
  /** `zeit` aus dem letzten Stand. */
  let stateTime = "";
  /** Was die Leiste zum Meeting zuletzt gezeigt hat, und sein Rückblick. */
  let status = null;
  let review = null;

  /** Worauf die Maus zeigt. Wer vor einer Tafel oder einem Tisch steht, geht vor. */
  const pointed = ({ offsetX, offsetY }) => {
    if (!seen) return {};
    const at = [offsetX, offsetY];
    const person = personAt(seen.view, seen.people.filter(({ member }) => !member.visitor), at);
    if (person) return { person };
    const board = hanging(room.office, boardAt(seen.view, at));
    if (board) return { board };
    if (room.office?.board?.neue_ideen && onJar(seen.view, at)) return { board: "ideas" };
    if (room.office?.board && onSlipBox(seen.view, at)) return { board: "board" };
    const desk = deskAt(seen.view, at);
    const place = places.find((each) => each.desk === desk && !each.row.hidden);
    if (place || !media) return { place };
    const part = shelfAt(seen.view, at, media.newest.length, media.sounds !== "");
    return { part: { shelf, turntable: player }[part] ?? frames[part] };
  };
  /** Zeigt die Maus auf einen leeren Tisch, sieht man an seinem Knopf, dass man ihn anklicken kann. */
  const point = ({ person, board, place, part } = {}) => {
    canvas.style.cursor = person || board || place || part ? "pointer" : "";
    canvas.title = part?.title ?? "";
    for (const each of parts) each.classList.toggle("pointed", each === part);
    signs.point(board ?? null);
    for (const each of places) each.row.firstChild.classList.toggle("pointed", each === place);
  };
  const pickAny = (id) => (helperOf(id) === null ? pick(id) : pickHelper(helperOf(id)));
  canvas.addEventListener("click", (event) => {
    const { person, board, place, part } = pointed(event);
    if (person) pickAny(person);
    else if (board) open(board);
    else if (place) start(place.role);
    else part?.click();
  });
  canvas.addEventListener("pointermove", (event) => point(pointed(event)));
  canvas.addEventListener("pointerleave", () => point());

  /** Solange die Maus auf einer Sprechblase steht, bleibt sie; `null`, wenn sie wieder weg ist. */
  const read = (id) => {
    room.crew.errands.reading = id;
  };

  function mark() {
    for (const { row, person } of [...tags, ...aides]) row.firstChild.setAttribute("aria-pressed", String(person.id === selected));
  }

  /** Ein Helfer bleibt beschriftet, bis er zur Tür hinaus ist; das weiß nur der Raum, nicht der Stand. */
  function name(now) {
    const here = room.crew.visible().filter(({ helper }) => helper);
    const { more } = room.crew;
    const next = JSON.stringify([language(), now.slice(0, 16), here.map(({ id, helper, person }) => [id, helper, person]), more]);
    if (next === helperWords) return;
    helperWords = next;
    const known = new Map([...aides, ...crowds].map((tag) => [tag.person.id, tag.aside]));
    const signs = [
      ...here.map(({ id, helper, person }) => ({ id, helper, owner: room.office.personen.find((each) => each.id === person) ?? null })),
      ...more.map(({ table, person, helpers }) => ({ id: `mehr:${table}`, table, person, helpers })),
    ];
    // Das Schild sucht beim Klick selbst nach, für wen es gerade steht.
    const press = (id) => {
      const sign = crowds.find((each) => each.person.id === id)?.sign;
      if (!sign) pickAny(id);
      else if (sign.person) pick(sign.person);
      else pickHelper(sign.helpers[0].id);
    };
    keyed(helping, signs, ({ id }) => {
      const row = create("li");
      row.append(button("", "tag aide", () => press(id)));
      return row;
    }, (row, { helper, owner, helpers }) => {
      const words = helper ? helperName(helper) : `+${helpers.length}`;
      write(row.firstChild, words);
      row.firstChild.title = helper ? helperLine(helper, now) : [text("aide.more", { count: helpers.length }), ...helpers.map((each) => helperLine(each, now))].join("\n");
      if (helper) {
        row.dataset.helper = helper.id;
        row.style.setProperty("--role", helperLook(helper, owner).desk);
      } else row.firstChild.setAttribute("aria-label", text("aide.more", { count: helpers.length }));
      row.classList.toggle("crowd", !helper);
    });
    const tagged = signs.map((sign, index) => ({ aside: known.get(sign.id) ?? null, sign, person: { id: sign.id, tisch: null }, row: helping.children[index] }));
    aides = tagged.filter(({ sign }) => sign.helper);
    crowds = tagged.filter(({ sign }) => !sign.helper);
    mark();
    for (const tag of tagged) {
      tag.row.hidden = false;
      Object.assign(tag, sizeOf(tag.row));
    }
  }

  function settle(vacancies) {
    const known = new Map(places.map((place) => [place.desk, place]));
    keyed(vacant, vacancies, () => {
      const row = create("li");
      row.append(button("", "vacancy", () => start(places.find((place) => place.row === row).role)));
      return row;
    }, (row, { title }) => {
      row.firstChild.title = title;
      row.firstChild.setAttribute("aria-label", title);
    });
    places = vacancies.map(({ id, desk, role }, index) => ({ aside: known.get(desk)?.aside ?? null, desk, role, person: { id, tisch: desk }, row: vacant.children[index] }));
  }

  /** Wer gerade spricht oder den Nutzer etwas fragt, hat eine Blase über seinem Schild. Neu gemessen wird nur, wer damit anfängt oder aufhört. */
  function speak() {
    const said = room.crew.speeches();
    for (const tag of [...tags, you]) {
      const asked = said.has(tag.person.id) || room.crew.meeting ? "" : spoken(tag.person);
      const words = said.get(tag.person.id) ?? asked;
      if (tag.said === words) continue;
      tag.said = words;
      const [, bubble] = tag.row.children;
      Object.assign(bubble, { title: words, hidden: !words });
      // Eine Frage steht länger als ein Zuruf. Darum weichen ihr die anderen, und die Person bleibt zu sehen.
      tag.firm = asked !== "";
      bubble.classList.toggle("asks", tag.firm);
      bubble.classList.toggle("long", room.crew.meeting !== null);
      bubble.firstChild.textContent = words;
      tag.row.hidden = false;
      const before = tag.height;
      Object.assign(tag, sizeOf(tag.row));
      // Die Blase wächst nach oben, das Schild bleibt dabei, wo es ist.
      if (tag.aside && before) tag.aside[1] -= tag.height - before;
    }
  }

  function tellMeeting() {
    const next = room.crew.meeting?.status() ?? null;
    if (sameStatus(status, next)) return;
    const before = status;
    status = next;
    if (Boolean(before) !== Boolean(next)) {
      people.classList.toggle("meeting", next !== null);
      for (const { row, person } of tags) describe(row, person, next !== null, room.office);
      layout = null;
    }
    meeting(next, before && !next ? review : null);
  }

  /** @param {boolean} fresh ob es zum ersten Mal läuft */
  function meet(fresh) {
    review = room.office?.team?.rueckblick ?? null;
    if (!moving || !review?.beitraege.length) return;
    room.crew.meet(review, fresh);
    later();
  }

  /** Ein Bild. Solange sich etwas bewegen darf, folgt das nächste; ist die Seite verdeckt, ruht der Browser hier. */
  function render(time) {
    pending = 0;
    if (covered) return;
    const [width, height] = [stage.clientWidth, stage.clientHeight];
    if (!room.office || !width || !height) return room.rest();
    const { scene, passed, jump, resized } = room.draw(time, { size: [width, height], margin: MARGIN, theme, moving });
    seen = scene;
    tellMeeting();
    const fresh = resized || layout === null;
    speak();
    name(stateTime);
    if (fresh) measure(scene.view);
    follow(scene, { width, height }, fresh || jump ? 1 : 1 - Math.exp(-passed * 9));
    if (moving) later();
  }

  /** Alles, was nur bei neuem Text oder neuer Größe nötig ist: Der Browser muss dafür die Seite neu ordnen. */
  function measure(view) {
    stage.style.setProperty("--scale", view.scale);
    signs.measure(view);
    hang(shelf, view, SHELF_FACE);
    frames.forEach((frame, index) => hang(frame, view, FRAMES[index]));
    hang(player, view, TURNTABLE);
    people.classList.toggle("tight", tags.length > FEW);
    for (const tag of [...tags, ...places, ...aides, ...crowds, you]) {
      tag.row.hidden = false;
      Object.assign(tag, sizeOf(tag.row));
    }
    const { offsetLeft: x, offsetTop: y, offsetWidth: width, offsetHeight: height } = middle;
    blocked = middle.hidden ? [] : [{ left: x - width / 2, top: y - height / 2, width, height }];
    layout = view;
  }

  /**
   * Am Besprechungstisch sitzen alle eng, und die Schilder lägen über den Gesichtern. Sobald jemand spricht, bleiben nur sein
   * Schild und die, auf die es ankommt: wer auf den Nutzer wartet, wessen Karte offen ist und worauf der Fokus steht.
   */
  const named = ({ row, person }) =>
    !status?.turn || person.id === status.person || person.zustand === "wartet_auf_dich" || person.id === selected || person.id === YOU || row.contains(document.activeElement);

  /** Setzt jedes Schild über seine Person. `share` 1 heißt sofort, weniger lässt es nachgleiten. */
  function follow({ view, people: present }, field, share) {
    const shown = [];
    // Wo ein Gast sitzt, rückt das „+“ neben den Tisch: Der Tisch bleibt für den Nutzer frei, und der Gast weicht, sobald jemand ihn bekommt.
    const hosting = new Set(present.filter(({ member }) => member.helper).map(({ member }) => member.goal?.place ?? member.place));
    const where = (tag) => {
      if (crowds.includes(tag)) return beside(view, tag.sign.table);
      if (places.includes(tag) && hosting.has(tag.desk)) return beside(view, tag.desk);
      return places.includes(tag) || aides.includes(tag) || named(tag) ? anchor(view, present, tag.person) : null;
    };
    for (const tag of [...tags, ...places, ...aides, ...crowds, you]) {
      const point = where(tag);
      if (tag.row.hidden !== !point) tag.row.hidden = !point;
      if (point) {
        const [sign, bubble] = tag.sizes;
        const shift = tag.firm ? Math.round(besideBoards(view, point, bubble, sign.height + TIP)) : 0;
        if (tag.firm && tag.shift !== shift) tag.row.style.setProperty("--shift", `${(tag.shift = shift)}px`);
        shown.push({ tag, head: point.head, firm: tag.firm, ...outline(tag.sizes, point, shift) });
      } else tag.aside = null;
      // Links oder rechts vom anderen oder genau darüber: Danach richten sich Blase und Spitze.
      const towards = point?.side ? (point.side < 0 ? "left" : "right") : "middle";
      if (tag.towards !== towards) tag.row.dataset.side = tag.towards = towards;
    }
    const faces = shown.filter(({ firm, tag }) => firm || aides.includes(tag)).map(({ head, tag }) => faceUnder(view, head, aides.includes(tag) ? HELPER_SIZE : 1));
    spread(shown, field, [...faces, ...blocked]).forEach(({ left, top }, index) => {
      const { tag, head, indent } = shown[index];
      // Nur das Ausweichen gleitet, dem Kopf folgt das Schild sofort.
      const aside = [left + indent - head[0], top - head[1]];
      tag.aside = tag.aside ? tag.aside.map((value, i) => value + (aside[i] - value) * share) : aside;
      const place = head.map((value, i) => `${Math.round(value + tag.aside[i])}px`).join(" ");
      if (tag.place !== place) tag.row.style.translate = tag.place = place;
    });
  }

  const later = () => {
    pending ||= requestAnimationFrame(render);
  };

  new ResizeObserver(([entry]) => {
    const [box] = entry.devicePixelContentBoxSize ?? [];
    room.pixels = box ? [box.inlineSize, box.blockSize] : null;
    layout = null;
    later();
  }).observe(canvas, { box: "device-pixel-content-box" });
  document.fonts.addEventListener("loadingdone", () => {
    layout = null;
    later();
  });

  return {
    /** @param {object} state ein Büro aus dem Stand @param {string} now `zeit` aus dem Stand @param {Set<string>} unread wessen Antwort der Nutzer noch nicht kennt */
    show(state, now, unread) {
      // Wer in ein anderes Büro geht, sieht hier kein Ende.
      if (room.office?.id !== state.id) review = null;
      room.show(state, now);
      stateTime = now;
      const free = vacancies(state);
      const wall = [state.id, state.name, state.gefunden, state.team === null, !state.board, state.board?.neue_ideen, state.board?.regeln_offen, state.git?.offen, countOfQuestions(state), state.godot, state.godot_schlange, free];
      const next = JSON.stringify([language(), ...wall, state.personen.map((one) => [one.id, one.name, one.tisch, one.rolle, one.zustand, one.satz, standstill(one), one.rueckfrage?.id, unusual(one), unread.has(one.id), reliefSign(one), freshSign(one), eveningSign(one)]), cleaners(state).map(({ id }) => id)]);
      if (next !== words) {
        words = next;
        signs.show(state);
        stage.classList.toggle("unlit", !state.gefunden);
        missing.hidden = state.gefunden;
        path.textContent = state.ordner;
        const known = new Map(tags.map((tag) => [tag.person.id, tag]));
        keyed(people, state.personen, ({ id }) => tagOf(id, pick, read), (row, person) => {
          describe(row, person, status !== null, state);
          row.firstChild.lastChild.hidden = !unread.has(person.id);
        });
        tags = state.personen.map((person, index) => {
          const { aside = null, said = "", firm = false } = known.get(person.id) ?? {};
          return { aside, said, firm, person, row: people.children[index] };
        });
        mark();
        settle(free);
        layout = null;
      }
      if (unseen.delete(state.id)) meet(true);
      const standing = room.crew.homeless(state.personen);
      guests.textContent = standing ? text("office.guests", { count: standing }) : "";
      later();
    },
    /** Niemand sieht mehr hin: Es wird nicht mehr gezeichnet. */
    leave() {
      review = null;
      if (room.office) room.leave();
      tellMeeting();
    },
    /** Ein Ereignis aus dem Strom. Wer jemandem im selben Büro schreibt, geht hin. */
    tell(event) {
      const here = event.buero === room.office?.id;
      if (event.art === "meeting_beginnt") {
        if (here) meet(true);
        else unseen.add(event.buero);
      }
      if (event.art !== "nachricht" || !here) return;
      room.crew.errands.send(event);
      later();
    },
    /** Das letzte Meeting noch einmal, von vorn. */
    replay: () => meet(false),
    pause(on) {
      if (room.crew.meeting) room.crew.meeting.paused = on;
      later();
    },
    skip() {
      room.crew.adjourn();
      later();
    },
    /** Hebt das Schild der Person hervor, deren Karte offen ist; `null` für niemanden. */
    select(id) {
      selected = id;
      mark();
    },
    /** Der Fokus geht auf das Schild des Ersten von `ids`, der eines hat. */
    focus(...ids) {
      const signs = new Map([...tags, ...aides].map(({ person, row }) => [person.id, row.firstChild]));
      signs.get(ids.find((id) => signs.has(id)))?.focus({ preventScroll: true });
    },
    /** Wo eine Tafel auf dem Bild hängt: Von dort wächst ihre große Ansicht. */
    centreOf: (board) => seen && boardCentre(seen.view, board),
    /** @param {import("../media.mjs").Shelf | null} next was im Regal steht; `null`: Es ist nur ein Regal */
    fill(next) {
      const pictures = next?.newest.map(({ picture }) => picture) ?? [];
      const label = (node, words) => {
        node.hidden = !words;
        if (node.title === words) return;
        node.title = words;
        node.setAttribute("aria-label", words);
      };
      label(shelf, next?.title ?? "");
      frames.forEach((frame, index) => label(frame, next?.newest[index]?.title ?? ""));
      label(player, next?.sounds ?? "");
      media = next;
      const sounds = Boolean(next?.sounds);
      if (sounds === room.sounds && pictures.length === room.pictures.length && pictures.every((each, index) => each === room.pictures[index])) return;
      Object.assign(room, { pictures, sounds });
      later();
    },
    /** `middle` ist jetzt da, weg oder anders beschriftet. */
    makeRoom() {
      layout = null;
      later();
    },
    setTheme(name) {
      theme = name;
      later();
    },
    setCovered(on) {
      covered = on;
      later();
    },
    /** Aus heißt: Alle sind sofort am Ziel und halten still. */
    setMoving(on) {
      moving = on;
      later();
    },
  };
}

/** Wie groß das Schild ist und, wenn jemand spricht, seine Blase. */
function sizeOf(row) {
  const sizes = [...row.children].filter((child) => !child.hidden).map(({ offsetWidth: width, offsetHeight: height }) => ({ width, height }));
  return { sizes, height: row.offsetHeight };
}

function tagOf(id, pick, read) {
  const row = create("li");
  row.dataset.person = id;
  const tag = button("", "tag", () => pick(id));
  tag.append(create("strong"), create("span"), create("span", "", "model"), newsMark());
  const bubble = bubbleOf(id, read);
  // Mit der Tastatur geht es über das Schild darunter.
  bubble.addEventListener("click", () => bubble.classList.contains("asks") && pick(id));
  row.append(tag, bubble);
  return row;
}

function bubbleOf(id, read) {
  const bubble = create("p", "", "speech");
  bubble.append(create("span"));
  bubble.hidden = true;
  // Nur wer die Maus bewegt, liest: Eine Blase, die unter dem ruhenden Zeiger aufgeht, hielte sonst das Meeting an.
  bubble.addEventListener("pointermove", () => read(id));
  bubble.addEventListener("pointerleave", () => read(null));
  return bubble;
}

/** Das Schild des Nutzers, solange er im Raum ist. Es ist kein Knopf: Zu ihm gibt es keine Karte. */
function visitor(read) {
  const row = create("li");
  const tag = create("p", "", "tag");
  tag.append(say(create("strong"), { text: "person.you" }));
  row.append(tag, bubbleOf(YOU, read));
  row.hidden = true;
  create("ul", "", "people you").append(row);
  return { row, person: { id: YOU, tisch: null }, aside: null, said: "" };
}

/** @param {boolean} meeting am Besprechungstisch steht statt der Arbeit die Rolle auf dem Schild, wie in der Leiste */
/** Was man im Raum sieht, wenn jemand putzt, für alle, die es sich vorlesen lassen. */
const CLEANING = { arbeitet: "cleaning.wipes", frei: "cleaning.rests", hold: "cleaning.stands", wartet_auf_dich: "cleaning.waits" };

function describe(row, person, meeting, office) {
  const [tag] = row.children;
  row.className = { wartet_auf_dich: "waiting", weg: "away" }[person.zustand] ?? "";
  const model = unusual(person);
  const cleaning = cleaners(office).includes(person) && CLEANING[person.zustand];
  const still = standstill(person) ? text("person.stands_still") : "";
  tag.title = [person.name, still || condition(person), person.satz, cleaning && text(cleaning), model].filter(Boolean).join("\n");
  row.style.setProperty("--role", look(person).desk);
  write(tag.children[0], person.name);
  const work = still || eveningSign(person) || (person.zustand === "arbeitet" && person.satz ? person.satz : reliefSign(person) || freshSign(person) || condition(person));
  const role = person.rolle && person.rolle !== person.name ? person.rolle : "";
  const byRole = meeting && person.zustand !== "wartet_auf_dich";
  write(tag.children[1], byRole ? role : work);
  write(tag.children[2], byRole ? "" : model);
  tag.children[2].hidden = byRole || !model;
}
