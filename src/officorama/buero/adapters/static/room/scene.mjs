// Setzt das Bild zusammen: der ruhende Hintergrund, dann alle Dinge von hinten nach vorn, Menschen an ihrem Platz dazwischen.
// Gezeichnet wird hier nichts: `paint.mjs` entscheidet, was davon neu auf den Canvas muss.

import { pinnedThings, ruleMarks, slipBox } from "./boards.mjs";
import { deskColour, FREE_DESK, MOODS } from "./colours.mjs";
import { liesOnTable, onTable, person } from "./figure.mjs";
import { pail, parked } from "./gear.mjs";
import { DESKS, DOOR, FRAMES, FURNITURE, GUEST_PLACE, HELPER_SEATS, isHelperSeat, MEETING_SEATS, PENDANTS, ROOM, TURNTABLE } from "./floorplan.mjs";
import { deskShadows, framed, furnish, helperStool, pendant, resultSheet, sofa, stool, turntable, workplace } from "./furniture.mjs";
import { tableOf } from "./helping.mjs";
import { IN_HAND, MOPPING, pailAt } from "./mopping.mjs";
import { SITTING } from "./motions.mjs";
import { placeOf } from "./paths.mjs";
import { circle, rounded } from "./pen.mjs";
import { boardsUnder } from "./pointing.mjs";
import { backToFront, fit, nearness, project, shrunk } from "./projection.mjs";
import { doorway, drawShell } from "./shell.mjs";
import { papers } from "../spending.mjs";

const LAMP = [255, 236, 208];
const REACH = 2.4;
const DESK_EMPTY = 1.0;
/** Vom Hüftgelenk bis über den Scheitel. */
const ABOVE_HIP = 1.05;
/** So hell ist ein Mensch auch im Dunkeln: Man soll jeden erkennen, wo er auch geht. */
const SEEN = 0.45;

export const viewOf = (width, height, margin) => fit(ROOM, width, height, margin);

const blender = ({ taetigkeit, last }) =>
  taetigkeit === "rendert" || (last?.programme ?? []).some(({ name }) => /^blender/i.test(name));

/** Was im Büro läuft, unabhängig davon, wo jemand gerade ist. */
export function running(office) {
  return {
    rendering: office.personen.some((one) => one.zustand !== "weg" && blender(one)),
    testing: office.godot.map(({ person: tester }) => tester),
    ideas: office.board?.neue_ideen ?? 0,
    slips: office.board?.beitraege_offen ?? 0,
  };
}

/** Wie viel Lampenlicht an einer Stelle ankommt, 0 bis 1. */
export function lightAt([x, y], lamps) {
  const shares = lamps.map(([a, b]) => Math.max(0, 1 - Math.hypot(x - a, y - b) / REACH));
  return Math.min(1, Math.max(0, ...shares) * 1.25);
}

/**
 * Alles, was zu sehen ist, in der Reihenfolge, in der es gezeichnet wird.
 * @param {object} view aus `viewOf`
 * @param {"light" | "dark"} theme
 * @param {object} office ein Büro aus dem Stand
 * @param {import("./crew.mjs").Crew} crew wer gerade wo ist und was er tut
 * @param {Map<string, object>} looks Aussehen je Person
 * @param {({key: string, image: HTMLImageElement} | null)[]} pictures was auf der Fensterbank steht
 * @param {boolean} sounds ob dort auch der Plattenspieler steht
 */
