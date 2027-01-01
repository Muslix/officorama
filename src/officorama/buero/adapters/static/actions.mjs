// Was der Nutzer auslöst. Der Server verlangt dafür das Kennzeichen aus der eigenen Seite (ADR 0002).

import { text } from "./texts.mjs";

const REASONS = {
  403: "error.reload",
  404: "error.person_gone",
  422: "error.role_length",
  503: "error.role_not_saved",
};
const refusal = (status) => (Object.hasOwn(REASONS, status) ? text(REASONS[status]) : text("error.failed", { status }));

/**
 * @param {object} world
 * @param {typeof fetch} world.fetch
 * @param {string} world.token
 * @param {string} person Kennung
 * @param {string | null} role `null`: Sie ergibt sich wieder von selbst
 * @returns {Promise<string | null>} was schiefging, als Satz
 */
export async function giveRole({ fetch, token }, person, role) {
  try {
    const answer = await fetch(`/api/personen/${encodeURIComponent(person)}/rolle`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Officorama-Kennzeichen": token },
      body: JSON.stringify({ rolle: role }),
    });
    return answer.ok ? null : refusal(answer.status);
  } catch {
    return text("error.no_answer");
  }
}

/** So sagt der Server: Das geht, aber nur, wenn der Nutzer es trotzdem will. */
const ASKS = 428;

/**
 * Jede Absage des Servers ist schon ein ganzer Satz.
 * @returns {Promise<{answer: object | null, trouble: string | null, asks?: true, current?: object}>} `asks`: mit `anyway` geht es; `current`: wie die Karte oder
 *   Frage inzwischen aussieht, wenn die Änderung auf einer alten Fassung beruhte
 */
async function ask({ fetch, token }, path, body) {
  try {
    const raw = body instanceof ArrayBuffer;
    const headers = { "Content-Type": raw ? "application/octet-stream" : "application/json", "X-Officorama-Kennzeichen": token };
    const answer = await fetch(`/api/${path}`, { method: "POST", headers, body: raw ? body : JSON.stringify(body) });
    const content = answer.status === 204 ? null : await answer.json().catch(() => null);
    if (answer.ok) return { answer: content, trouble: null };
    const said = typeof content?.detail === "string" ? content.detail : null;
    const trouble = answer.status === 403 ? text("error.reload") : (said ?? text("error.failed", { status: answer.status }));
    const current = content?.karte ?? content?.frage;
    return { answer: null, trouble, ...(answer.status === ASKS && { asks: true }), ...(current && { current }) };
  } catch {
    return { answer: null, trouble: text("error.no_answer") };
  }
}

/** @returns `answer.id`: das Büro zu diesem Ordner, auch wenn es ihn schon gab */
export const openOffice = (server, folder) => ask(server, "bueros", { ordner: folder });
/** Zeigt den Ordnerdialog von Windows. @returns `answer.ordner`: `null`, wenn der Nutzer abbricht */
export const chooseFolder = (server) => ask(server, "ordner/waehlen", {});
/** Startet die Vorführung neben dem Büro. @returns `answer.adresse` */
export const openDemonstration = (server) => ask(server, "vorfuehrung", {});
/** Ohne Namen heißt das Büro wieder wie sein Ordner. */
export const renameOffice = (server, office, name) => ask(server, `bueros/${encodeURIComponent(office)}/name`, { name });
export const closeOffice = (server, office) => ask(server, `bueros/${encodeURIComponent(office)}/schliessen`, {});

const dispatchPath = (office) => `bueros/${encodeURIComponent(office)}/zustellen`;
/** Nächste Aufgabe von selbst. @param {{an?: boolean, zugleich?: number, woche?: number}} choice was fehlt, bleibt, wie es ist */
export const adjustDispatch = (server, office, choice) => ask(server, dispatchPath(office), choice);
/** „Weiter zustellen“, nachdem es ruhte. */
export const resumeDispatch = (server, office) => ask(server, `${dispatchPath(office)}/weiter`, {});
export const giveNextCard = (server, person) => ask(server, `personen/${encodeURIComponent(person)}/naechste-karte`, {});

const teamPath = (office) => `bueros/${encodeURIComponent(office)}/team`;
/** Welche Regeln zum Anfangen und welche Tische zu diesen Rollen passen. @param {{name: string, aufgabe: string}[]} roles @returns `answer.regeln` und `answer.plaetze`, je Rolle einer */
export const previewTeam = (server, office, roles) => ask(server, `${teamPath(office)}/vorschau`, { rollen: roles });
export const foundTeam = (server, office, roles, rules) => ask(server, teamPath(office), { rollen: roles, regeln: rules });

const rolesPath = (office) => `bueros/${encodeURIComponent(office)}/rollen`;
/** Rollen eines Teams, das schon läuft. @param {{name: string, aufgabe: string}} wanted */
export const addRole = (server, office, wanted) => ask(server, rolesPath(office), wanted);
/** @param {string} role wie sie bisher heißt */
export const changeRole = (server, office, role, wanted) => ask(server, `${rolesPath(office)}/aendern`, { rolle: role, ...wanted });
export const hideRole = (server, office, role) => ask(server, `${rolesPath(office)}/ausblenden`, { rolle: role });
/** Übernimmt, was in der Tabelle in `ABLAUF.md` anders steht als im Büro. */
export const takeTable = (server, office) => ask(server, `${rolesPath(office)}/uebernehmen`, {});
export const showRole = (server, office, role) => ask(server, `${rolesPath(office)}/zurueckholen`, { rolle: role });

