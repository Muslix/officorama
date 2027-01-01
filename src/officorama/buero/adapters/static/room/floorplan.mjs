// Der Grundriss als Daten, in Metern. Die hintere Ecke ist (0, 0): x läuft auf dem Bild nach rechts
// unten, y nach links unten, z nach oben. Links (x = 0) sind die Fenster, rechts (y = 0) Tafeln und Tür.
// Kennt weder Farben noch Bildschirm. Was hier steht, nutzen das Zeichnen und das Gehen.

export const ROOM = { width: 15.7, depth: 11.4, height: 2.6 };

/** Blickrichtungen als [x, y]; zum Betrachter schauen `SE` und `SW`. */
export const FACING = { SE: [1, 0], SW: [0, 1], NW: [-1, 0], NE: [0, -1] };

const DESK = { width: 1.7, gap: 0.35, depth: 0.8 };

function desk(id, x, y, facing) {
  const near = DESK.gap;
  const far = DESK.gap + DESK.depth;
  const half = DESK.width / 2;
  const footprint = facing[0] ? [x + near, y - half, x + far, y + half] : [x - half, y + near, x + half, y + far];
  return { id, seat: [x, y], facing, footprint };
}

/** Die neun festen Tische, Kennungen wie `tisch` in der Schnittstelle. */
export const DESKS = [
  desk("leitung", 1.65, 4.4, FACING.SE),
  desk("spiel", 5.05, 2.9, FACING.SW),
  desk("grafik", 7.75, 2.9, FACING.SW),
  desk("industrie", 5.05, 5.7, FACING.SW),
  desk("performance", 7.75, 5.7, FACING.SW),
  desk("tester", 5.05, 8.5, FACING.SW),
  desk("frei_1", 1.65, 7.4, FACING.SE),
  desk("frei_2", 7.75, 8.5, FACING.SW),
  desk("frei_3", 11.85, 8.5, FACING.SW),
];

/** Was an den Wänden hängt: Strecke entlang der Wand und Höhe über dem Boden. */
export const WINDOWS = [
  { from: 3.1, to: 4.7, bottom: 0.95, top: 2.25 },
  { from: 5.1, to: 6.7, bottom: 0.95, top: 2.25 },
  { from: 7.1, to: 8.7, bottom: 0.95, top: 2.25 },
];
export const SIGN = { from: 0.55, to: 4.55, bottom: 1.78, top: 2.42 };
export const TASK_WALL = { from: 4.9, to: 8.45, bottom: 0.66, top: 2.25 };
export const BOARD = { from: 8.7, to: 11.35, bottom: 0.72, top: 2.2 };
/** Die Tafel mit den Arbeitsregeln. */
export const RULES = { from: 11.6, to: 13.05, bottom: 0.72, top: 2.2 };
/** Der Kasten für Beiträge hängt unter dem schwarzen Brett: `depth` ragt er in den Raum. */
export const SLIP_BOX = { from: 10.36, to: 10.76, bottom: 0.26, top: 0.6, depth: 0.17 };
/** Der Bildschirm für Git hängt an der linken Wand, über der Kaffeeecke. */
export const SCREEN = { left: true, from: 9.2, to: 11.1, bottom: 1.62, top: 2.42 };
/** Über jedem Testrechner steht an der Wand, wer ihn gerade nutzt. */
export const TEST_PLATES = [
  { from: 1.2, to: 2.65, bottom: 1.46, top: 1.73 },
  { from: 2.9, to: 4.35, bottom: 1.46, top: 1.73 },
];
export const DOOR = { from: 13.4, to: 14.45, bottom: 0, top: 2.1 };

/** Das Bücherregal unter den Fenstern. Seine Platte ist die Fensterbank. */
export const SHELF = { footprint: [0.05, 3.0, 0.4, 8.75], height: 0.72 };
/** Darauf stehen, zwischen den Pflanzen, die neuesten Bilder des Projekts, das neueste zuerst: `off` ist der Abstand der Bildfläche von der Wand, dann die Strecke entlang der Wand. */
export const FRAMES = [
  { left: true, off: 0.3, from: 5.42, to: 6.38, bottom: 0.74, top: 1.4 },
  { left: true, off: 0.3, from: 3.75, to: 4.65, bottom: 0.74, top: 1.36 },
  { left: true, off: 0.3, from: 7.22, to: 8.12, bottom: 0.74, top: 1.36 },
];
/** Gibt es Klänge, steht statt der kleinen Pflanze ein Plattenspieler darauf. Die Maße sind die Fläche, auf die man klickt: vom Regalbrett bis zum offenen Deckel. */
export const TURNTABLE = { left: true, off: 0.24, from: 4.74, to: 5.34, bottom: 0.72, top: 1.12 };