export function compose(view, theme, office, crew, looks, pictures = [], sounds = false) {
  // Ohne seinen Ordner ist das Büro dunkel, und keine Lampe brennt. Ebenso, wenn nach dem Feierabend der Letzte gegangen ist.
  const unlit = office.gefunden === false || (Boolean(office.feierabend?.vorbei) && crew.visible().length === 0);
  const mood = MOODS[unlit ? "dark" : theme];
  const people = crew.visible().map((member) => ({ member, pose: crew.pose(member), look: looks.get(member.id), partner: crew.errands.partner(member) }));
  const home = people.filter(({ member }) => member.home && member.goal);
  const owners = new Map(home.map((one) => [one.member.goal.seat, one]));
  const meeting = crew.meeting !== null || home.some(({ member }) => member.goal.seat.startsWith("besprechung_"));
  const lamps = unlit ? [] : [
    ...DESKS.filter(({ id }) => owners.has(id)).map(({ seat, facing }) => [seat[0] + facing[0] * 0.55, seat[1] + facing[1] * 0.55]),
    ...(meeting ? PENDANTS : []),
  ];
  const lightNear = (at) => lightAt(at, lamps) * 0.8;
  const pieces = FURNITURE.filter(({ kind }) => (kind === "test" ? office.godot.length > 0 : kind !== "render" || office.renderplatz));
  const lounge = office.godot.length ? [] : [[1.5, 0.12, 3.9, 0.98]];
  const use = { ...running(office), sounds };

  const things = [...pieces.map((piece) => furnish(piece, use, crew.now)), ...lounge.map(sofa), ...PENDANTS.map((at) => pendant(at, ROOM.height, meeting))];
  FRAMES.forEach((place, index) => pictures[index] && things.push(framed(place, pictures[index])));
  if (sounds) things.push(turntable(TURNTABLE));
  for (const thing of things) thing.light = lightNear(thing.at);
  const seats = new Map();
  const waiting = crew.errands.notes(crew.now);
  const heaps = new Map(office.personen.map((person) => [person.tisch, papers(person)]));
  const roles = new Map(office.rollen.map((role) => [role.tisch, role]));
  const results = crew.results();
  for (const desk of DESKS) {
    const owner = owners.get(desk.id);
    const role = roles.get(desk.id);
    const { chair, table } = workplace(desk, {
      // Ein Gast färbt den Tisch nicht: Er gehört ihm nicht.
      colour: role || (owner && !owner.member.helper) ? deskColour(desk.id) : FREE_DESK, outfit: role?.ausstattung, used: Boolean(owner),
      held: owner?.member.act === "haelt" || owner?.member.goal.act === "haelt_inne", notes: waiting.get(desk.id), papers: heaps.get(desk.id),
    });
    for (const place of results.filter((each) => tableOf(each) === desk.id)) table.layers.push(resultSheet(desk, resultAside(desk, place)));
    chair.light = table.light = owner ? 1 : lightNear(desk.seat);
    seats.set(desk.id, { chair, table });
    things.push(chair, table);
  }
  MEETING_SEATS.forEach((seat, index) => {
    const chair = { ...stool(seat, index), light: lightNear(seat.at) };
    seats.set(seat.id, { chair });
    things.push(chair);
  });
  // Ein Hocker steht da, solange ihn ein Helfer braucht: vom Hereinkommen bis er wieder aufgestanden ist.
  const needed = new Set([...crew.members.values()].filter(({ helper }) => helper).flatMap(({ goal, place, state }) => [goal?.place, state === "walking" ? null : place]));
  for (const seat of HELPER_SEATS.filter(({ id }) => needed.has(id))) {
    const chair = { ...helperStool(seat), light: lightNear(seat.at) };
    seats.set(seat.id, { chair });
    things.push(chair, shade(seat));
  }
  for (const { gear, goal, act, state, place, id } of crew.visible()) {
    // Unterwegs trägt sie beides, sonst steht es da: beim Wischen nur der Eimer.
    const at = gear === IN_HAND ? (state === "here" ? place : null) : gear;
    if (!at || needed.has(`hocker_${at}_3`)) continue;
    things.push(gearThing(id, at, gear === IN_HAND && MOPPING.has(act), looks.get(id).desk, lightNear));
  }
  things.push(...[...crew.wiped()].map(([place, level]) => wetFloor(placeOf(place), level)));
  if (mood.evening) things.push(...lamps.map(pool));
  if (office.team || office.board) things.push(...pinnedThings(crew.pinned.visible(crew.now), looks, office), ruleMarks(office.board?.regeln ?? 0, office.board?.regeln_offen ?? 0));
  if (office.board) things.push(slipBox(use.slips));
  if (crew.door > 0) things.push(doorway(crew.door));
  for (const one of people) things.push(...placed(view, one, seats, lightNear));

  return {
    view,
    mood,
    people,
    background: {
      key: JSON.stringify([office.wandfarbe, office.godot.length > 0, office.renderplatz, Boolean(office.team || office.board), Boolean(office.git)]),
      draw: (pen) => backdrop(pen, office, pieces, lounge),
    },
    things: backToFront(things),
  };
}

