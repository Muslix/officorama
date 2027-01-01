// Farben des Raums: Wände, Rollen, Menschen, und wie Licht sie verändert. Reine Rechnung.
// Rot kommt hier nicht vor und Bernstein nur als `WAITING`: Sie bedeuten etwas (DESIGN.md).

const WHITE = [255, 255, 255];
const SHADE = [24, 44, 62];

export const parse = (hex) => [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16));
const between = (a, b, share) => a.map((value, index) => value + (b[index] - value) * share);
export const mix = (a, b, share) =>
  `#${between(parse(a), parse(b), share)
    .map((value) => Math.round(value).toString(16).padStart(2, "0"))
    .join("")}`;

/** Tageszeit im Raum: `ambient` trifft alles, `lamp` nur, was an einer brennenden Lampe steht. */
export const MOODS = {
  light: { evening: false, ambient: [1, 1, 1], lamp: [1, 1, 1], shadow: [38, 52, 66], depth: 1 },
  dark: { evening: true, ambient: [0.3, 0.37, 0.45], lamp: [1, 0.96, 0.9], shadow: [2, 6, 10], depth: 1.7 },
};

/**
 * Eine Farbe an einer Fläche. `shade`: 1 oben (hell), 0 links (mittel), -1 rechts (dunkel).
 * `light`: 0 bis 1, wie viel vom Schein einer Lampe ankommt; zählt nur am Abend.
 */
export function tone(hex, shade, light, mood) {
  const base = parse(hex);
  const turned = shade > 0 ? between(base, WHITE, 0.3 * shade) : between(base, SHADE, -0.3 * shade);
  const lit = between(mood.ambient, mood.lamp, light);
  return `rgb(${turned.map((value, index) => Math.min(255, Math.round(value * lit[index]))).join(" ")})`;
}

/** Wandfarben, Namen wie `wandfarbe` in der Schnittstelle. */
const WALLS = {
  salbei: "#cddcd2",
  himmel: "#cadbe6",
  heide: "#dcd2df",
  ton: "#e3d3cb",
  sand: "#e2dccd",
  schiefer: "#c9d2d8",
};
export const wall = (name) => WALLS[name] ?? WALLS.salbei;

/** „Der Nutzer ist dran“, dieselben Werte wie `--amber` in `style.css`. Abends ohne Schatten, damit es auffällt. */
export const WAITING = { light: "#a55d00", dark: "#f2b04b" };

const SKIN = ["#f3d3bd", "#e6b999", "#c98f6b", "#9a6547", "#6f4632", "#f6dccb"];

/**
 * Farbe je Platz und dazu, wie aussieht, wessen Rolle so heißt wie er. Einen Platz hat im Büro nur eine Rolle: So ist
 * die Farbe des Tischs auch die der Rolle. Die neun Tischfarben sind auch bei
 * Rot-Grün-Schwäche verschieden, je zwei nach Helligkeit oder Blauanteil. `colours.test.mjs` rechnet das nach.
 */
const ROLES = {
  leitung: {
    desk: "#206861", skin: SKIN[1], hair: "#4a3026", style: "bun",
    top: "#1d5e58", shirt: "#f4f4ef", cut: "blazer", legs: "#33414a", extra: "glasses",
  },
  spiel: {
    desk: "#3261bb", skin: SKIN[2], hair: "#262326", style: "curls",
    top: "#315fb6", shirt: "#dfe9f5", cut: "hoodie", legs: "#3c4656", extra: "headphones",
  },
  grafik: {
    desk: "#dd7ea8", skin: SKIN[5], hair: "#d9d5d2", style: "bob",
    top: "#d5749f", shirt: "#f7e6ee", cut: "jumper", legs: "#4a4352", extra: "beret",
  },
  industrie: {
    desk: "#748238", skin: SKIN[0], hair: "#6b4a35", style: "short",
    top: "#717f37", shirt: "#eef0e4", cut: "vest", legs: "#4b5239", extra: "beard",
  },
  performance: {
    desk: "#8876ca", skin: SKIN[4], hair: "#1f1b1e", style: "ponytail",
    top: "#8270c5", shirt: "#ebe8f6", cut: "jumper", legs: "#37364a", extra: "none",
  },
  tester: {
    desk: "#4eac60", skin: SKIN[0], hair: "#8b8f92", style: "short",
    top: "#4ba55c", shirt: "#f1f6ef", cut: "blazer", legs: "#46525a", extra: "glasses",
  },
};

