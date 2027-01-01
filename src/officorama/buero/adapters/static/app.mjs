// Die Seite: verbindet Server, Büro, Karte und Leisten.

import { Presence } from "./absence.mjs";
import { acknowledge, adjustDispatch, answerInquiry, askForHandover, beginning, boardCommand, boardOf, callOffMeeting, cancelHandover, carryOn, chooseAfterCard, chooseLanguage, chooseModel, chooseSetting, chooseSettingFor, clearMarking, conveneMeeting, decideGuideline, decideReform, deskOf, earlierSessions, endProgram, giveNextCard, giveRole, goOn, hideWindow, keepMeetingPace, lookVersions, mediaShelf, mergeOf, queueOf, relieve, removeTemplate, reopenTalk, resumeDispatch, resumePerson, saveTemplate, sendHome, showWindow, startInBackground, startSession, steer, talkWith, terminals, turnTerminals, wholeMessage, wholeText, withdraw, worthOfMeetings, writeTo, writeToOffice } from "./actions.mjs";
import { chime, chimeOnce } from "./chime.mjs";
import { ChosenModels } from "./chosen-models.mjs";
import { remembered } from "./choice.mjs";
import { barWords } from "./evening.mjs";
import { Gate, stayConnected } from "./connection.mjs";
import { Desks } from "./desks.mjs";
import { create, once, say, translate, write } from "./dom.mjs";
import { find, waiting } from "./facts.mjs";
import { findHelper } from "./helpers.mjs";
import { Arrivals, forYou, others } from "./foryou.mjs";
import { Replies } from "./inquiry.mjs";
import { KnownBoards } from "./kanban.mjs";
import { wishOf } from "./keys.mjs";
import { Shelves } from "./media.mjs";
import { outcome } from "./minutes.mjs";
import { Offers } from "./moving.mjs";
import { Notices } from "./notices.mjs";
import { emptiness } from "./offices.mjs";
import { absenceStrip } from "./panels/absence.mjs";
import { backupsView } from "./panels/backups.mjs";
import { bringingView } from "./panels/bringing.mjs";
import { boardView, tasksView } from "./panels/boards.mjs";
import { branchesView } from "./panels/branches.mjs";
import { castingView } from "./panels/casting.mjs";
import { bottomBar } from "./panels/bottom.mjs";
import { personCard } from "./panels/card.mjs";
import { helperPanel } from "./panels/helper.mjs";
import { dayPanel } from "./panels/day.mjs";
import { officeEdit } from "./panels/edit.mjs";
import { endingQuestion, hiddenQuestion } from "./panels/ending.mjs";
import { diagnosisView } from "./panels/diagnosis.mjs";
import { everyone } from "./panels/everyone.mjs";
import { dayEndView } from "./panels/dayend.mjs";
import { eveningView } from "./panels/evening.mjs";
import { firstStart } from "./panels/first-start.mjs";
import { foundingView } from "./panels/founding.mjs";
import { forYouList } from "./panels/foryou.mjs";
import { ideasView } from "./panels/ideas.mjs";
import { loadView } from "./panels/load.mjs";
import { mediaView } from "./panels/media.mjs";
import { meetingBar, meetingList, minutesView } from "./panels/meeting.mjs";
import { movingView } from "./panels/moving.mjs";
import { numbersView } from "./panels/numbers.mjs";
import { openingForm } from "./panels/opening.mjs";
import { recurringView } from "./panels/recurring.mjs";
import { slimView } from "./panels/slim.mjs";
import { settingsView } from "./panels/settings.mjs";
import { updateStrip, versionPart } from "./panels/versions.mjs";
import { exhibitStage } from "./panels/exhibits.mjs";
import { spendingView } from "./panels/spending.mjs";
import { squadsView } from "./panels/squads.mjs";
import { startingDialog } from "./panels/starting.mjs";
import { officeTabs } from "./panels/tabs.mjs";
import { topBar } from "./panels/top.mjs";
import { GROUNDS } from "./panels/viewer.mjs";
import { welcomePage } from "./panels/welcome.mjs";
import { Place } from "./place.mjs";
import { letter } from "./casting.mjs";
import { leadOf, nearest } from "./roles.mjs";
import { buildingView } from "./room/building.mjs";
import { officeView } from "./room/office.mjs";
import { clock, names, sentence, windowTitle } from "./sentences.mjs";
import { callers } from "./squads.mjs";
import { leaderOf, meetingWords, toFront, vacancies } from "./starting.mjs";
import { moveIn, Preferences } from "./settings.mjs";
import { carriesFiles, crowd } from "./steering.mjs";
import { Reading } from "./talk.mjs";
import { language, speak, text } from "./texts.mjs";
import { memberOf } from "./room/helping.mjs";
import { followTheme } from "./theme.mjs";
import { Versions } from "./versions.mjs";

// Vor allem anderen: Die Sprache steht schon in der Seite, damit nichts erst in der falschen erscheint.
speak(document.documentElement.lang);
translate(document);