/** Lichtkreis einer Lampe am Boden. Ein eigenes Ding, damit nicht der ganze Raum neu entsteht, wenn sie angeht. */
function pool([x, y]) {
  return {
    at: [x, y],
    box: [x - 1.9, y - 1.9, -0.03, x + 1.9, y + 1.9, -0.02],
    layers: [{ id: `schein:${x},${y}`, key: "", reach: 0, draw: (pen) => pen.glow([x, y, 0], 1.9, LAMP, 0.5, true) }],
  };
}

/** Mopp und Eimer am Boden. `alone`: Nur der Eimer, den Mopp hat sie in der Hand. */
function gearThing(id, place, alone, colour, lightNear) {
  const [x, y] = pailAt(place);
  const desk = DESKS.find((each) => each.id === place);
  // Am Tisch lehnt der Stiel an der Platte, sonst steht er fast gerade.
  const towards = desk ? desk.facing.map((value) => -0.16 * value) : [0.05, -0.04];
  return {
    at: [x, y],
    box: [x - 0.13, y - 0.13, 0, x + 0.13, y + 0.13, alone ? 0.24 : 1.3],
    light: Math.max(SEEN, lightNear([x, y])),
    layers: [{ id: `eimer:${id}`, key: `${place} ${alone} ${colour}`, reach: 0.2, draw: (pen) => {
      pen.spot(x, y, 0.2, 0.26);
      if (alone) pail(pen, [x, y], 0, colour);
      else parked(pen, [x, y], towards, colour);
    } }],
  };
}

/** Frisch gewischter Boden: ein heller Fleck, der in Stufen verschwindet, mit ein paar Lichtstreifen. */
function wetFloor({ id, at: [x, y], facing: [fx, fy] }, level) {
  const [a, b] = [x + 0.5 * fx, y + 0.5 * fy];
  return {
    at: [a, b],
    box: [a - 0.5, b - 0.5, -0.02, a + 0.5, b + 0.5, -0.015],
    layers: [{ id: `glanz:${id}`, key: `${level}`, reach: 0.05, draw: (pen) => {
      const bright = level * (pen.mood.evening ? 0.4 : 1);
      pen.face(circle(a, b, 0.46).map(([c, d]) => [c, d, 0]), `rgb(255 255 255 / ${0.08 * bright})`);
      for (const [shift, half] of [[-0.14, 0.13], [0.02, 0.2], [0.16, 0.1]]) pen.line([[a + shift + half, b + shift - half, 0], [a + shift - half, b + shift + half, 0]], `rgb(255 255 255 / ${0.16 * bright})`, 1.6);
    } }],
  };
}

/** Der Schatten eines Hockers, der kommt und geht. Er liegt am Boden, unter allem, was darauf steht. */
function shade({ id, at: [x, y] }) {
  return { at: [x, y], box: [x - 0.2, y - 0.2, -0.02, x + 0.2, y + 0.2, -0.01], layers: [{ id: `schatten:${id}`, key: "", reach: 0.2, draw: (pen) => pen.spot(x, y, 0.32, 0.3) }] };
}

