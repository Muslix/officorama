// „Für dich“ (Spec 11): was in allen Büros auf den Nutzer wartet, aus dem Stand abgeleitet. Reine Logik.

import { since } from "./amounts.mjs";
import { find } from "./facts.mjs";
import { byLead } from "./ruling.mjs";
import { lookThere } from "./steering.mjs";
import { text as said } from "./texts.mjs";

const KINDS = {
  frage: { kind: "foryou.question", empty: "foryou.question_empty" },
  freigabe: { kind: "foryou.approval", empty: "foryou.approval_empty" },
  terminal: { kind: "foryou.terminal", empty: null },
  aufgabe: { kind: "foryou.task", empty: "foryou.task_empty" },
  ideen: { kind: "foryou.ideas", empty: null },
  pull_requests: { kind: "foryou.pull_requests", empty: null },
  mediathek: { kind: "foryou.media", empty: null },
  regel: { kind: "foryou.rule", empty: null },
  arbeitsregel: { kind: "foryou.guideline", empty: null },
  meeting: { kind: "foryou.meeting", empty: null },
  warnung: { kind: "foryou.warning", empty: null },
  fund: { kind: "foryou.finding", empty: null },
};
/** Was der Knopf an einem Fund der Wachrunde tut (Spec 11). */
const FIXES = {
  schon_im_hauptbranch: "foryou.fix_merged",
  ohne_session: "foryou.fix_gone",
  liegt: "foryou.fix_idle",
  antwort_unterwegs: "foryou.fix_undelivered",
  wartet_auf_ausgeblendetes: "foryou.fix_hidden",
  uebergabe_alt: "foryou.fix_outdated",
};
/** So beginnt die Kennung der Warnung, dass eine gute Sicherung fehlt. */
const BACKUP = "sicherung:";
/** So beginnt die Kennung der Warnung, dass der Hauptbranch auf dem Server rot ist. */
const BROKEN = "hauptbranch:";
const IDEAS = "ideen";
const REQUESTS = "pull_requests";
const MEDIA = "mediathek";
/** Eine Änderung aus einem Meeting (Spec 6). */
const RULE = "regel";
/** Eine Arbeitsregel, die die Leitung vorschlägt. */
const GUIDELINE = "arbeitsregel";
const MEETING = "meeting";
/** Was am Board nicht zusammenpasst. */
const FINDING = "fund";
/** Neue Ideen, Bilder, Pull Requests, alles um ein Meeting und was am Board nicht zusammenpasst eilen nicht, niemand steht deshalb still: kein Ton, kein Bernstein. */
const LEISURE = [IDEAS, REQUESTS, MEDIA, RULE, GUIDELINE, MEETING, FINDING];
/** So beginnt die Kennung der Meldung, dass das Büro beim vorigen Mal abstürzte. */
const CRASH = "absturz:";
/** So lange nach dem Öffnen lernt die Seite erst, was schon da ist: Die Quellen melden sich nacheinander. */
const SETTLING = 30_000;

/** Alle Einträge in der Reihenfolge des Servers, das Älteste zuerst. */
export function forYou(state) {
  return state.fuer_dich.map((notice) => entry(notice, state));
}

function entry({ id, art, buero, person, text, seit, vorschlag, an, einzeln = [], nummer = null, regel = null, fund = null }, state) {
  const found = person && find(state, person);
  const office = state.bueros.find((each) => each.id === buero);
  const { kind, empty } = KINDS[art];
  const onBoard = (nummer !== null && art !== RULE && art !== GUIDELINE && office?.kanban?.fragen.find((each) => each.nummer === nummer && each.antwort === null)) || null;
  const toLead = Boolean(office) && an === "leitung";
  const inquiry = (art === "frage" && found?.person.rueckfrage) || null;
  return {
    id,
    kind: said(kind),
    warning: art === "warnung",
    /** Ideen, Bilder und Pull Requests haben Zeit, bis der Nutzer Lust darauf hat. */
    urgent: art !== "warnung" && !LEISURE.includes(art),
    // Was den ganzen PC oder das Konto betrifft, gehört zu keinem Büro.
    name: found ? found.person.name : (office?.name ?? said("office.all")),
    office: found && state.bueros.length > 1 ? found.office.name : "",
    since: since(seit, state.zeit),
    // Die Frage steht dann bei ihren Antworten.
    text: inquiry ? "" : text || (empty ? said(empty) : ""),
    inquiry,
    /** Steht eine Warnung für mehrere, je eine Zeile. */
    parts: einzeln,
    /** Was auf dem Knopf steht, der sie aufklappt. */
    unfold: said(art === REQUESTS || art === FINDING ? "foryou.each" : "foryou.pairs"),
    /** Was auf dem Knopf steht, der einen Fund richtet. */
    fix: fund?.knopf ? said(FIXES[fund.art]) : "",
    /** Der Knopf, der ihn für erledigt erklärt; leer, wo es nichts zu verstehen gibt. */
    dismiss: art === "warnung" ? said("foryou.understood") : art === FINDING ? said("foryou.fine") : "",
    /** Eine Frage am Board. Ein Klick genügt. */
    onBoard: onBoard && { office: buero, question: onBoard },
    /** Eine Änderung zum Entscheiden, siehe `ruling.mjs`. */
    ruling: regel && office ? { office: buero, number: nummer, change: regel.was, roles: regel.fuer, measured: regel.gemessen, byLead: byLead(regel), crew: office.rollen.map(({ name }) => name) } : null,
    guideline: art === GUIDELINE,
    /** In welchem Büro ein Meeting fällig ist. */
    convene: art === MEETING && office ? buero : null,
    target: found ? { person } : office ? { office: buero, tasks: art === "aufgabe" || art === FINDING, ideas: art === IDEAS, media: art === MEDIA, ...((art === REQUESTS || id.startsWith(BROKEN)) && { requests: true }), ...(art === RULE && { numbers: nummer }), ...(art === GUIDELINE && { rules: true }) } : id.startsWith(BACKUP) && state.bueros.length ? { backups: true } : id.startsWith(CRASH) ? { diagnosis: true } : null,
    /** Der Knopf zum Terminal, wenn sie dort wartet. */
    look: found && art !== "warnung" ? lookThere(found.person) : "",
    suggestion: ((found || toLead) && vorschlag) || null,
    toLead,
    steerable: Boolean(found?.person.steuerbar),
  };
}

/** Was neben den Wartenden im Fenstertitel steht. */
export function others({ fuer_dich }) {
  const count = (kind) => fuer_dich.filter(({ art }) => art === kind).length;
  return { questions: count("aufgabe"), warnings: count("warnung") };
}

/** Merkt, ob etwas dazugekommen ist. Was beim Öffnen der Seite schon da war, ist nicht neu, auch nicht nach einem Abriss der Verbindung. */
export class Arrivals {
  #known = new Set();
  #opened = null;

  /** @returns {string[]} die Kennungen, die dazugekommen sind */
  fresh({ zeit, fuer_dich }) {
    const now = Date.parse(zeit);
    this.#opened ??= now;
    const fresh = fuer_dich.filter(({ id, art }) => !LEISURE.includes(art) && !this.#known.has(id));
    for (const { id } of fresh) this.#known.add(id);
    return now - this.#opened >= SETTLING ? fresh.map(({ id }) => id) : [];
  }
}