const element = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="kennzeichen"]').content;
const gate = new Gate();
const server = {
  async fetch(...request) {
    await gate.passed();
    return fetch(...request);
  },
  token,
};
const ended = new AbortController();
const place = new Place(remembered({ storage: () => localStorage, key: "buero" }));
const view = officeView(element("office"), {
  pick, pickHelper, open: openBoard, start: (role) => starting.open(office, role, state), browse, listen, meeting: showMeeting, middle: element("squads-middle"),
});
const building = buildingView(element("building"), enter);
const tabs = officeTabs(element("tabs"), element("building-tab"), element("edit"), { office: enter, building: () => step() });
const welcome = welcomePage(element("empty"), openingForm(server, enter), {
  look: () => beginning(server),
  part: (again) => firstStart(server, { again, speak: (next) => prefer("sprache", next), copy: (words) => navigator.clipboard.writeText(words), leave: (address) => location.assign(address) }),
});
const opening = openingForm(server, enter);
const edit = officeEdit(element("edit-list"), server, () => element("edit-list").hidePopover());
const bring = (person, text) => toFront({ copy: (words) => navigator.clipboard.writeText(words), showWindow: (id) => showWindow(server, id), isOwn: (id) => Boolean(find(state, id)?.person.terminal) }, person, text);
const reading = new Reading(remembered({ storage: () => localStorage, key: "gelesen" }));
const answering = {
  replies: new Replies(),
  send: (person, inquiry, answers) => answerInquiry(server, person, inquiry, answers),
  // Karte und „Für dich“ teilen sich die Auswahl. Bis zum nächsten Stand zeigte die andere sonst noch die alte.
  changed: () => {
    card.show(state, chosen);
    showForYou(state);
  },
};
const board = boardOf(server);
/** Die Karten holt die Seite selbst: Im Stand stehen nur Zahlen (ADR 0038). */
const boards = new KnownBoards(board.load, refresh);
/** Alle Fenster, in denen der Nutzer ein Modell wählt oder jemanden startet, teilen sich seine Wahl. Bis zum nächsten Stand zeigten die anderen sonst noch die alte. */
const models = new ChosenModels({ send: (...choice) => chooseModel(server, ...choice), now: () => performance.now(), changed: refresh });
const keepModel = (...choice) => models.choose(...choice);
/** Mit allem, was die Seite schon weiß und der Stand noch nicht sagt. */
const enriched = () => models.onto(boards.enrich(stand));

function refresh() {
  if (!stand) return;
  state = enriched();
  show();
}

/** Bilder, Filme und Klänge an Karten und Fragen. Auf der ganzen Seite spielt höchstens eins davon. */
const exhibits = exhibitStage({
  server,
  moving: () => preferences.get("bewegung"),
  refresh: (id) => boards.refresh(id),
  touched: (id) => shelves.forget(id),
  toLibrary(id, entry, press) {
    // Mit „Alle Büros“ gehört die Kachel vielleicht zu einem anderen Büro als dem, in dem der Nutzer steht.
    const [from, before, outside] = [over.name, seen.office.id, seen.outside];
    const back = from === "ideas" ? "exhibits.back_to_idea" : press.closest(".asking, .asked") ? "exhibits.back_to_question" : "exhibits.back_to_card";
    views.media.aim(entry, null, false, {
      words: () => text(back),
      go() {
        place.enter(before);
        place.step(outside);
        comeBack(from);
        press.focus({ preventScroll: true });
      },
    });
    if (id !== before) place.enter(id);
    reach("media");
  },
  openQuestion: (id, question, file) => openOnBoard(id, { question }, file),
});
/** Fragen vom Board: Aufgabenwand, offene Karte und „Für dich“ teilen sich, was der Nutzer angefangen hat. */
const boardQuestions = {
  exhibits,
  drafts: new Map(),
  reasons: new Map(),
  async answer(office, question, words, reason) {
    const result = await board.answer(office, question, words, reason);
    await boards.refresh(office);
    return result;
  },
  changed: () => {
    if (over?.name === "tasks") views.tasks.show(state, seen);
    showForYou(state);
  },
};
const card = personCard(element("card"), {
  close: () => choose(null),
  giveRole: (person, role) => giveRole(server, person, role),
  startOther: () => starting.open(office, vacancies(office)[0]?.role ?? leadOf(office), state),
  model: { choose: keepModel, copy: (text) => navigator.clipboard.writeText(text) },
  read: (person, text) => wholeText(server, person, text),
  relief: {
    ask: (person, text) => askForHandover(server, person, text),
    cancel: (person) => cancelHandover(server, person),
    start: (person, how) => relieve(server, person, how),
  },
  giveCard: (person) => giveNextCard(server, person),
  fresh: {
    goOn: (person, fresh) => goOn(server, person, fresh),
    reopen: (person, talk, anyway) => reopenTalk(server, person, talk, anyway),
  },
  home: { send: (person) => sendHome(server, person) },
  steering: {
    write: (person, message) => writeTo(server, person, message),
    withdraw: (person, letter) => withdraw(server, person, letter),
    steer: (person, command) => steer(server, command, { person }),
    resume: (person, anyway) => resumePerson(server, person, anyway),
    toFront: bring,
    hide: (person) => hideWindow(server, person),
    unmark: (person) => clearMarking(server, person),
    joining: { command: (person) => boardCommand(server, person), copy: (text) => navigator.clipboard.writeText(text) },
  },
  talking: {
    load: (person, where) => talkWith(server, person, where),
    saw(person) {
      if (!state || !reading.unread(state).has(person.id)) return;
      reading.see(person);
      show();
    },
  },
  answering,
  pickHelper,
  exhibits,
});
const helperCard = helperPanel(element("helper"), {
  close: () => chooseHelper(null),
  pick,
  load: (id) => fetchJson(`/api/helfer/${encodeURIComponent(id)}`),
});
const showTop = topBar(element, pick, () => reach("diagnosis"));
const showForYou = forYouList(element, {
  go: follow,
  nudge(person, text) {
    follow({ person });
    // Ist sie eben gegangen, gibt es kein Feld mehr.
    if (chosen === person) card.prepare(text);
  },
  ask(id, words) {
    cover(null);
    show();
    askLead(id, () => words);
  },
  toFront: bring,
  acknowledge: (id) => acknowledge(server, id),
  answering,
  boardQuestions,
  decide: (id, number, wanted, guideline) => (guideline ? decideGuideline : decideReform)(server, id, number, wanted),
  convene: (id) => conveneMeeting(server, id),
});
const showProgress = meetingBar(element("meeting-bar"), { pause: view.pause, skip: view.skip, read: () => toggle("minutes") });
const showNextMeeting = meetingList(element("meeting"), element("meeting-list"), { replay, read: () => reach("minutes"), convene: (id) => conveneMeeting(server, id), callOff: (id) => callOffMeeting(server, id), value: {
  look: (id) => worthOfMeetings(server, id), rarer: (id, rhythm) => chooseSettingFor(server, id, "meeting", rhythm), keep: (id, after) => keepMeetingPace(server, id, after),
} });
const all = everyone(element, { write: (id, message) => writeToOffice(server, id, message), steer: (command, id) => steer(server, command, { office: id }), turnTerminals: (command) => turnTerminals(server, command), meet,
  afterCard: (id, choice) => chooseAfterCard(server, id, choice),
  dispatch: { adjust: (id, choice) => adjustDispatch(server, id, choice), resume: (id) => resumeDispatch(server, id) },
});
const starting = startingDialog(element("start-list"), {
  server,
  earlier: (id, role) => earlierSessions(server, id, role),
  start: (id, role, how) => startSession(server, id, role, how),
  choose: keepModel,
  terminals: () => terminals(server),
  startInBackground: (wanted) => startInBackground(server, wanted),
  saveTemplate: (...template) => saveTemplate(server, ...template),
  removeTemplate: (...which) => removeTemplate(server, ...which),
  started: (role, trouble) => all.tell(trouble ? text("model.not_kept", { role, trouble }) : text("office.starts", { role }), !trouble),
});
const ending = endingQuestion(element("end-list"), { release: () => steer(server, "weiter"), end: closeOffice });
const hidden = hiddenQuestion(element("hidden-list"), { reveal: () => turnTerminals(server, "zeigen"), end });
const showBottom = bottomBar(element, { machine: () => toggle("load"), person: pick, office: enter });
/** Pull Requests und Prüfungen holt die Seite selbst, je verbundenem Büro und nur, solange jemand hinsieht. */
const desks = new Desks({
  ask: (id) => deskOf(server, id),
  now: () => performance.now(),
  visible: () => document.visibilityState === "visible",
  changed: () => over?.name === "git" && views.git.show(state, seen),
});