/** Wie weit entlang der Tischkante ein Ergebnis liegt: vor dem Hocker, von dem es kommt, aber nicht dort, wo das Pausenschild steht. */
function resultAside({ seat: [x, y], facing }, place) {
  if (!isHelperSeat(place)) return 0.3;
  const [a, b] = HELPER_SEATS.find(({ id }) => id === place).at;
  return ((facing[0] ? b - y : x - a) || 0.36) * 0.9;
}

/** Alles, was sich nicht bewegt und immer hinter allem liegt: Hülle und Schatten. */
function backdrop(pen, office, pieces, lounge) {
  drawShell(pen, office);
  for (const desk of DESKS) deskShadows(pen, desk);
  for (const { footprint: [x0, y0, x1, y1], kind } of pieces) {
    const round = { plant: 0.3, tallPlant: 0.3, coffeeTable: 0.4, sideTable: 0.2, floorLamp: 0.14, meeting: 0.6 }[kind] ?? 0.05;
    // Unter einer Platte auf einem Fuß bleibt es heller als unter einem Schrank.
    const strength = kind === "meeting" || kind === "coffeeTable" ? 0.12 : 0.2;
    pen.shadow(rounded(x0, y0, x1, y1, round), 0.22, strength);
  }
  for (const { at } of MEETING_SEATS) pen.shadow(circle(...at, 0.17), 0.12, 0.2);
  for (const [x0, y0, x1, y1] of lounge) pen.shadow(rounded(x0, y0, x1, y1, 0.1), 0.24, 0.22);
}

/**
 * Eine Person als Lagen. Wer sitzt oder sich gerade setzt, gehört zu seinem Stuhl, die Hände zum Tisch: Sonst lägen
 * sie darunter. Alle anderen sind ein eigenes Ding im Raum mit einem Schatten am Boden.
 */
function placed(view, { member, pose, look }, seats, lightNear) {
  const [x, y] = pose.at;
  const seat = member.state === "walking" ? null : seats.get(member.place);
  const light = seat && member.home ? 1 : Math.max(SEEN, lightNear(pose.at));
  const clip = y < 0.32 ? throughDoor : (pen, draw) => draw();
  const layer = (part) => ({ id: `${member.id}:${part}`, ...seen(view, pose, look, part), light, passing: member.act === "wischt" && member.state === "here", draw: (pen) => clip(pen, () => person(pen, pose, look, part)) });
  if (seat) {
    const { chair, table } = seat;
    // Wer noch hinter dem Stuhl steht, wird von ihm verdeckt.
    const behind = pose.hip > SITTING + 0.1 && nearness([x, y, 0]) < nearness([...chair.at, 0]) - 0.1;
    chair.layers.splice(behind ? 0 : chair.layers.length, 0, layer("body"));
    chair.box = [Math.min(chair.box[0], x - 0.2), Math.min(chair.box[1], y - 0.2), 0, Math.max(chair.box[3], x + 0.2), Math.max(chair.box[4], y + 0.2), 1.45];
    table?.layers.splice(1, 0, layer("table"));
    return [];
  }
  return [
    { at: pose.at, box: [x - 0.25, y - 0.25, -0.01, x + 0.25, y + 0.25, 0], layers: [{ id: `${member.id}:schatten`, key: `${x} ${y}`, reach: 0.15, draw: (pen) => clip(pen, () => pen.spot(x, y, 0.3, 0.26)) }] },
    { at: pose.at, box: [x - 0.2, y - 0.2, 0, x + 0.2, y + 0.2, 1.7], layers: [layer("body")] },
  ];
}

/** Wer in der Tür steht, ist nur in ihrer Öffnung zu sehen, und davor auf dem Boden. */
function throughDoor(pen, draw) {
  const { from, to, top } = DOOR;
  pen.inside([[from, 0, top], [to, 0, top], [to, 0, 0], [to, 0.9, 0], [from, 0.9, 0], [from, 0, 0]], draw);
}

/**
 * Feiner als ein Viertel Bildpunkt sieht niemand; so bleibt ein fertiges Bild länger gültig. Stufen je Meter für Orte,
 * je Einheit für die Neigung des Rückens und die Drehung des Kopfes, deren Weg kürzer ist.
 */