const squadPath = (office) => `bueros/${encodeURIComponent(office)}/teams`;
/** Feste Teams. @param {{name: string, mitglieder: object[]}} squad @param {string | null} before wie es bisher heißt; `null`: ein neues */
export const saveSquad = (server, office, squad, before) => ask(server, squadPath(office), { ...squad, bisher: before });
export const removeSquad = (server, office, name) => ask(server, `${squadPath(office)}/loeschen`, { name });
/** Macht es zum Standardteam. */
export const preferSquad = (server, office, name) => ask(server, `${squadPath(office)}/standard`, { name });
/** @param {string} to Kennung des anderen Büros */
export const copySquad = (server, office, name, to) => ask(server, `${squadPath(office)}/kopieren`, { name, nach: to });
/** Startet einen nach dem anderen. Wie weit es ist, sagt der Stand. @param {string[]} roles wer heute kommt */
export const beginSquad = (server, office, name, roles) => ask(server, `${squadPath(office)}/starten`, { name, rollen: roles });
/** Wer schon startet, kommt noch. */
export const cancelSquad = (server, office) => ask(server, `${squadPath(office)}/abbrechen`, {});
export const retrySquad = (server, office, role) => ask(server, `${squadPath(office)}/nochmal`, { rolle: role });
/** Der Nutzer hat gesehen, wie es ausging. */
export const dismissSquad = (server, office) => ask(server, `${squadPath(office)}/gesehen`, {});
/** @returns `answer.ram_mb` je Rolle, `answer.ram_mb_sonst`, `answer.gespraeche` je Rolle, mit dem sie weitermachen würde */
export const squadOutlook = (server, office) => read(server, `${squadPath(office)}/bedarf`);

const slimPath = (office) => `bueros/${encodeURIComponent(office)}/schlank`;
/** Was eine Sitzung hier laden würde, was davon benutzt wurde und was an bleibt (Spec 8). */
export const lookSlim = (server, office) => read(server, slimPath(office));
/** @param {{an: boolean, bleibt: object, rollen: object[]}} choice ersetzt die ganze Auswahl */
export const chooseSlim = (server, office, choice) => ask(server, slimPath(office), choice);

const mediaPath = (office) => `bueros/${encodeURIComponent(office)}/mediathek`;
const noMedia = () => text("media.unread");
/** Bilder, Klänge und Filme eines Projekts (Spec 3.11). @param {string | null} mark `stand` der letzten Antwort; hat sich seitdem nichts geändert, ist `answer` `null` */
export const library = (server, office, mark) => read(server, `${mediaPath(office)}${mark ? `?stand=${encodeURIComponent(mark)}` : ""}`, noMedia);
/** Was im Raum davon zu sehen ist. */
export const mediaShelf = (server, office) => read(server, `${mediaPath(office)}/regal`, noMedia);
export const mediaDetails = (server, office, entry) => read(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}`, noMedia);
/** Wie ein Sprite aus seinen Bögen entsteht. */
export const mediaSprite = (server, office, entry) => read(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}/aufbau`, noMedia);
/** Womit sich ein Eintrag vergleichen lässt. @param {string | null} file eine seiner Dateien; `null` für ein ganzes Sprite */
export const mediaVersions = (server, office, entry, file) => read(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}/fassungen${file ? `?datei=${encodeURIComponent(file)}` : ""}`, noMedia);
/** Ein Sprite, wie es in diesem Commit war. */
export const earlierSprite = (server, office, entry, commit) => read(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}/fassungen/${encodeURIComponent(commit)}/aufbau`, noMedia);
/** Eine Datei daraus. */
export const earlierFile = (office, commit, file) => `/api/${mediaPath(office)}/fassungen/${encodeURIComponent(commit)}/dateien/${encodeURIComponent(file)}`;
/** Öffnet den Explorer und markiert diese Datei. */
export const revealFile = (server, office, entry, file) => ask(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}/zeigen`, { datei: file });
/** Der Nutzer hat diese Einträge so gesehen. @param {Record<string, string>} stamps je Kennung der `stempel` */
export const sawMedia = (server, office, stamps) => ask(server, `${mediaPath(office)}/gesehen`, { eintraege: stamps });
/** @param {{stempel: string, art: "gefaellt" | "aendern" | "offen", text?: string, stelle?: object | null}} verdict */
export const judgeEntry = (server, office, entry, verdict) => ask(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}/urteil`, verdict);
/** @param {Record<string, string>} marks je Kennung die `marke` des Urteils, das der Nutzer vor sich hat @returns `answer.abgeschickt` und `answer.offen`, je Kennungen */
export const sendVerdicts = (server, office, marks) => ask(server, `${mediaPath(office)}/urteile/abschicken`, { eintraege: marks });
/** Dieselbe Nachricht, zum Einfügen von Hand. @returns `answer.text` und `answer.person` */
export const wordVerdicts = (server, office, marks) => ask(server, `${mediaPath(office)}/urteile/text`, { eintraege: marks });
export const tickOffVerdicts = (server, office, marks) => ask(server, `${mediaPath(office)}/urteile/abhaken`, { eintraege: marks });
const groupPath = (office, group) => `${mediaPath(office)}/gruppen/${encodeURIComponent(group)}`;
/** Ohne Namen heißt die Gruppe wieder wie ihr Ordner. */
export const renameGroup = (server, office, group, name) => ask(server, `${groupPath(office, group)}/name`, { name });
export const hideGroup = (server, office, group) => ask(server, `${groupPath(office, group)}/ausblenden`, {});
export const showGroup = (server, office, group) => ask(server, `${groupPath(office, group)}/einblenden`, {});
/** Nimmt einen dazugenommenen Ordner aus der Liste. Dem Ordner geschieht nichts. */
export const removeGroup = (server, office, group) => ask(server, `${groupPath(office, group)}/entfernen`, {});
export const addMediaFolder = (server, office, folder) => ask(server, `${mediaPath(office)}/ordner`, { ordner: folder });