const versions = new Versions({
  ask: () => lookVersions(server),
  after: (step, milliseconds) => setTimeout(step, milliseconds),
  cancel: (timer) => clearTimeout(timer),
  reload: () => location.reload(),
  changed(facts) {
    showUpdate(facts);
    aboutVersion.see(facts);
  },
});
const showUpdate = updateStrip(element("update"), server, () => versions.see());
const aboutVersion = versionPart(server, () => versions.see());
versions.see();
/** Was sich über Büro oder Gebäude legen kann, je Kennung seines Elements. */
const views = {
  load: loadView(element("load"), { pick, close: () => toggle("load"), fetchHour: () => fetchJson("/api/last") }),
  tasks: tasksView(element("tasks"), { pick, close: () => toggle("tasks"), move: () => toggle("moving"), repeat: () => toggle("recurring"), kanban: { board, merge: mergeOf(server), queue: queueOf(server), refresh: (id) => boards.refresh(id), questions: boardQuestions, goThrough: () => toggle("ideas") } }),
  ideas: ideasView(element("ideas"), { board, refresh: (id) => boards.refresh(id), openBoard: () => toggle("tasks"), close: () => toggle("ideas"), exhibits }),
  board: boardView(element("board"), { pick, close: () => toggle("board"), knowledge: { board, refresh: (id) => boards.refresh(id) } }),
  day: dayPanel(element("day"), {
    pick,
    visit,
    close: () => toggle("day"),
    fetchDay: (day) => fetchJson(`/api/verlauf?tag=${day}`),
    search: (words) => fetchJson(`/api/verlauf/suche?wort=${encodeURIComponent(words)}`),
    read: (message) => wholeMessage(server, message),
  }),
  founding: foundingView(element("founding"), server, () => toggle("founding")),
  crew: castingView(element("crew"), {
    server,
    bringRules: () => toggle("bringing"),
    chooseModel: keepModel,
    close: () => toggle("crew"),
    copy: (words) => navigator.clipboard.writeText(words),
    ask(id) {
      cover(null);
      show();
      askLead(id, letter);
    },
    start(role) {
      // Wer kommt, soll im Raum zu sehen sein.
      cover(null);
      show();
      tabs.focus();
      starting.open(office, role, state, "", true);
    },
  }),
  bringing: bringingView(element("bringing"), {
    server,
    close: () => toggle("bringing"),
    done: openRules,
  }),
  squads: squadsView(element("squads"), server, () => toggle("squads")),
  evening: eveningView(element("evening"), { server, pick, close: () => toggle("evening"), copy: (words) => navigator.clipboard.writeText(words), read: () => toggle("dayend") }),
  dayend: dayEndView(element("dayend"), server, { close: () => toggle("dayend") }),
  numbers: numbersView(element("numbers"), server, () => toggle("numbers")),
  backups: backupsView(element("backups"), server, () => toggle("backups")),
  git: branchesView(element("git"), {
    server,
    desks,
    close: () => toggle("git"),
    openBoard: () => toggle("tasks"),
    ask(id, words) {
      cover(null);
      show();
      askLead(id, () => words);
    },
  }),
  moving: movingView(element("moving"), {
    server,
    close: () => toggle("moving"),
    copy: (words) => navigator.clipboard.writeText(words),
    ask(id, words, files) {
      cover(null);
      show();
      askLead(id, () => words, files);
    },
  }),
  recurring: recurringView(element("recurring"), server, () => toggle("recurring")),
  slim: slimView(element("slim"), server, () => toggle("slim")),
  settings: settingsView(element("settings"), server, {
    about: aboutVersion,
    close: () => toggle("settings"),
    noticeHint: () => notices.hint(),
    reach(view, id, adds) {
      const target = id ?? seen.office?.id;
      if (target) enter(target);
      // Die eigenen Vorlagen stehen im Fenster zum Starten.
      if (view === "git") views.git.aim();
      if (view === "starting") starting.open(office, vacancies(office)[0]?.role ?? leadOf(office), state);
      else toggle(view);
      if (adds) views[view].join();
    },
  }),
  diagnosis: diagnosisView(element("diagnosis"), server, { close: () => toggle("diagnosis"), copy: (words) => navigator.clipboard.writeText(words) }),
  media: mediaView(element("media"), {
    server,
    close: () => toggle("media"),
    copy: (words) => navigator.clipboard.writeText(words),
    bring,
    ground: remembered({ storage: () => localStorage, key: "bildgrund", choices: GROUNDS }),
    loud: (percent) => prefer("lautstaerke", percent),
    moving: () => preferences.get("bewegung"),
    touched(id) {
      shelves.forget(id);
      exhibits.forget(id);
    },
    toBoard: openOnBoard,
    ask(id, words, files) {
      cover(null);
      show();
      askLead(id, () => words, files);
    },
  }),
  minutes: minutesView(element("minutes"), { pick, close: () => toggle("minutes") }),
};
const offered = new Offers(remembered({ storage: () => localStorage, key: "angeboten" }));
const presence = new Presence(remembered({ storage: () => localStorage, key: "zuletzt-da" }));
const showAbsence = absenceStrip(element("absence"), {
  pick,
  visit,
  openDay: () => over?.name === "day" || toggle("day"),
  read: () => {
    presence.read(state.zeit);
    show();
    tabs.focus();
  },
  fetchAbsence: (since) => fetchJson(`/api/abwesenheit?seit=${encodeURIComponent(since)}`),
});
const shelves = new Shelves({
  ask: async (id) => (await mediaShelf(server, id)).answer,
  async load(address) {
    const image = Object.assign(new Image(), { src: address });
    return image.decode().then(() => image, () => null);
  },
  now: () => performance.now(),
  changed: showShelf,
});
const showSpending = spendingView(element("spending"));
/** Listen mit eigener Taste, je Kennung ihres Elements. */
const lists = { spending: "spending", forYou: "for-you-list" };
const arrivals = new Arrivals();
const notices = new Notices({
  Notification: window.Notification,
  locks: navigator.locks,
  clicked: () => navigator.userActivation.isActive,
  watched: () => document.visibilityState === "visible" && document.hasFocus(),
  open({ id: wanted }) {
    window.focus();
    // Inzwischen kann es beantwortet oder die Person gegangen sein: Dann sagt die Liste, was noch wartet.
    const target = forYou(state).find(({ id }) => id === wanted)?.target;
    if (target) return follow(target);
    closeList();
    element(lists.forYou).showPopover();
  },
});
/** Der Stand, wie ihn der Server schickt, und derselbe mit den Karten der Boards. */
let stand = null;
let state = null;
/** Wessen Karte offen ist. */
let chosen = null;
/** Wessen Karte stattdessen offen ist, wenn es die eines Helfers ist. */
let aide = null;
/** Welche Ansicht darüber liegt und worauf der Fokus vorher stand; `null`, wenn keine offen ist. */
let over = null;