const FINE = { place: 250, back: 150, head: 80 };
const stepped = (values, steps) => values.map((value) => Math.round(value * steps));

/**
 * Schlüssel und Fläche eines Teils: Zwei gleiche Schlüssel, zwei gleiche Bilder. Der Körper weiß nichts von Händen auf
 * dem Tisch; so muss er beim Tippen nicht in jedem Bild neu entstehen.
 */
function seen(view, pose, look, part) {
  const { at: [x, y], facing: [fx, fy], hip, lean, sway, turn, nod, feet, blink, prop, bag, size = 1, pivot = [] } = pose;
  const table = part === "table";
  const hands = pose.hands.filter((hand) => onTable(pose, hand) === table);
  const held = prop && liesOnTable(pose) === table ? prop : null;
  const shoulders = [[lean * 0.45, 0.2, hip + 0.45], [lean * 0.45, -0.2, hip + 0.45]];
  const joints = [...hands, ...(table ? (hands.length ? shoulders : []) : [[lean * 0.75, 0, hip + 0.75], [0, 0, hip], ...feet])];
  if (held && !table) for (const point of [held.head, held.top, held.pail]) if (point) joints.push(point);
  if (held?.at) for (const aside of [-0.35, 0.35]) joints.push([held.at[0], aside, hip + 0.3]);
  if (!joints.length) return { key: "", area: [0, 0, 0, 0] };
  const numbers = [
    stepped([x, y, fx, fy, hip, size, ...pivot, ...hands.flat(), ...(table ? [] : feet.flat())], FINE.place),
    stepped([lean, sway], FINE.back),
    table ? [] : stepped([turn, nod], FINE.head),
  ];
  const points = joints.map(([f, s, z]) => project(view, ...shrunk(pose, [x + f * fx - s * fy, y + f * fy + s * fx, z])));
  const edge = (table ? 0.22 : 0.36) * Math.SQRT2 * view.scale;
  const [columns, rows] = [0, 1].map((axis) => points.map((point) => point[axis]));
  return {
    key: `${numbers.join(" ")} ${table ? "" : `${blink} ${bag}`} ${hands.length} ${look.desk}${look.hair}${held ? JSON.stringify(held) : ""}`,
    area: [Math.min(...columns) - edge, Math.min(...rows) - edge, Math.max(...columns) + edge, Math.max(...rows) + edge],
  };
}

/**
 * An diesen Plätzen hinge das Schild über dem Kopf vor dem Schirm, auf dem gerade etwas läuft, vor dem Namen des Büros
 * oder vor dem Zettel, der gerade ans Brett kommt. Hier hat es einen festen Ort: mit der rechten Kante (`side` -0.5), der
 * linken (0.5) oder der Mitte (0) an diesem Punkt.
 */
const FIXED = {
  test_1: { at: [0.38, 0, 1.9], side: -0.5 },
  test_2: { at: [3.95, 1, 0.3], side: 0.5 },
  render: { at: [0.6, 1.9, 2.1], side: -0.5 },
  brett: { at: [10, 0, 2.9], side: 0 },
};

/** Stehen zwei beieinander, hängen ihre Schilder voneinander weg, damit beide Gesichter frei bleiben. So weit reicht jedes über den Kopf. */
const INSET = 0.15;

/** Wer vorn am Besprechungstisch sitzt, verdeckt sonst mit seinem Schild die Gesichter gegenüber. */
const [BACK_ROW] = MEETING_SEATS[0].at;
const FRONT_ROW = new Set(MEETING_SEATS.filter(({ at: [x] }) => x > BACK_ROW + 2).map(({ id }) => id));

/** Wer hier wischt, hat gleich hinter sich den Tisch `frei_2`: Sein Schild hängt nach links, über der Hecke, statt vor dem Gesicht dort. */
const BEFORE_DESK = new Set(["putzen_1", "putzen_2"]);