const namedPath = (office, file) => `bueros/${encodeURIComponent(office)}/genannt/${encodeURIComponent(file)}`;
/** Eine Datei, von der am Board die Rede ist (Spec 3.9). @returns `answer.eintrag`: ihr Eintrag in der Mediathek, `answer.aufnehmen`: ob sich ihr Ordner dazunehmen lässt; `gone`: Der Server kennt sie nicht (mehr) */
export async function exhibitStanding({ fetch }, office, file) {
  try {
    const answer = await fetch(`/api/${namedPath(office, file)}/stand`);
    return { answer: answer.ok ? await answer.json() : null, gone: answer.status === 404 };
  } catch {
    return { answer: null, gone: false };
  }
}
/** Nimmt den Ordner dieser Datei in die Mediathek. @returns `answer` wie bei `exhibitStanding` */
export const joinExhibit = (server, office, file) => ask(server, `${namedPath(office, file)}/aufnehmen`, {});
/** In welchen Karten und Fragen ein Eintrag der Mediathek vorkommt. */
export const mediaMentions = (server, office, entry) => read(server, `${mediaPath(office)}/eintraege/${encodeURIComponent(entry)}/genannt`, noMedia);

const tidyPath = (office) => `${mediaPath(office)}/aufraeumen`;
/** Sucht im ganzen Projekt nach Unbenutztem, Doppeltem und Fehlendem. Das dauert. */
export const tidyMedia = (server, office) => read(server, tidyPath(office), noMedia);
/** „Ist in Ordnung“: Der Fund kommt nicht wieder. */
export const settleFinding = (server, office, finding) => ask(server, `${tidyPath(office)}/${encodeURIComponent(finding)}/in-ordnung`, {});
export const unsettleFinding = (server, office, finding) => ask(server, `${tidyPath(office)}/${encodeURIComponent(finding)}/wieder`, {});

/** Welche Art von Projekt das ist und wer dafür gebraucht wird. Ohne Antwort gibt es keinen Vorschlag; eigene Rollen gehen trotzdem. */
export async function proposeTeam({ fetch }, office) {
  try {
    const answer = await fetch(`/api/${teamPath(office)}/vorschlag`);
    if (answer.ok) return await answer.json();
  } catch {
    // Ohne Verbindung sagt es gleich die Vorschau.
  }
  return { art: null, weil: null, leer: false, arten: [] };
}

/** Wie `ask`, aber nur lesen: Dafür braucht es kein Kennzeichen. */
async function read({ fetch }, path, unread = () => text("backups.unread")) {
  try {
    const answer = await fetch(`/api/${path}`);
    const content = await answer.json().catch(() => null);
    if (answer.ok) return { answer: content, trouble: null };
    return { answer: null, trouble: typeof content?.detail === "string" ? content.detail : unread() };
  } catch {
    return { answer: null, trouble: text("error.no_answer") };
  }
}

const gitPath = (office) => `bueros/${encodeURIComponent(office)}/git`;
const noGit = () => text("branches.unread");
/** Alle Branches, wie sie zum Hauptbranch stehen, und die letzten `count` Commits (Spec 3.4). */
export const branchesOf = (server, office, count) => read(server, `${gitPath(office)}?anzahl=${count}`, noGit);
/** Text und Dateien eines Commits. */
export const commitOf = (server, office, commit) => read(server, `${gitPath(office)}/commits/${encodeURIComponent(commit)}`, noGit);
/** Was er an einer Datei ändert. */
export const changeOf = (server, office, commit, path) => read(server, `${gitPath(office)}/commits/${encodeURIComponent(commit)}/aenderung?datei=${encodeURIComponent(path)}`, noGit);

/** Wo der Browser das Bild findet, wie es nach dem Commit aussieht. */
export const pictureOf = (office, commit, path) => `/api/${gitPath(office)}/commits/${encodeURIComponent(commit)}/bild?datei=${encodeURIComponent(path)}`;

/** Pull Requests und Prüfungen (Spec 3.16). Der Server wartet dafür höchstens alle zwei Minuten auf GitHub oder Forgejo. */
export const deskOf = (server, office) => read(server, `bueros/${encodeURIComponent(office)}/pull-requests`, () => text("desk.unread"));
/** Der Nutzer bestätigt den Server; `null` trennt. */
export const connectDesk = (server, office, address) => ask(server, `bueros/${encodeURIComponent(office)}/verbindung`, { adresse: address });
export const signInDesk = (server, office, token) => ask(server, `bueros/${encodeURIComponent(office)}/verbindung/token`, { token });