export const MEETING_TABLE = { footprint: [12, 3.2, 13.3, 6.2], height: 0.74 };
/** Das Glas mit den neuen Ideen: vorn auf dem Besprechungstisch, frei von Kanne, Karaffe und Tassen. */
export const IDEAS_JAR = { at: [12.69, 5.6], radius: 0.17, bottom: 0.75, top: 1.13 };
/** Die runden Teppiche unter Stehtisch und Sessel. */
export const ROUND_RUGS = [
  { at: [1.95, 10.3], radius: 0.98, colour: "#c3cfd6" },
  { at: [14.33, 9.85], radius: 0.88, colour: "#c9c6d3" },
];
/** Hängelampen über dem Besprechungstisch: Man geht darunter durch, sie brennen, wenn dort jemand sitzt. */
export const PENDANTS = [[12.65, 3.95], [12.65, 5.45]];

const around = ([x, y], radius) => [x - radius, y - radius, x + radius, y + radius];

/** Alles, wodurch niemand gehen kann, außer den Tischen. `kind` sagt dem Zeichnen, was es ist. */
export const FURNITURE = [
  { kind: "plant", footprint: around([0.5, 0.5], 0.28), height: 1.5 },
  { kind: "render", footprint: [0.05, 1.0, 0.75, 2.5], height: 1.5 },
  { kind: "sill", ...SHELF },
  { kind: "counter", footprint: [0.05, 9.05, 0.65, 11.2], height: 1.5 },
  { kind: "test", number: 1, footprint: [1.4, 0.05, 2.7, 0.7], height: 1.55 },
  { kind: "test", number: 2, footprint: [3.1, 0.05, 4.4, 0.7], height: 1.55 },
  { kind: "tallPlant", footprint: around([15.32, 0.4], 0.28), height: 1.8 },
  { kind: "meeting", footprint: MEETING_TABLE.footprint, height: MEETING_TABLE.height },
  { kind: "coffeeTable", footprint: around([1.95, 10.3], 0.38), height: 1.05 },
  { kind: "armchair", footprint: [13.95, 8.7, 14.85, 9.5], height: 0.85 },
  { kind: "sideTable", footprint: around([13.95, 10.2], 0.2), height: 0.6 },
  { kind: "floorLamp", footprint: around([15.07, 8.45], 0.14), height: 1.75 },
  { kind: "planter", footprint: [4.3, 10.95, 8.5, 11.3], height: 0.9 },
];

const stool = (id, x, y, facing) => ({ id, at: [x, y], facing, pose: "sit" });
const alongTable = [3.5, 4.3, 5.1, 5.9];

/** Plätze am Besprechungstisch, in der Reihenfolge, in der sie sich füllen. */
export const MEETING_SEATS = [
  ...alongTable.map((y, index) => stool(`besprechung_${index + 1}`, 11.55, y, FACING.SE)),
  stool("besprechung_5", 12.65, 2.75, FACING.SW),
  stool("besprechung_6", 12.65, 6.65, FACING.NE),
  ...alongTable.map((y, index) => stool(`besprechung_${index + 7}`, 13.75, y, FACING.NW)),
];

const cents = (metres) => Math.round(metres * 100) / 100;

/** Die Ecke für Helfer, deren Person keinen eigenen Tisch hat, und für Gäste, wenn kein Tisch frei ist. */
export const CORNER = "ecke";
const HELPER_ROW = { ahead: 1.41, corner: [11.85, 11] };
/** Bis zu drei nebeneinander, entlang der Vorderkante des Tischs: links, rechts, dann die Mitte. */
const HELPER_ASIDE = [-0.64, 0.64, 0];
/** Halb zum Betrachter gedreht. `table` ist die Richtung, in der der Tisch steht; in der Ecke gibt es keinen. */
const helperStool = (table, index, x, y, facing, towards) => ({ id: `hocker_${table}_${index + 1}`, at: [cents(x), cents(y)], facing, pose: "sit", table: towards });