/** Ein Schild über `head`, weg von dem, der bei `other` steht. */
function hung(view, head, other) {
  const away = other ? Math.sign(head[0] - project(view, ...other)[0]) : 0;
  return { x: head[0] - away * INSET * view.scale, y: head[1], side: away / 2, head };
}

/**
 * Wo das Schild einer Person hängt: über ihrem Kopf; ist sie nicht da, über ihrem leeren Tisch.
 * `side` ist der Anteil seiner Breite, um den es neben dem Punkt sitzt, `head` der Punkt über dem Kopf.
 */
export function anchor(view, people, one) {
  const found = people.find(({ member }) => member.id === one.id);
  if (found) {
    const { member, pose } = found;
    const above = ABOVE_HIP + (member.act === "meldet" ? 0.12 : 0);
    const head = project(view, ...shrunk(pose, [...pose.at, pose.hip + above]));
    const fixed = member.state === "here" && FIXED[member.place];
    if (fixed) {
      const [x, y] = project(view, ...fixed.at);
      return { x, y, side: fixed.side, head };
    }
    if (member.state === "here" && FRONT_ROW.has(member.place)) return hung(view, head, [BACK_ROW, pose.at[1]]);
    if (member.state === "here" && BEFORE_DESK.has(member.place)) return hung(view, head, [pose.at[0] + 2, pose.at[1]]);
    return hung(view, head, found.partner && people.find(({ member: { id } }) => id === found.partner)?.pose.at);
  }
  const desk = DESKS.find(({ id }) => id === one.tisch);
  if (!desk) return null;
  const guest = people.find(({ member }) => member.state === "here" && member.place === GUEST_PLACE.get(desk.id));
  return hung(view, project(view, ...desk.seat, DESK_EMPTY), guest?.pose.at);
}

/** Neben dem rechten der Hocker vor einem Tisch: Dort steht „+2“ für alle, die keinen mehr hatten, und das „+“ des Tischs, an dem gerade ein Gast sitzt. */
export function beside(view, table) {
  const [x, y] = HELPER_SEATS.find(({ id }) => id === `hocker_${table}_2`).at;
  const [a, b] = project(view, x + 0.3, y, 0.55);
  return { x: a, y: b, side: 0.5, head: [a, b] };
}

/** So breit und so hoch ist ein Gesicht unter dem Punkt aus `anchor`, in Einheiten des Raums. */
const FACE = { width: 0.4, height: 0.5 };

/** Die Stelle des Gesichts unter `head`: Wer den Nutzer etwas fragt, bleibt zu sehen, auch wenn daneben jemand ein Schild trägt. */
export function faceUnder(view, [x, y], size = 1) {
  const [width, height] = [FACE.width * view.scale * size, FACE.height * view.scale * size];
  return { left: x - width / 2, top: y, width, height };
}

/** So weit neben der Mitte des Kopfes endet eine Blase, die zur Seite rückt. Manche haben eine Tafel gleich hinter sich. */
const BESIDE = 0.1;

/**
 * Eine Frage an den Nutzer steht, bis er antwortet. Hinge sie so lange vor einer Tafel, käme er dort nicht heran: Dann rückt
 * die Blase nach links oder rechts, wohin sie weniger davon verdeckt. Das Schild bleibt, wo es ist.
 * @param {{x: number, y: number, side: number}} point aus `anchor`
 * @param {{width: number, height: number}} bubble
 * @param {number} above so hoch über dem Punkt beginnt sie
 * @returns {number} so weit rückt sie nach rechts
 */
export function besideBoards(view, { x, y, side }, { width, height }, above) {
  if (side) return 0;
  const covers = (shift) => boardsUnder(view, { left: x - width / 2 + shift, top: y - above - height, width, height });
  const far = width / 2 + BESIDE * view.scale;
  return [0, -far, far].reduce((best, shift) => (covers(shift) < covers(best) ? shift : best));
}