/** Wo der Nutzer steht, aus `Place`. */
let seen = { office: null, outside: false };
/** Das letzte Ereignis unter dem Raum, je Sprache neu gesagt. */
let latest = () => "";
/** Das Büro, das zu sehen ist; `null` vor dem Gebäude und ohne Büro. */
let office = null;
/** Diese Knöpfe stehen von Anfang an da, haben aber erst mit dem ersten Stand etwas zu zeigen. Bis dahin sperrt sie `index.html`. */
const NEEDING_STATE = ["open-settings", "open-diagnosis", "spending-button"];

function show() {
  // Nach dem Schließen kann noch eine Antwort von vorher ankommen. Sie schriebe ihren Titel über „Büro geschlossen“.
  if (!state || ended.signal.aborted) return;
  for (const id of NEEDING_STATE) element(id).disabled = false;
  seen = place.look(state.bueros);
  office = seen.outside ? null : seen.office;
  if (!office?.personen.some(({ id }) => id === chosen)) chosen = null;
  if (!office || findHelper(state, aide)?.office !== office) aide = null;
  element("office").hidden = !office;
  element("event").hidden = !office;
  element("overview").hidden = false;
  element("open-day").hidden = state.bueros.length === 0;
  element("open-dayend").hidden = !office?.tagesabschluss;
  element("open-crew").hidden = !office;
  element("open-slim").hidden = !office;
  element("open-numbers").hidden = !office;
  element("open-backups").hidden = !office;
  showCallers(callers(office));
  element("evening-bar").hidden = !barWords(office);
  write(element("evening-bar"), barWords(office));
  // Vor dem Raum: Der Streifen nimmt ihm oben Platz weg.
  showAbsence(state, presence.look(state.zeit, document.visibilityState === "visible", Date.now()));
  showCount(waiting(state).length, others(state));
  write(element("clock"), text("time.clock", { time: clock(state.zeit) }));
  desks.look(state.bueros);
  answering.replies.keep(state);
  // Zuerst die Karte: Sie bestimmt, wie viel Platz der Raum hat.
  card.show(state, chosen);
  helperCard.show(state, aide);
  const unread = reading.unread(state);
  // Wer das Ende des Gesprächs vor sich hat, sieht die Antwort gleich selbst.
  if (card.watching()) unread.delete(chosen);
  if (office) {
    view.show(office, state.zeit, unread);
    showShelf();
    // Liegt etwas darüber oder ist das Fenster verdeckt, sieht niemand das Regal.
    if (office.gefunden && !over && document.visibilityState === "visible") shelves.look(office.id);
  }
  else view.leave();
  if (seen.outside) building.show(state);
  else building.hide();
  const empty = emptiness(state);
  if (empty) welcome.show(empty, state.zeit);
  else welcome.hide();
  tabs.show(state, office?.id ?? null);
  view.select(aide ? memberOf(aide) : chosen);
  starting.show(state);
  showTop(state, office);
  showForYou(state);
  showNextMeeting(office, preferences.get("bewegung"));
  all.show(state, office);
  if (over) views[over.name].show(state, seen);
  exhibits.settle();
  showSpending(state, seen);
  showBottom(state, seen, { selected: chosen, loadOpen: over?.name === "load", unread });
  // Nur wenn der Nutzer gerade nichts anderes offen hat. Sonst wartet es bis dahin.
  if (!over && !chosen && !aide && !seen.outside && !document.querySelector(":popover-open") && offered.isDue(office)) toggle("moving");
}