/** Die Hocker der Helfer vor jedem Tisch, in der Reihenfolge, in der sie sich füllen. Zu sehen ist einer nur, solange ihn jemand braucht. */
export const HELPER_SEATS = [
  ...DESKS.flatMap(({ id, seat: [x, y], facing }) =>
    HELPER_ASIDE.map((aside, index) =>
      facing[0]
        ? helperStool(id, index, x + HELPER_ROW.ahead, y + aside, [0.6, 0.8], FACING.NW)
        : helperStool(id, index, x + aside, y + HELPER_ROW.ahead, [0.8, 0.6], FACING.NE),
    ),
  ),
  ...HELPER_ASIDE.map((aside, index) => helperStool(CORNER, index, HELPER_ROW.corner[0] + aside, HELPER_ROW.corner[1], [0.8, 0.6], null)),
];
export const isHelperSeat = (id) => id.startsWith("hocker_");

const stand = (id, x, y, facing) => ({ id, at: [x, y], facing, pose: "stand" });

/**
 * Wo steht, wer jemanden besucht: neben dem Stuhl, auf der Seite, auf der niemand zum Stuhl muss, halb zum Betrachter
 * gedreht. Wo mehrere nah beieinander sind, teilen sie sich einen Ort.
 */
const guest = (id, x, y, facing) => stand(`besuch_${id}`, x, y, facing);
const FROM_RIGHT = [-0.55, 0.835];
const FROM_FRONT = [0.835, -0.55];
const GUEST_PLACES = [
  ...DESKS.map(({ id, seat: [x, y], facing }) => (facing[0] ? guest(id, x, cents(y + 0.65), FROM_FRONT) : guest(id, cents(x + 0.65), y, FROM_RIGHT))),
  guest("tisch_1", 11.7, 2.75, FACING.SW),
  guest("tisch_2", 11.7, 6.65, FROM_FRONT),
  guest("tisch_3", 13.6, 2.75, FACING.SW),
  guest("tisch_4", 13.6, 6.65, FROM_FRONT),
  guest("test", 2.9, 1.2, FACING.SW),
  guest("render", 1.1, 2.9, FACING.SE),
  guest("kaffee", 2.75, 9.55, FACING.SW),
  guest("wand", 15.2, 1.3, FACING.NW),
];

/**
 * Wo geputzt wird: je zwei Stellen nebeneinander, abseits der Gänge, in der Reihenfolge des Rundgangs. `pail` ist, wo der
 * Eimer steht. An der zweiten Stelle wird der Mopp ausgedrückt. Vor den Tafeln und gleich vor einem besetzten Tisch wischt niemand: Dort verdeckte er sie, und sein Schild das Gesicht dahinter.
 */
const mopping = (id, x, y, facing, pail, wrings = false) => ({ ...stand(`putzen_${id}`, x, y, facing), pail, wrings });
export const MOP_PLACES = [
  mopping(1, 9.9, 11.05, FACING.SE, [9.72, 11.24]),
  mopping(2, 9.2, 11.05, FACING.SE, [8.88, 11.1], true),
  mopping(3, 14.89, 10.75, FACING.SW, [15.16, 10.8]),
  mopping(4, 14.65, 10.05, FACING.SW, [14.97, 9.98], true),
  mopping(5, 2.85, 2.45, FACING.SE, [2.55, 2.4]),
  mopping(6, 2.85, 3.1, FACING.SE, [2.55, 3.1], true),
];
/** Hier lehnt, wer putzt und gerade nichts zu tun hat: an der Wand neben der Tür. */
export const LEANING_PLACE = { ...stand("wand", 14.62, 0.32, FACING.SW), pail: [14.92, 1.02] };
/** Zu jeder Stelle die daneben. */
const besideMop = (index) => MOP_PLACES[index + (index % 2 ? -1 : 1)].id;

export const isGuestPlace = (id) => id.startsWith("besuch_");