const numbersPath = (office) => `bueros/${encodeURIComponent(office)}/ablauf`;
const reformPath = (office, reform) => `${numbersPath(office)}/${encodeURIComponent(reform)}`;
/** Zahlen je fertiger Karte und die Änderungen am Ablauf (Spec 7). Jede der folgenden Antworten ist alles, wie es danach dasteht. */
export const numbersOf = (server, office) => read(server, numbersPath(office), () => text("numbers.unread"));
/** @param {object} wanted aus `wish` in `numbers.mjs` */
export const proposeReform = (server, office, wanted) => ask(server, numbersPath(office), wanted);
/** Übernimmt Meetings und Änderungen aus den Dateien von früher. Die bleiben, wie sie sind. */
export const takeOverReforms = (server, office) => ask(server, `${numbersPath(office)}/uebernehmen`, {});
export const addCase = (server, office, reform, words, value) => ask(server, `${reformPath(office, reform)}/faelle`, { text: words, wert: value });
/** @param {string} why leer: Er zählt wieder. */
export const leaveOut = (server, office, reform, id, why) => ask(server, `${reformPath(office, reform)}/faelle/${encodeURIComponent(id)}/zaehlt`, { grund: why });
export const addHint = (server, office, reform, words) => ask(server, `${reformPath(office, reform)}/hinweise`, { text: words });
/** Was ein Meeting vorschlug oder was gilt (Spec 6). @param {{art: "bestaetigen" | "ablehnen" | "beenden", was?: string, fuer?: string[], grund?: string}} wanted */
export const decideReform = (server, office, reform, wanted) => ask(server, `${reformPath(office, reform)}/entscheidung`, wanted);
const recurringPath = (office) => `bueros/${encodeURIComponent(office)}/wiederkehrend`;
/** Wiederkehrende Karten (Spec 3.9). Jede der folgenden Antworten ist alles, wie es danach dasteht. */
export const recurringOf = (server, office) => read(server, recurringPath(office), () => text("recurring.unread"));
export const addRecurring = (server, office, card) => ask(server, recurringPath(office), card);
/** Bei allen dreien nennen `seit` und `fassung`, welche der Nutzer vor sich hat: Ein altes Fenster ändert nie eine andere. */
export const changeRecurring = (server, office, number, card) => ask(server, `${recurringPath(office)}/${number}`, card);
export const pauseRecurring = (server, office, number, { seit, fassung }, pause) => ask(server, `${recurringPath(office)}/${number}/anhalten`, { an: pause, seit, fassung });
export const removeRecurring = (server, office, number, { seit, fassung }) => ask(server, `${recurringPath(office)}/${number}/entfernen`, { seit, fassung });

const rulesPath = (office) => `bueros/${encodeURIComponent(office)}/regeln`;
const rulePath = (office, number) => `${rulesPath(office)}/${encodeURIComponent(number)}`;
/** Die Arbeitsregeln (Spec 6). Jede der folgenden Antworten ist alles, wie es danach dasteht. */
export const guidelinesOf = (server, office) => read(server, rulesPath(office), () => text("rulebook.unread"));
/** @param {string[]} roles leer: für alle */
export const addGuideline = (server, office, words, roles) => ask(server, rulesPath(office), { text: words, fuer: roles });
/** @param {number} version `fassung`, die der Nutzer vor sich hat */
export const changeGuideline = (server, office, number, words, roles, version) => ask(server, rulePath(office, number), { text: words, fuer: roles, fassung: version });
/** @param {string[]} ids alle, die gelten, wie sie stehen sollen */
export const orderGuidelines = (server, office, ids) => ask(server, `${rulesPath(office)}/ordnen`, { reihenfolge: ids });
/** @param {object} wanted wie bei `decideReform` */
export const decideGuideline = (server, office, number, wanted) => ask(server, `${rulePath(office, number)}/entscheidung`, wanted);
/** @returns `answer.verlauf`, das Älteste zuerst */
export const guidelineStory = (server, office, number) => read(server, `${rulePath(office, number)}/verlauf`, () => text("rulebook.unread"));
const ruleFilesPath = (office) => `bueros/${encodeURIComponent(office)}/regeldateien`;
/** Was in den Dateien des Teams als Arbeitsregel steht (Spec 3.13). */
export const previewRules = (server, office) => read(server, ruleFilesPath(office), () => text("bringing.unread"));
/** @param {string} checksum `pruefsumme` aus der Vorschau: Es gilt nur, was der Nutzer gesehen hat. @param {{text: string, fuer: string[]}[]} rules */
export const bringRules = (server, office, checksum, rules) => ask(server, ruleFilesPath(office), { pruefsumme: checksum, regeln: rules });
/** Bestellt den Prüfer, der auswertet, was am Board steht. */
export const conveneMeeting = (server, office) => ask(server, `bueros/${encodeURIComponent(office)}/meeting`, {});
export const callOffMeeting = (server, office) => ask(server, `bueros/${encodeURIComponent(office)}/meeting/abbrechen`, {});
/** Was das letzte Meeting kostete und ob sich die letzten drei lohnten. */
export const worthOfMeetings = (server, office) => read(server, `bueros/${encodeURIComponent(office)}/meeting`, () => text("meeting.worth_unread"));
/** Der Nutzer will nicht seltener tagen. @param {number} after das letzte der drei, um die es ging. @returns `answer` wie bei `worthOfMeetings` */
export const keepMeetingPace = (server, office, after) => ask(server, `bueros/${encodeURIComponent(office)}/meeting/seltener/ablehnen`, { nach: after });

const backupPath = (office, name) => `bueros/${encodeURIComponent(office)}/sicherungen/${encodeURIComponent(name)}`;
/** Welche Sicherungen des Boards es gibt und wie es um sie steht (Spec 3.10). */
export const backups = (server, office) => read(server, `bueros/${encodeURIComponent(office)}/sicherungen`);
/** Was sich ändert, wenn dieses Büro dorthin zurückgeht. */
export const previewBackup = (server, office, name) => read(server, backupPath(office, name));
/** @param {number | null} change `aenderung` aus der Vorschau: Es gilt nur, was der Nutzer gesehen hat */
export const restoreBackup = (server, office, name, change) => ask(server, `${backupPath(office, name)}/wiederherstellen`, { aenderung: change });
/** @param {string | null} folder `null`: wieder der voreingestellte */
export const chooseBackupFolder = (server, folder) => ask(server, "sicherung/ordner", { ordner: folder });
export const copyIntoProject = (server, office, on) => ask(server, `bueros/${encodeURIComponent(office)}/kopie`, { an: on });
/** Wo der Browser die Kopie zum Lesen herunterlädt. @param {"md" | "json"} kind */
export const copyAddress = (office, kind) => `/api/bueros/${encodeURIComponent(office)}/board/kopie?art=${kind}`;