/** Was im Bücherregal steht. Ohne den Ordner des Büros ist dort nichts zu holen. */
function showShelf() {
  if (office) view.fill(office.gefunden ? shelves.of(office.id) : null);
}

/** Ein Klick auf das Regal oder auf ein Bild darauf. @param {string | null} entry */
function browse(entry) {
  views.media.aim(entry);
  reach("media");
}

/** Zeigt am Board eine Karte oder eine Frage. @param {string} id Büro @param {{card?: number, question?: object}} what @param {string | null} [file] diese Datei gleich offen */
function openOnBoard(id, { card: number, question }, file = null) {
  closeList();
  if (office?.id !== id) enter(id);
  if (over?.name !== "tasks") toggle("tasks");
  if (question) views.tasks.showQuestion(question, file);
  else views.tasks.openCard(number);
}

/** Ein Klick auf den Plattenspieler. Von selbst spielt er nichts. */
function listen() {
  views.media.aim(null, "klang");
  reach("media");
}

/** Ein festes Team startet man oben in der Leiste, in einem leeren Büro mitten im Raum. */
function showCallers({ bar, middle, note }) {
  const pressed = [element("squads-bar"), element("squads-middle")].includes(document.activeElement);
  const [big, before] = [element("squads-middle"), element("squads-middle").textContent];
  element("squads-bar").hidden = !bar;
  big.hidden = !middle;
  write(element("squads-bar"), bar);
  write(big.children[0], middle);
  write(big.children[1], note);
  if (big.textContent !== before) view.makeRoom();
  // Kommt der Erste, wechselt der Knopf seinen Platz. Der Fokus geht mit.
  if (pressed && !over) element(middle ? "squads-middle" : "squads-bar").focus({ preventScroll: true });
}

/** „Weitermachen“ mitten im Raum. Geht es nicht, steht der Grund im Tagesabschluss. */
async function resumeTeam() {
  const where = office.id;
  const { trouble } = await carryOn(server, where);
  if (!trouble || office?.id !== where) return;
  if (over?.name !== "dayend") toggle("dayend");
  views.dayend.tell(trouble);
}

/** Öffnet oder schließt eine Ansicht. Ist schon eine andere offen, löst sie die ab. */
function toggle(name) {
  if (!state) return;
  if (name === "moving") offered.made(office);
  const before = over;
  cover(before?.name === name ? null : { name, back: before?.back ?? document.activeElement });
  views[over?.name]?.open?.();
  show();
  if (over) {
    if (office && !before) enlarge(element(name), view.centreOf(name));
    element(name).focus({ preventScroll: true });
  } else if (before.back.checkVisibility()) before.back.focus({ preventScroll: true });
  else tabs.focus();
}