/** Zu jedem Platz, an dem jemand sein kann, der Ort daneben für einen Besuch. */
export const GUEST_PLACE = new Map([
  ...DESKS.map(({ id }) => [id, `besuch_${id}`]),
  ...[1, 1, 2, 2, 1, 2, 3, 3, 4, 4].map((corner, index) => [`besprechung_${index + 1}`, `besuch_tisch_${corner}`]),
  ["test_1", "besuch_test"],
  ["test_2", "besuch_test"],
  ["render", "besuch_render"],
  ...[1, 2, 3, 4].map((number) => [`kaffee_${number}`, "besuch_kaffee"]),
  ...MOP_PLACES.map(({ id }, index) => [id, besideMop(index)]),
  [LEANING_PLACE.id, "besuch_wand"],
]);

/** Jeder Ort, an dem jemand sitzt oder steht. */
export const PLACES = [
  ...DESKS.map(({ id, seat, facing }) => ({ id, at: seat, facing, pose: "sit" })),
  ...MEETING_SEATS,
  stand("test_1", 2.05, 1.2, FACING.NE),
  stand("test_2", 3.68, 1.2, FACING.NE),
  stand("render", 1.25, 1.9, FACING.NW),
  stand("aufgabenwand", 6.7, 0.9, FACING.NE),
  stand("brett", 9.9, 0.6, FACING.NE),
  stand("kaffee_1", 1.95, 9.5, FACING.SW),
  stand("kaffee_2", 1.2, 10.3, FACING.SE),
  stand("kaffee_3", 2.7, 10.3, FACING.NW),
  stand("kaffee_4", 1.95, 11.1, FACING.NE),
  stand("tuer", 13.9, 0.35, FACING.SW),
  ...GUEST_PLACES,
  ...HELPER_SEATS,
  ...MOP_PLACES,
  LEANING_PLACE,
];

/**
 * Die Wege: Linienzüge, auf denen man geht. Wo sich zwei Züge einen Punkt teilen, ist eine Kreuzung.
 * Jeder Ort aus `PLACES` liegt selbst auf einem Zug. Ein Test hält alle Wege frei von Möbeln.
 */