const movePath = (office) => `bueros/${encodeURIComponent(office)}/umzug`;
/** Was aus `AUFGABEN.md` und `BRETT.md` am Board würde (Spec 3.13). @param {{karten: object, absaetze: object}} wishes was der Nutzer daran anders will */
export const previewMove = (server, office, wishes) => ask(server, `${movePath(office)}/vorschau`, wishes);
/** @param {object} accepted die Wünsche mit `pruefsumme` und `aenderung` aus der Vorschau: Es gilt nur, was der Nutzer gesehen hat */
export const moveIn = (server, office, accepted) => ask(server, movePath(office), accepted);
/** Die Nachricht an die Leitung nach dem Übernehmen. @returns `answer.nachricht`, `answer.datei` */
export const moveLetter = (server, office) => read(server, `${movePath(office)}/nachricht`);

/** Wie es den Quellen geht und was schiefging (Spec 3.14). */
export const diagnosis = (server) => read(server, "diagnose");
/** Der Bericht zum Weitergeben, Wort für Wort wie er kopiert wird. */
export const diagnosisReport = (server) => read(server, "diagnose/bericht");

const cardPath = (office, number) => `bueros/${encodeURIComponent(office)}/karten/${number}`;
/**
 * Alles, was der Nutzer am Board tut (Spec 5). Jede Antwort ist die ganze Karte, wie sie danach aussieht.
 * @param {string} office Kennung des Büros
 */
export const boardOf = (server) => ({
  /** Alle Karten und Fragen, ohne Beschreibung, Kommentare und Verlauf. */
  load: (office) => read(server, `bueros/${encodeURIComponent(office)}/board`),
  /** Welche Karten die Wörter irgendwo enthalten, und wo. */
  search: (office, words) => read(server, `bueros/${encodeURIComponent(office)}/board/suche?wort=${encodeURIComponent(words)}`),
  card: (office, number) => read(server, cardPath(office, number)),
  commits: (office, number) => read(server, `${cardPath(office, number)}/commits`),
  /** @param {{titel: string, spalte: string, fuer: {name: string, person: string | null} | null}} card */
  create: (office, card) => ask(server, `bueros/${encodeURIComponent(office)}/karten`, card),
  /** @param {object} changes `fassung`, auf der sie beruhen, und die geänderten Texte */
  edit: (office, number, changes) => ask(server, cardPath(office, number), changes),
  /** Startet eine frische Sitzung für die Karte, in ihrem eigenen Ordner. */
  enlist: (office, number, anyway) => ask(server, `${cardPath(office, number)}/starten`, { trotzdem: anyway }),
  comment: (office, number, words) => ask(server, `${cardPath(office, number)}/kommentare`, { text: words }),
  /** @param {{spalte: string, vor?: number | null, nach?: number | null, grund?: string}} goal */
  move: (office, number, goal) => ask(server, `${cardPath(office, number)}/verschieben`, goal),
  prioritise: (office, number, priority) => ask(server, `${cardPath(office, number)}/prioritaet`, { prioritaet: priority }),
  /**
   * @param {"machen" | "spaeter" | "nein" | "offen"} decision `offen`: Der Nutzer hat doch noch nicht entschieden
   * @returns `answer.leitung`: ob sie davon weiß, `null`, wenn es sie nichts angeht
   */
  decide: (office, number, decision, words) => ask(server, `${cardPath(office, number)}/idee`, { entscheidung: decision, satz: words }),
  /** @param {{name: string, person: string | null} | null} meant `null`: Die Leitung verteilt sie */
  assign: (office, number, meant) => ask(server, `${cardPath(office, number)}/fuer`, { fuer: meant }),
  /** Eine verwaiste Karte geht an jemanden, der da ist. @param {string} person seine Kennung */
  passOn: (office, number, person) => ask(server, `${cardPath(office, number)}/weitergeben`, { an: person }),
  /**
   * @param {{nummer: number, fassung: number}} question
   * @param {string | null} reason warum, wenn daraus eine Entscheidung im Wissen wird, sonst `null`
   */
  answer: (office, { nummer, fassung }, words, reason = null) =>
    ask(server, `bueros/${encodeURIComponent(office)}/fragen/${nummer}/antwort`, { antwort: words, fassung, festhalten: reason !== null, grund: reason ?? "" }),
  /** Mehrere Wünsche in einem Text. @returns `answer.leitung`: ob sie davon weiß */
  commission: (office, words) => ask(server, `bueros/${encodeURIComponent(office)}/auftraege`, { text: words }),
  /** Zieht einen Auftrag zurück oder legt ihn ab; mit `gone` `false` steht er wieder da. */
  putAway: (office, number, gone) => ask(server, `bueros/${encodeURIComponent(office)}/auftraege/${number}/${gone ? "ausblenden" : "einblenden"}`, {}),
  /** @param {{art: string, titel: string, text: string, beleg: string, fuer: string[], ersetzt: number | null}} insight */
  note: (office, insight) => ask(server, `bueros/${encodeURIComponent(office)}/wissen`, insight),
  /** @param {"gilt" | "ueberholt"} validity */
  judge: (office, number, validity) => ask(server, `bueros/${encodeURIComponent(office)}/wissen/${number}/${validity}`, {}),
  /**
   * @param {{art: string, text: string, beleg: string, fuer: string[]}} observation
   * @returns `answer.neu`: `false`, wenn es schon jemand gemeldet hat
   */
  notice: (office, observation) => ask(server, `bueros/${encodeURIComponent(office)}/beitraege`, observation),
  /** Schließt einen Beitrag, nie ohne Grund. */
  settle: (office, number, reason) => ask(server, `bueros/${encodeURIComponent(office)}/beitraege/${number}/schliessen`, { grund: reason }),
  /** Was in den Dateien des Teams steht und noch nicht im Wissen. */
  takeOver: (office) => ask(server, `bueros/${encodeURIComponent(office)}/wissen/uebernehmen`, {}),
});