/** Die Ansicht „Team“, gleich bei den Arbeitsregeln. @param {string} [words] was dort steht */
function openRules(words) {
  toggle("crew");
  views.crew.aim(words);
}

/** Ein Klick im Raum auf eine Tafel oder das Glas mit den Ideen. */
function openBoard(board) {
  if (board === "rules") openRules();
  else toggle(board);
}

/** Zurück zu einer Ansicht, von der aus der Nutzer nur kurz woanders war: Anders als bei `toggle` fängt sie nicht neu an. */
function comeBack(name) {
  cover({ name, back: over.back });
  show();
  element(name).focus({ preventScroll: true });
}

/** Eine Tafel wächst von dort, wo sie im Raum hängt. */
function enlarge(panel, centre) {
  if (!centre || !preferences.get("bewegung")) return;
  panel.style.transformOrigin = centre.map((value) => `${value}px`).join(" ");
  panel.animate([{ scale: 0.2, opacity: 0 }, { scale: 1, opacity: 1 }], { duration: 240, easing: "cubic-bezier(0.2, 0.7, 0.3, 1)" });
}

/**
 * Legt eine Ansicht über Büro oder Gebäude oder nimmt sie weg. Beide behalten ihre Größe, werden aber nicht gezeichnet.
 * @param {{name: string, back: Element} | null} next welche und worauf der Fokus stand; `null` nimmt sie weg
 */
function cover(next) {
  if (over && over.name !== next?.name) views[over.name].leave?.();
  over = next;
  element("stage").classList.toggle("covered", over !== null);
  for (const part of [view, building]) part.setCovered(over !== null);
  for (const each of Object.keys(views)) element(each).hidden = each !== over?.name;
}

/** Wie viele warten, sieht man auch in der Taskleiste. Als fertige Datei vom Server, denn die Seite darf keine eigenen Bilder einsetzen (ADR 0002). */
function showCount(count, more) {
  document.title = windowTitle(count, more);
  const address = count ? `/symbol/${count}.svg` : "/static/icon.svg";
  const icon = document.querySelector('link[rel="icon"]');
  if (icon.getAttribute("href") !== address) icon.setAttribute("href", address);
}

function choose(id) {
  const before = chosen;
  chosen = id;
  aide = null;
  show();
  if (chosen) card.focus();
  else if (before) (over ? views[over.name] : view).focus(before);
}

/** Die Karte eines Helfers steht dort, wo sonst die einer Person steht. */
function chooseHelper(id) {
  const before = aide;
  const sender = before && findHelper(state, before)?.person;
  aide = id;
  chosen = null;
  show();
  if (aide) helperCard.focus();
  // Wer schon fertig ist oder nur kurz da war, hat kein Schild im Raum.
  else if (before) view.focus(memberOf(before), sender?.id);
}

function pickHelper(id) {
  const found = state && findHelper(state, id);
  if (!found) return;
  if (found.office !== office) go(found.office.id);
  chooseHelper(id);
}

/** Öffnet die Karte, auch wenn die Person in einem anderen Büro sitzt. */
function pick(id) {
  const found = state && find(state, id);
  if (!found) return;
  if (found.office !== office) go(found.office.id);
  choose(id);
}

/** Führt zu dem, worum es in „Für dich“ geht, und nimmt weg, was davor liegt. */
function follow({ person, office: place, crew, tasks, ideas, requests, media, numbers, backups, diagnosis }) {
  closeList();
  if (diagnosis) return reach("diagnosis");
  if (backups) {
    // Vor dem Gebäude gibt es die Ansicht nicht; die Sicherungen gelten aber für alle Büros zusammen.
    if (!office && seen.office) enter(seen.office.id);
    return reach("backups");
  }
  if (place) enter(place);
  else {
    cover(null);
    pick(person);
  }
  if (crew) openRules();
  if (tasks) toggle("tasks");
  if (ideas) toggle("ideas");
  if (numbers) {
    views.numbers.aim(numbers);
    toggle("numbers");
  }
  if (requests) {
    views.git.aim();
    toggle("git");
    return;
  }
  if (media) {
    views.media.aim(null, null, true);
    toggle("media");
  }
}

/** Eine offene Liste läge sonst über dem, was der Nutzer sehen will. */
function closeList() {
  document.querySelector(":popover-open")?.hidePopover();
}

/** Der Nutzer liest die Nachricht an die Leitung und schickt sie selbst ab. @param {(office: object) => string} words @param {File[]} files hängen daran */
function askLead(id, words, files = []) {
  const place = state.bueros.find((each) => each.id === id);
  if (!place) return;
  const leader = leaderOf(place);
  closeList();
  if (!leader) return starting.open(place, leadOf(place), state, place.rollen.some(({ name }) => name === leadOf(place)) ? text("office.leader_missing") : text("office.leader_none"));
  pick(leader.id);
  card.prepare(words(place), files);
}

/** Wo es einen Ablauf gibt, leitet der Prüfer das Meeting am Board. Sonst fragt die Leitung herum. */
function meet(id) {
  if (state.bueros.find((each) => each.id === id)?.team?.meeting) return conveneMeeting(server, id);
  askLead(id, meetingWords);
  return null;
}