export const WAYS = [
  // Vor den Tafeln entlang, von den Renderern bis zur Tür
  [[1.25, 1.9], [2.05, 1.9], [2.9, 1.9], [3.68, 1.9], [6.4, 1.9], [6.7, 1.9], [9.4, 1.9],
    [9.9, 1.9], [10.95, 1.9], [12.65, 1.9], [13.9, 1.9], [14.5, 1.9], [14.62, 1.9], [15.2, 1.9]],
  [[2.05, 1.9], [2.05, 1.2]],
  [[3.68, 1.9], [3.68, 1.2]],
  [[6.7, 1.9], [6.7, 0.9]],
  [[9.9, 1.9], [9.9, 0.6]],
  [[13.9, 1.9], [13.9, 0.35]],
  // Gänge zwischen den Tischen, von hinten nach vorn
  [1.9, 2.9, 3.76, 4.4, 5.04, 5.7, 5.9, 6.76, 7.4, 7.84, 8.04, 8.5, 8.9, 9.55, 10.46].map((y) => [3.68, y]),
  ...[6.4, 9.4].map((x) => [1.9, 2.9, 5.04, 5.7, 7.84, 8.5, 10.46].map((y) => [x, y])),
  // Quergänge
  [3.68, 4.41, 5.05, 5.69, 6.4, 7.11, 7.75, 8.39, 9.4].map((x) => [x, 5.04]),
  [3.68, 4.41, 5.05, 5.69, 6.4, 7.11, 7.75, 8.39, 9.4, 10.95, 12.5, 12.65, 14.5].map((x) => [x, 7.84]),
  [3.68, 4.41, 5.05, 5.69, 6.4, 7.11, 7.75, 8.39, 9.4, 11.21, 11.85, 12.49].map((x) => [x, 10.46]),
  // Zu den Stühlen
  [[2.05, 1.9], [2.05, 2.9], [1.65, 2.9], [1.65, 4.4]],
  [[3.68, 5.9], [1.65, 5.9], [1.65, 7.4]],
  [[3.68, 2.9], [5.05, 2.9]],
  [[6.4, 2.9], [7.75, 2.9]],
  [[3.68, 5.7], [5.05, 5.7]],
  [[6.4, 5.7], [7.75, 5.7]],
  [[3.68, 8.5], [5.05, 8.5]],
  [[6.4, 8.5], [7.75, 8.5]],
  [[9.4, 8.5], [11.85, 8.5]],
  // Zu den Hockern der Helfer: vom Gang vor dem Tisch aus
  ...HELPER_SEATS.map(({ at: [x, y] }) => [x < 3.68 ? [3.68, y] : [x, [5.04, 7.84, 10.46].find((aisle) => Math.abs(aisle - y) < 0.9)], [x, y]]),
  // Um den Besprechungstisch
  ...[10.95, 14.5].map((x) => [1.9, 2.75, ...alongTable, 6.65, 7.84].map((y) => [x, y])),
  ...alongTable.flatMap((y) => [
    [[10.95, y], [11.55, y]],
    [[14.5, y], [13.75, y]],
  ]),
  [[12.65, 1.9], [12.65, 2.75]],
  [[12.65, 7.84], [12.65, 6.65]],
  // Kaffeeecke: hinter dem Stehtisch vorbei, damit niemand durch die geht, die dort stehen
  [[3.68, 8.9], [1.95, 8.9], [1.65, 8.9], [1.2, 8.9], [1.2, 10.3]],
  [[1.95, 8.9], [1.95, 9.5]],
  [[3.68, 10.46], [2.7, 10.3]],
  [[3.68, 10.46], [3.68, 11.1], [1.95, 11.1]],
  // Zu jemandem hin, der an seinem Platz ist: von der anderen Seite als er selbst
  [[1.65, 5.9], [1.65, 5.05]],
  [[1.65, 8.9], [1.65, 8.05]],
  ...[2.9, 5.7, 8.5].flatMap((y) => [[[6.4, y], [5.7, y]], [[9.4, y], [8.4, y]]]),
  [[12.5, 7.84], [12.5, 8.5]],
  ...[2.75, 6.65].flatMap((y) => [[[10.95, y], [11.7, y]], [[14.5, y], [13.6, y]]]),
  [[2.9, 1.9], [2.9, 1.2]],
  [[1.65, 2.9], [1.1, 2.9]],
  [[3.68, 9.55], [2.75, 9.55]],
  [[15.2, 1.9], [15.2, 1.3]],
  // Zu den Stellen, an denen geputzt wird: zu jeder ein eigener Weg, damit ein Besuch nicht durch die geht, die dort wischt
  [[14.62, 1.9], [14.62, 0.32]],
  [[9.4, 10.46], [9.9, 11.05]],
  [[9.4, 10.46], [9.2, 11.05]],
  [[12.49, 10.46], [13.1, 10.5], [13.5, 10.74], [14.35, 10.72], [14.89, 10.75]],
  [[14.35, 10.72], [14.65, 10.05]],
  [[3.68, 2.9], [2.85, 2.45]],
  [[3.68, 2.9], [2.85, 3.1]],
  ...[0, 2, 4].map((index) => [MOP_PLACES[index].at, MOP_PLACES[index + 1].at]),
];

/**
 * Wer an welchem Ort sitzt: am eigenen Tisch, sonst am Besprechungstisch, sonst ohne Platz (`null`).
 * Wer in `before` schon einen Hocker hat, behält ihn, auch wenn vor ihm jemand geht.
 */
export function seating(people, before = new Map()) {
  const desks = new Set(DESKS.map(({ id }) => id));
  const guests = people.filter(({ tisch, zustand }) => !desks.has(tisch) && zustand !== "weg");
  const stools = new Set(MEETING_SEATS.map(({ id }) => id));
  const kept = new Map(guests.map(({ id }) => [id, before.get(id)]).filter(([, stool]) => stools.has(stool)));
  const free = [...stools].filter((stool) => ![...kept.values()].includes(stool));
  const places = new Map();
  for (const person of people) {
    if (desks.has(person.tisch)) places.set(person.id, person.tisch);
    else if (person.zustand !== "weg") places.set(person.id, kept.get(person.id) ?? free.shift() ?? null);
  }
  return places;
}