/** Zusammenführen auf Knopfdruck (Spec 3.4). */
export const mergeOf = (server) => {
  const path = (office, number) => `${cardPath(office, number)}/zusammenfuehren`;
  return {
    look: (office, number) => read(server, path(office, number), noGit),
    /** @returns `asks`: Es gibt keinen Prüfbefehl; mit `unchecked` geht es ohne */
    begin: (office, number, unchecked) => ask(server, path(office, number), { trotzdem: unchecked }),
    cancel: (office, number) => ask(server, `${path(office, number)}/abbrechen`, {}),
  };
};

/** Alte Branches aufholen lassen (Spec 3.4). Hereinholen tut es die Sitzung, der ein Branch gehört. */
export const catchUpOf = (server) => {
  const path = (office) => `bueros/${encodeURIComponent(office)}/git/aufholen`;
  return {
    /** @param {string[]} branches leer: alle, die es nötig haben */
    ask: (office, branches) => ask(server, path(office), { branches }),
    stop: (office) => ask(server, `${path(office)}/abbrechen`, {}),
  };
};

/** Die Merge-Schlange anhalten und weitermachen (Spec 3.4). */
export const queueOf = (server) => ({
  halt: (office) => ask(server, `bueros/${encodeURIComponent(office)}/schlange/anhalten`, {}),
  goOn: (office) => ask(server, `bueros/${encodeURIComponent(office)}/schlange/weiter`, {}),
});

/** Vorschläge für ein neues Büro. Ohne Antwort gibt es keine; einen Pfad einfügen geht trotzdem. */
export async function folders({ fetch }) {
  try {
    const answer = await fetch("/api/ordner");
    return answer.ok ? await answer.json() : { dialog: false, zuletzt: [] };
  } catch {
    return { dialog: false, zuletzt: [] };
  }
}

/** Ob hier schon einmal ein Büro offen war und was dafür da ist; `null`, wenn niemand antwortet. */
export async function beginning({ fetch }) {
  try {
    const answer = await fetch("/api/erster-start");
    return answer.ok ? await answer.json() : null;
  } catch {
    return null;
  }
}

/**
 * Beendet das Programm. Antwortet niemand, läuft es schon nicht mehr.
 * @returns {Promise<string | null>} was schiefging, als Satz
 */
export async function endProgram({ fetch, token }) {
  try {
    const answer = await fetch("/api/beenden", { method: "POST", headers: { "X-Officorama-Kennzeichen": token } });
    return answer.ok ? null : refusal(answer.status);
  } catch {
    return null;
  }
}

/** Alles, was sich einstellen lässt, samt Bereichen, Erklärungen und Voreinstellungen (ADR 0046). */
export const lookSettings = (server) => read(server, "einstellungen");
/** @param {unknown} value `null`: wieder die Voreinstellung */
export const chooseSetting = (server, key, value) => ask(server, `einstellungen/${encodeURIComponent(key)}`, { wert: value });
export const chooseSettingFor = (server, office, key, value) => ask(server, `bueros/${encodeURIComponent(office)}/einstellungen/${encodeURIComponent(key)}`, { wert: value });
/** Die Datei zum Mitnehmen. */
export const settingsAddress = "/api/einstellungen/datei";
/** @returns `answer.ausgelassen`: was daraus nicht gilt, und warum */
export const readInSettings = (server, content) => ask(server, "einstellungen/einlesen", content);
/** Die Sprache der Oberfläche, für diesen PC gemerkt. @param {"de" | "en"} language */
export const chooseLanguage = (server, language) => ask(server, "sprache", { sprache: language });

/** Diese Warnung kommt nicht wieder, bis es einen neuen Anlass gibt. */
export const acknowledge = (server, alert) => ask(server, `warnungen/${encodeURIComponent(alert)}/verstanden`, {});

/** Richtet, was am Board nicht zusammenpasst (Spec 11). */
export const fixFinding = (server, finding) => ask(server, `funde/${encodeURIComponent(finding)}/richten`, {});

const personPath = (person) => `personen/${encodeURIComponent(person)}`;
const officePath = (office) => `bueros/${encodeURIComponent(office)}`;

/** Legt eine Datei beim Büro ab. Was dort schon liegt, etwa weil danach etwas schiefging, geht kein zweites Mal hinaus. */
async function deposit(server, enclosure) {
  if (enclosure.stored) return null;
  const { name } = enclosure.file;
  let content;
  try {
    content = await enclosure.file.arrayBuffer();
  } catch {
    return text("enclosure.lost", { name });
  }
  const { answer, trouble } = await ask(server, `anhaenge?name=${encodeURIComponent(name.toWellFormed())}`, content);
  if (!trouble) enclosure.stored = answer.id;
  return trouble;
}

/** Zuerst die Anhänge, dann die Nachricht: Liegt einer nicht beim Büro, geht sie nicht hinaus. */
async function deliver(server, path, { text, enclosures }) {
  for (const enclosure of enclosures) {
    const trouble = await deposit(server, enclosure);
    if (trouble) return { answer: null, trouble };
  }
  return ask(server, `${path}/nachrichten`, { text, anhaenge: enclosures.map(({ stored }) => stored) });
}