/** Ein eben eröffnetes Büro erscheint mit dem nächsten Stand. */
function go(id) {
  closeList();
  place.enter(id);
}

/** Geht in ein Büro. Liegt eine Ansicht darüber, geht sie weg: Sonst sähe man es nicht. */
function enter(id) {
  go(id);
  cover(null);
  show();
  tabs.focus();
}

/** Zeigt ein anderes Büro, ohne eine offene Ansicht wegzunehmen. */
function visit(id) {
  if (!state?.bueros.some((each) => each.id === id)) return;
  go(id);
  show();
}

/** Vor das Gebäude und wieder hinein. Unter einer Ansicht hervor geht es immer vor das Gebäude. */
function step(outside) {
  const [before, covered] = [office, over !== null];
  closeList();
  place.step(covered || outside);
  cover(null);
  show();
  if (before === office && !covered) return;
  if (office) tabs.focus();
  else building.focus(seen.office?.id);
}

/** Öffnet eine Ansicht aus einer Liste heraus; die läge sonst darüber. */
function reach(name) {
  closeList();
  if (over?.name !== name) toggle(name);
}

/** Das letzte Meeting noch einmal. Liegt eine Ansicht darüber, geht sie weg: Sonst sähe man es nicht. */
function replay() {
  closeList();
  if (over) toggle(over.name);
  view.replay();
}

/** @param {object | null} status wie weit es ist @param {object | null} ended sein Rückblick, wenn es gerade zu Ende ging */
function showMeeting(status, ended) {
  const using = element("meeting-bar").contains(document.activeElement);
  showProgress(status);
  // Mit der Leiste verschwinden ihre Knöpfe. Der Fokus geht dorthin, wo man es wieder ansehen kann.
  if (!status && using) element("meeting").focus({ preventScroll: true });
  if (ended) showLatest(state.zeit, () => outcome(ended));
}

function showEvent(event) {
  view.tell(event);
  building.tell(event);
  const known = state;
  if (sentence(event, names(known)) !== null) showLatest(event.zeit, () => sentence(event, names(known)));
}

function showLatest(time, words) {
  latest = () => `${clock(time)} ${words()}`;
  write(element("event"), latest());
}

function showConnection(connected) {
  if (!connected) {
    presence.leave();
    preferences.forget();
  }
  say(element("connection"), { text: connected ? "bar.connected" : "bar.disconnected" });
  element("connection").classList.toggle("lost", !connected);
  versions.connection(connected);
}