/** Der Nutzer, wenn er selbst durchs Büro geht: ohne Tisch und Rolle, im hellen Hemd, so hell gekleidet wie sonst niemand. */
export const YOUR_LOOK = {
  desk: "#f3f1ea", skin: SKIN[1], hair: "#3b2a22", style: "short",
  top: "#f3f1ea", shirt: "#0f5c5e", cut: "jumper", legs: "#2c3f63", extra: "none",
};

/**
 * Wie ein Helfer aussieht. Codex ist kein Mensch: heller Helm, dunkles Visier, Antenne. Ein Helfer von Claude trägt die Farbe
 * des Tischs, für den er arbeitet. Wer niemandem zugeordnet ist, bleibt grau wie ein freier Tisch.
 * @param {{id: string, art: string}} helper @param {object | null} person für wen er arbeitet
 */
export function helperLook({ id, art }, person) {
  const desk = person ? look(person).desk : FREE_DESK;
  if (art === "codex") return { desk, skin: "#dfe7e8", hair: "#22323a", style: "robot", top: "#56676e", shirt: "#8fe6df", cut: "jumper", legs: "#3a474d", extra: "none" };
  const hash = fingerprint(id);
  const pick = (list, place) => list[Math.floor(hash / 7 ** place) % list.length];
  return { desk, skin: pick(SKIN, 1), hair: pick(HAIR, 2), style: pick(STYLES, 3), top: desk, shirt: "#f4f4ef", cut: "vest", legs: "#424c55", extra: "none" };
}

/** Was im Verlauf der Last keiner Sitzung gehört, für Hell und Dunkel. */
export const REST = { wsl: "light-dark(#bcc6c8, #bcc7c9)", others: "light-dark(#dde4e5, #364449)" };

/** Ein Tisch, der keiner Rolle gehört, ist grau, bis jemand daran sitzt. */
export const FREE_DESK = "#8d9ba1";
const HAIR = ["#2b2426", "#5b3d2e", "#8a6a50", "#c9bba4", "#7d8387", "#3a2b3d"];
const STYLES = ["short", "bob", "curls", "ponytail", "bun", "long"];
/** Die übrigen drei Plätze. */
const FREE = { frei_1: "#55a9d9", frei_2: "#94718a", frei_3: "#526811" };
/** Für alle ohne Tisch. */
const STANDING = ["#6a7390", "#8a6f7f", "#4f6b61"];
const CUTS = ["jumper", "hoodie", "blazer", "vest"];
const EXTRAS = ["none", "glasses", "none", "headphones"];

/** Eine feste Zahl zu einem Text, damit dieselbe Sitzung immer gleich aussieht. */
export function fingerprint(text) {
  let hash = 2166136261;
  for (const letter of text) hash = Math.imul(hash ^ letter.codePointAt(0), 16777619);
  return hash >>> 0;
}

export const deskColour = (desk) => ROLES[desk]?.desk ?? FREE[desk] ?? FREE_DESK;
/** Die Farbe zu einer Rolle, wie sie in den Team-Dateien steht: die ihres Platzes in diesem Büro, ohne Platz grau. */
export function roleColour(role, { rollen }) {
  const name = role.trim().toLowerCase();
  return deskColour(rollen.find((one) => one.name.toLowerCase() === name)?.tisch);
}

/** Die Plätze heißen nach den deutschen Rollen, siehe `places.py`. Hier steht, wer an einem davon auch so aussieht, obwohl seine Rolle anders heißt. */
const LOOKS_LIKE = {
  lead: "leitung", game: "spiel", graphics: "grafik", industry: "industrie",
  coder: "spiel", leveldesign: "industrie", "level design": "industrie",
};

export function look(person) {
  const usual = ROLES[person.tisch];
  const role = person.rolle?.toLowerCase();
  if (usual && (LOOKS_LIKE[role] ?? role) === person.tisch) return usual;
  const hash = fingerprint(person.rolle ?? person.id);
  const pick = (list, place) => list[Math.floor(hash / 7 ** place) % list.length];
  // Mit Tisch trägt jeder dessen Farbe, damit sich Nachbarn nie gleichen.
  const standing = STANDING[hash % STANDING.length];
  const desk = usual?.desk ?? FREE[person.tisch] ?? standing;
  return {
    desk, skin: pick(SKIN, 1), hair: pick(HAIR, 2), style: pick(STYLES, 3),
    top: usual?.top ?? desk, shirt: "#eef1f0", cut: pick(CUTS, 4), legs: "#424c55", extra: pick(EXTRAS, 5),
  };
}