/**
 * Schreibt einer Person. Zugestellt wird nach ihrem laufenden Schritt.
 * @param {{text: string, enclosures: import("./steering.mjs").Enclosure[]}} message
 * @returns `answer.id`
 */
export const writeTo = (server, person, message) => deliver(server, personPath(person), message);
/** Schreibt allen im Büro. @returns `answer.nachrichten` je Person, `answer.nicht_erreicht` */
export const writeToOffice = (server, office, message) => deliver(server, officePath(office), message);
export const withdraw = (server, person, letter) => ask(server, `${personPath(person)}/nachrichten/${encodeURIComponent(letter)}/zurueckziehen`, {});
/** Antwortet auf eine Rückfrage. @param {{gewaehlt: number[], text: string}[]} answers je Frage eine */
export const answerInquiry = (server, person, inquiry, answers) => ask(server, `${personPath(person)}/rueckfrage/${encodeURIComponent(inquiry)}`, { antworten: answers });

/**
 * Ein Text, von dem im Stand nur der Anfang steht, ganz.
 * @param {string} id Kennung aus `nachrichten`, `post` oder `commits_heute` dieser Person
 * @returns {Promise<{text: string | null, trouble: string | null}>}
 */
export const wholeText = (server, person, id) => readWhole(server, `/api/${personPath(person)}/texte/${encodeURIComponent(id)}`);

/**
 * Eine Nachricht aus dem Tagesverlauf ganz, auch eine von gestern.
 * @param {string} id Kennung aus `marken` oder `treffer`
 * @returns {Promise<{text: string | null, trouble: string | null}>}
 */
export const wholeMessage = (server, id) => readWhole(server, `/api/verlauf/nachrichten/${encodeURIComponent(id)}`);

async function readWhole({ fetch }, path) {
  try {
    const answer = await fetch(path);
    const content = await answer.json().catch(() => null);
    if (answer.ok && content) return { text: content.text, trouble: null };
    return { text: null, trouble: typeof content?.detail === "string" ? content.detail : text("text.unreadable") };
  } catch {
    return { text: null, trouble: text("error.no_answer") };
  }
}

/**
 * Eine Seite aus dem Gespräch mit einer Person.
 * @param {{vor?: string, nach?: string}} place eine Stelle aus einer früheren Seite; ohne kommt die neueste
 * @returns {Promise<{page: object | null, trouble: string | null}>}
 */
export async function talkWith({ fetch }, person, place) {
  try {
    const answer = await fetch(`/api/${personPath(person)}/gespraech?${new URLSearchParams(place)}`);
    const content = await answer.json().catch(() => null);
    if (answer.ok && content) return { page: content, trouble: null };
    return { page: null, trouble: typeof content?.detail === "string" ? content.detail : text("talk.unreadable") };
  } catch {
    return { page: null, trouble: text("error.no_answer") };
  }
}

/**
 * Die letzten beendeten Sitzungen einer Rolle, das Neueste zuerst.
 * @returns {Promise<{sessions: {id: string, titel: string, zeit: string, modell: string | null}[], trouble: string | null}>}
 */
export async function earlierSessions({ fetch }, office, role) {
  try {
    const answer = await fetch(`/api/${officePath(office)}/frueher?rolle=${encodeURIComponent(role)}`);
    const content = await answer.json().catch(() => null);
    if (answer.ok && content) return { sessions: content.sitzungen, trouble: null };
    return { sessions: [], trouble: typeof content?.detail === "string" ? content.detail : text("error.earlier_unreadable") };
  } catch {
    return { sessions: [], trouble: text("error.no_answer") };
  }
}

/**
 * Startet jemanden im Ordner des Büros.
 * @param {object} how
 * @param {string | null} how.session Kennung einer beendeten Sitzung, sonst beginnt sie neu
 * @param {{modell: string, aufwand: string}} how.model gilt nur für diesen Start
 * @param {string} how.task ihr erster Auftrag; leer, wenn sie auf den Nutzer warten soll
 */
export const startSession = (server, office, role, { session, model, anyway, task }) =>
  ask(server, `${officePath(office)}/sitzungen`, { rolle: role, fortsetzen: session, trotzdem: anyway, mit: model, auftrag: task });