async function fetchJson(path) {
  const response = await server.fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

/** Was für dieses Fenster gilt. Schalter in der Leiste und die Ansicht „Einstellungen“ ändern dasselbe (ADR 0046). */
const first = JSON.parse(document.querySelector('meta[name="einstellungen"]').content);
const setMoving = (on) => [view, building, views.media, exhibits].forEach((part) => part.setMoving(on));
const preferences = new Preferences({
  first,
  save: (key, value) => (key === "sprache" ? chooseLanguage(server, value) : chooseSetting(server, key, value)),
  apply: (key, value) => CHANGES[key]?.(value),
});
const chooseTheme = followTheme(matchMedia("(prefers-color-scheme: dark)"), preferences.get("helligkeit"), (theme, choice) => {
  document.documentElement.dataset.theme = theme;
  element("theme").elements.helligkeit.value = choice;
  for (const part of [view, building, welcome]) part.setTheme(theme);
});
/** Je Einstellung, was sich auf der Seite ändert, gleich woher die Änderung kommt. */
const CHANGES = {
  helligkeit: chooseTheme,
  // Das Büro bewegt sich auch, wenn das System `prefers-reduced-motion` meldet: Der PC des Nutzers tut das immer,
  // und Bewegung ist hier der Inhalt. Ruhig stellt es nur diese Einstellung.
  bewegung(on) {
    element("motion").elements.bewegung.value = on ? "an" : "aus";
    setMoving(on);
    if (state) show();
  },
  ton(on) {
    element("sound").elements.ton.value = on ? "an" : "aus";
  },
  mitteilungen: (on) => notices.turn(on),
  lautstaerke: (percent) => [views.media, exhibits].forEach((part) => part.setVolume(percent)),
  sprache(next) {
    speak(next);
    document.documentElement.lang = language();
    element("language").elements.sprache.value = language();
    translate(document);
    write(element("event"), latest());
    // Was der Server dazu sagt, kommt in der neuen Sprache.
    versions.see();
    if (state) show();
  },
};
CHANGES.bewegung(preferences.get("bewegung"));
CHANGES.ton(preferences.get("ton"));
CHANGES.lautstaerke(preferences.get("lautstaerke"));
CHANGES.mitteilungen(preferences.get("mitteilungen"));
navigator.permissions.query({ name: "notifications" }).then((permission) => permission.addEventListener("change", () => {
  notices.settle();
  show();
}));
element("language").elements.sprache.value = language();

async function prefer(key, value) {
  const trouble = await preferences.set(key, value);
  if (trouble) all.tell(trouble);
}

element("theme").addEventListener("change", ({ target }) => prefer("helligkeit", target.value));
element("motion").addEventListener("change", ({ target }) => prefer("bewegung", target.value === "an"));
element("language").addEventListener("change", ({ target }) => prefer("sprache", target.value));
element("sound").addEventListener("change", ({ target }) => {
  prefer("ton", target.value === "an");
  // Gleich zu hören, wie er klingt.
  if (target.value === "an") chime();
});
if (first.umzug) moveIn(() => localStorage, preferences);

// Die Vorführung neben einem echten Büro: Von hier geht es dorthin zurück, und es läuft weiter.
const back = document.querySelector('meta[name="zurueck"]').content;
element("visit").hidden = !back;
element("end").hidden = Boolean(back);
if (back) element("leave-visit").href = back;

element("opening-list").append(say(create("h2"), { text: "bar.open" }), opening.root);
/** Die Listen hängen unter ihrem Knopf, aber nie über dem Rand. */
for (const [list, press, open] of [
  ["opening-list", element("open"), () => opening.refresh(state?.zeit ?? "")],
  ["edit-list", element("edit"), () => edit.open(office)],
  ["everyone-list", element("everyone"), all.open],
  ["meeting-list", element("meeting"), () => {}],
]) {
  element(list).addEventListener("beforetoggle", ({ newState }) => {
    if (newState !== "open") return;
    open();
    element(list).style.setProperty("--left", `${press.getBoundingClientRect().left}px`);
  });
}

addEventListener("keydown", (event) => {
  const wish = wishOf(event, {
    typing: event.target.matches?.('input:not([type="radio"], [type="range"]), textarea, select') ?? false,
    covered: document.querySelector(":popover-open") !== null,
  });
  if (wish?.building) step();
  if (lists[wish?.view]) {
    if (state) element(lists[wish.view]).togglePopover();
  } else if (wish?.view) {
    closeList();
    toggle(wish.view);
  }
  if (wish?.close) {
    // Was zuoberst liegt, geht zuerst: großes Gespräch, Karte, Ansicht, Gebäude.
    if (chosen && card.reduce()) card.focus();
    else if (chosen) choose(null);
    else if (aide) chooseHelper(null);
    else if (over) toggle(over.name);
    else step(false);
  }
  const person = office?.personen[wish?.person];
  if (person) choose(person.id);
});

// Neben einem Feld losgelassen, zeigte der Browser die Datei an, und das Büro wäre weg.
for (const kind of ["dragover", "drop"]) {
  addEventListener(kind, (event) => {
    if (event.defaultPrevented || !carriesFiles(event.dataTransfer)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "none";
  });
}

element("open-day").addEventListener("click", () => toggle("day"));
element("open-crew").addEventListener("click", () => toggle("crew"));
element("open-slim").addEventListener("click", () => toggle("slim"));
element("open-settings").addEventListener("click", () => toggle("settings"));
element("open-numbers").addEventListener("click", () => toggle("numbers"));
element("open-backups").addEventListener("click", () => toggle("backups"));
element("open-diagnosis").addEventListener("click", () => toggle("diagnosis"));
element("squads-bar").addEventListener("click", () => toggle("squads"));
element("squads-middle").addEventListener("click", ({ currentTarget }) => (callers(office).resumes ? once(currentTarget, resumeTeam) : toggle("squads")));
element("open-dayend").addEventListener("click", () => toggle("dayend"));
element("evening-bar").addEventListener("click", () => toggle("evening"));
element("found").addEventListener("click", () => toggle("founding"));

element("end").addEventListener("click", () => {
  const held = state ? crowd(state).held : [];
  if (held.length) ending.ask(state, held);
  else closeOffice();
});

/** Was niemand sieht, soll nicht unbemerkt weiterlaufen. */
async function closeOffice() {
  const { answer } = await terminals(server);
  if (answer?.versteckt) hidden.ask(answer.versteckt);
  else end();
}

async function end() {
  element("end").disabled = true;
  gate.shut();
  // Nur diese eine Anfrage geht noch hinaus.
  const trouble = await endProgram({ fetch: (...request) => fetch(...request), token });
  element("end").disabled = false;
  if (trouble === null) return showEnd();
  gate.open();
  // Kein fester Text mehr: Beim Umschalten bliebe sonst nicht stehen, was schiefging.
  delete element("connection").dataset.text;
  element("connection").textContent = trouble;
  element("connection").classList.add("lost");
}

/** In einem gewöhnlichen Browserfenster darf `close` oft nicht schließen. Dann bleibt stehen, dass Schluss ist. */
function showEnd() {
  ended.abort();
  versions.end();
  notices.turn(false);
  setMoving(false);
  // Ein Klang aus der Mediathek liefe sonst weiter.
  if (over) cover(null);
  for (const part of document.querySelectorAll("header, main, footer")) part.hidden = true;
  element("ended").hidden = false;
  element("ended").focus();
  showCount(0, {});
  document.title = text("end.title");
  close();
}

stayConnected(
  {
    async loadState() {
      const next = await fetchJson("/api/stand");
      // Danach öffnet sie den Strom, und auch der ist eine Anfrage.
      await gate.passed();
      return next;
    },
    openStream: () => new EventSource("/api/strom"),
    wait: (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds)),
  },
  {
    showState(next) {
      stand = next;
      models.see(next);
      state = enriched();
      preferences.see(next.einstellungen);
      show();
      const fresh = arrivals.fresh(state);
      if (fresh.length && preferences.get("ton")) chimeOnce();
      if (fresh.length) notices.tell(forYou(state).filter(({ id, urgent }) => urgent && fresh.includes(id)));
    },
    showEvent,
    showConnection,
  },
  ended.signal,
);