/** Eigene Vorlagen für den ersten Auftrag. @param {{name: string, rolle: string, mit: object, auftrag: string}} template @param {string | null} before wie sie bisher heißt; `null`: eine neue */
export const saveTemplate = (server, office, template, before) => ask(server, `${officePath(office)}/vorlagen`, { ...template, bisher: before });
export const removeTemplate = (server, office, name) => ask(server, `${officePath(office)}/vorlagen/loeschen`, { name });
/** Merkt sich Modell und Aufwand für den nächsten Start. @param {string | null} role `null`: für alle im Büro */
export const chooseModel = (server, office, role, choice) => ask(server, `${officePath(office)}/modell`, { rolle: role, ...choice });
/** Ob eine Rolle Karten mitprüft, wenn der Tester nicht kann. */
export const chooseChecking = (server, office, role, along) => ask(server, `${officePath(office)}/mitpruefen`, { rolle: role, an: along });
/** Was auf dem Tisch einer eigenen Rolle steht. @param {string | null} outfit `null`: ein neutraler Tisch */
export const chooseOutfit = (server, office, role, outfit) => ask(server, `${officePath(office)}/ausstattung`, { rolle: role, ausstattung: outfit });
/** Jemand, der gegangen ist, kommt mit demselben Gespräch zurück. */
export const resumePerson = (server, person, anyway) => ask(server, `${personPath(person)}/fortsetzen`, { trotzdem: anyway });
/** Dasselbe mit einem früheren Gespräch. @param {string} talk seine Kennung */
export const reopenTalk = (server, person, talk, anyway) => ask(server, `${personPath(person)}/fortsetzen`, { trotzdem: anyway, gespraech: talk });
/** Ihre Karte ist abgegeben, sie macht weiter. @param {boolean} fresh mit leerem Kontext, sonst im selben Gespräch */
export const goOn = (server, person, fresh) => ask(server, `${personPath(person)}/weitermachen`, { frisch: fresh });
/** Was in diesem Büro nach jeder Karte geschieht. @param {{art: string, unter: number}} choice */
export const chooseAfterCard = (server, office, choice) => ask(server, `${officePath(office)}/nach-der-karte`, choice);
/** Feierabend: allen Bescheid geben. @param {{personen: string[], text: string, text_leitung: string, minuten: number, nach_hause: boolean, meeting: boolean}} plan */
export const beginEvening = (server, office, plan) => ask(server, `${officePath(office)}/feierabend`, plan);
/** „Doch weitermachen“, oder nur die Anzeige schließen, wenn alle weg sind. */
export const endEvening = (server, office) => ask(server, `${officePath(office)}/feierabend/ende`, {});
/** Das Meeting zum Feierabend fällt aus, auch mittendrin. Der Feierabend geht weiter. */
export const skipMeeting = (server, office) => ask(server, `${officePath(office)}/feierabend/meeting/ausfallen`, {});
/** Der Tagesabschluss. @param {string | null} day `null`: der neueste @returns `answer.tage`, `answer.abschluss` */
export const dayEnd = (server, office, day) => read(server, `${officePath(office)}/tagesabschluss${day ? `?tag=${day}` : ""}`, () => text("dayend.unread"));
/** Das Team vom letzten Tag kommt mit frischen Sitzungen, jeder mit seinem nächsten Schritt. */
export const carryOn = (server, office) => ask(server, `${officePath(office)}/weitermachen`, {});
/** @param {"mehr_zeit" | "schluss" | "ohne"} kind was mit jemandem geschieht, der den Abend aufhält */
export const chooseEvening = (server, person, kind) => ask(server, `${personPath(person)}/feierabend`, { art: kind });
/** Beendet ihre Sitzung, wenn dabei nichts verloren geht. */
export const sendHome = (server, person) => ask(server, `${personPath(person)}/nach-hause`, {});
/** Bittet jemanden, seine Übergabe zu schreiben. Danach sagt der Stand, was noch fehlt. */
export const askForHandover = (server, person, text) => ask(server, `${personPath(person)}/uebergeben`, { text });
export const cancelHandover = (server, person) => ask(server, `${personPath(person)}/uebergeben/abbrechen`, {});
/**
 * Startet eine frische Sitzung mit derselben Rolle. Die alte läuft ohne Rolle weiter.
 * @param {{anyway: boolean, model: {modell: string, aufwand: string} | null}} how `model`: `null` heißt wie die alte
 */
export const relieve = (server, person, { anyway, model }) => ask(server, `${personPath(person)}/abloesen`, { trotzdem: anyway, mit: model });
/** Holt das Fenster einer Sitzung nach vorn. @returns `answer.reiter`: ihr Name, wenn dort mehrere laufen, sonst `null` */
export const showWindow = (server, person) => ask(server, `${personPath(person)}/fenster`, {});
/** Versteckt das Terminal einer Sitzung, die im Hintergrund läuft. */
export const hideWindow = (server, person) => ask(server, `${personPath(person)}/verstecken`, {});
/** Hebt auf, was in ihrem Terminal markiert ist, und sonst nichts. */
export const clearMarking = (server, person) => ask(server, `${personPath(person)}/markierung/aufheben`, {});
/** @returns `answer.hintergrund`: ob neue Sitzungen ohne Fenster starten; `answer.versteckt`: wie viele gerade niemand sieht */
export const terminals = (server) => read(server, "terminals");
/** Wie neue Sitzungen ab jetzt starten. */
export const startInBackground = (server, wanted) => ask(server, "terminals", { hintergrund: wanted });
/** Alle auf einmal, auch die aus geschlossenen Büros. @param {"zeigen" | "verstecken"} command @returns `answer.anzahl` */
export const turnTerminals = (server, command) => ask(server, `terminals/${command}`, {});
/** Womit eine Sitzung aus dem Terminal das Board dazubekommt. @returns `answer.befehl` */
export const boardCommand = (server, person) => ask(server, `${personPath(person)}/board`, {});

/**
 * „Hold“ und „Weiter“. Ohne `person` und `office` gilt es für alle.
 * @param {"hold" | "weiter"} command
 * @returns bei mehreren `answer.personen` und `answer.nicht_erreicht`
 */
export const steer = (server, command, { person, office } = {}) =>
  ask(server, person ? `${personPath(person)}/${command}` : office ? `${officePath(office)}/${command}` : command, {});

/** Welche Version läuft, was neu ist und wie weit das Aktualisieren ist. */
export const lookVersions = (server) => read(server, "fassung");
/** @returns `answer.verloren`: Sätze, leer, wenn nichts verloren ginge */
export const lossesOfGoingBack = (server) => read(server, "fassung/zurueck");
export const lookForUpdates = (server) => ask(server, "fassung/nachsehen", {});
/** Das Büro schließt sich dabei einmal und kommt mit der neuen Version wieder. */
export const updateNow = (server, version) => ask(server, "fassung/aktualisieren", { version });
/** Diese Version meldet sich nicht mehr von selbst. */
export const putOffUpdate = (server, version) => ask(server, "fassung/spaeter", { version });
export const goBack = (server, version) => ask(server, "fassung/zurueck", { version });
/** Der Nutzer hat gelesen, wie es ausging. */
export const understoodUpdate = (server) => ask(server, "fassung/verstanden", {});
