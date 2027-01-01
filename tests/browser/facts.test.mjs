import assert from "node:assert/strict";
import { test } from "node:test";

import { card, closing, find, keyFor, loads, meeting, neverRead, outages, queued, slots, sourceName, staleness, waiting } from "../../src/officorama/buero/adapters/static/facts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const at = (clock) => `2026-12-28T${clock}:00+01:00`;
const plain = (value) => JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " "));

const load = (cpu, ram_mb, gpu = 0, programme = []) => ({ cpu, ram_mb, gpu, vram_mb: 0, programme });
const person = (id, more = {}) => ({
  id, name: `Name ${id}`, rolle: null, tisch: null, zustand: "arbeitet", taetigkeit: "schreibt", satz: "Baut", seit: at("14:56"),
  aufgabe: null, fertig: [], nachrichten: [], last: null, uebergabe: null, ueberschneidungen: [], wartet_auf_platz: null, ...more,
});
const team = (more = {}) => ({
  fertig_seit_rueckblick: 0, rueckblick_ab: 5, meeting: { rhythmus: "aufgaben", vorschlag: false, grund: "" }, ...more,
});
const office = (id, personen, more = {}) => ({ id, name: `Büro ${id}`, rollen: [], personen, team: null, last: null, ...more });
const stand = (bueros, more = {}) => ({
  zeit: NOW, bueros, rechner: null, plaetze: [], andere_last: [], fuer_dich: [], quellen: [], feierabend: { bereit: true, offen: [] }, ...more,
});

test("gefunden wird jemand in jedem Büro, mit seiner Stelle darin", () => {
  const state = stand([office("x", [person("a")]), office("y", [person("b"), person("c")])]);
  const { person: one, office: where, index } = find(state, "c");
  assert.deepEqual([one.id, where.id, index], ["c", "y", 1]);
  assert.equal(find(state, "z"), null);
  assert.deepEqual([0, 8, 9].map(keyFor), ["1", "9", null]);
});

test("wer am längsten wartet, steht vorn, auch aus einem anderen Büro", () => {
  const waits = (id, since, satz) => person(id, { zustand: "wartet_auf_dich", seit: at(since), satz });
  const state = stand(
    [office("x", [person("a"), waits("b", "14:58", "Alte Halle löschen")]), office("y", [waits("c", "14:50", "Rot oder weiß?"), waits("d", "15:01", "")])],
    { fuer_dich: [{ art: "freigabe", person: "b" }, { art: "frage", person: "c" }, { art: "aufgabe", person: null }, { art: "warnung", person: "b" }] },
  );
  assert.deepEqual(plain(waiting(state, "x")), [
    { id: "c", name: "Name c (Büro y)", wish: "Rot oder weiß?", since: "seit 12 min" },
    { id: "b", name: "Name b", wish: "Freigabe: Alte Halle löschen", since: "seit 4 min" },
    { id: "d", name: "Name d (Büro y)", wish: "Antwort im Terminal", since: "seit 1 min" },
  ]);
  assert.deepEqual(waiting(stand([]), undefined), []);
});

test("das Meeting zählt herunter und ist dann fällig", () => {
  const after = (done) => meeting(office("x", [], { team: team({ fertig_seit_rueckblick: done }) }));
  assert.deepEqual([0, 4, 5, 7].map(after), ["Meeting nach 5 weiteren Aufgaben", "Meeting nach der nächsten Aufgabe", "Meeting fällig", "Meeting fällig"]);
  const by = (rhythmus) => meeting(office("x", [], { team: { ...team({ fertig_seit_rueckblick: 4 }), meeting: { rhythmus, vorschlag: true, grund: "" } } }));
  assert.deepEqual(["aufgaben", "feierabend", "woche", "knopf"].map(by), ["Meeting nach der nächsten Aufgabe", "Meeting zum Feierabend", "Meeting einmal die Woche", "Meeting"]);
  assert.equal(meeting(office("x", [])), null);
  assert.equal(meeting(undefined), null);
});

test("die Ampel sagt ja oder wie viel noch offen ist; das Büro steht nur dabei, wenn es mehrere gibt", () => {
  const offen = [{ buero: "x", person: "a", grund: "Name a arbeitet noch." }, { buero: null, person: null, grund: "Unklar." }];
  const [one, two] = [[office("x", [])], [office("x", []), office("y", [])]].map((bueros) => closing(stand(bueros, { feierabend: { bereit: false, offen } })));
  assert.deepEqual([one.ready, one.text], [false, "PC noch nicht aus: 2 offen"]);
  assert.deepEqual(one.reasons.map(({ office: where }) => where), ["", ""]);
  assert.deepEqual(two.reasons, [{ office: "Büro x", text: "Name a arbeitet noch." }, { office: "", text: "Unklar." }]);
  assert.deepEqual(closing(stand([])), { ready: true, text: "PC kann aus", reasons: [] });
});

test("eine ausgefallene Quelle sagt, was fehlt und von wann die Angabe ist", () => {
  const state = stand([], {
    quellen: [
      { name: "Personen", ok: true, hinweis: null, zuletzt: null },
      { name: "Last", ok: false, hinweis: "antwortet nicht", zuletzt: at("14:40") },
      { name: "Git", ok: false, hinweis: "noch nicht gelesen", zuletzt: null },
      { name: "Team", ok: false, hinweis: "gesperrt", zuletzt: "2026-12-27T18:00:00+01:00" },
    ],
  });
  assert.deepEqual(outages(state), ["Last: antwortet nicht (Stand 14:40 Uhr)", "Git: noch nicht gelesen", "Team: gesperrt (Stand 27.12. 18:00 Uhr)"]);
  assert.deepEqual(["Personen", "Last", "Git", "Gibt es nicht"].map((name) => staleness(state, name)), ["", "Stand 14:40 Uhr", "", ""]);
});

test("die Leiste unten zeigt jeden genau einmal und zusammen den ganzen Rechner", () => {
  const state = stand(
    [
      office("x", [person("a", { last: load(10, 1024, 40) }), person("b", { zustand: "weg" }), person("c")], { last: load(10, 1024, 40) }),
      office("y", [person("d", { last: load(5, 512) })], { last: load(5, 512) }),
    ],
    { rechner: { cpu: 25, ram_mb: 2048, ram_gesamt_mb: 4096, gpu: 40 }, andere_last: [{ name: "Alt (beendet)", ...load(4, 256) }, { name: "Alt (beendet)", ...load(6, 256) }] },
  );
  const columns = plain(loads(state, "x"));
  assert.deepEqual(columns.map(({ kind, name }) => [kind, name]), [
    ["machine", "Rechner"], ["person", "Name a"], ["person", "Name b"], ["person", "Name c"], ["office", "Büro y"], ["other", "Alt (beendet)"], ["other", "Alt (beendet)"],
  ]);
  assert.equal(new Set(columns.map(({ id }) => id)).size, columns.length);
  assert.deepEqual(columns[1].amounts, [
    { label: "CPU", text: "10 %", share: 0.1 }, { label: "GPU", text: "40 %", share: 0.4 }, { label: "RAM", text: "1,0 GB", share: 0.25 },
  ]);
  assert.equal(columns[0].key, "L");
  assert.deepEqual(columns.slice(1, 4).map(({ key, away }) => [key, away]), [["1", false], ["2", true], ["3", false]]);
  const cpu = (list) => list.reduce((sum, { amounts: [first] }) => sum + first.share, 0);
  assert.ok(Math.abs(cpu(columns.slice(1)) - columns[0].amounts[0].share) < 1e-9);
});

test("in der Leiste, in der Ansicht „Last“ und in der Karte steht, wer auf einen Platz wartet", () => {
  const first = { programm: "Blender", rang: 1, anzahl: 1 };
  const pair = { programm: "Godot", rang: 2, anzahl: 2 };
  const plaetze = [
    { programm: "Blender", plaetze: 1, belegt: 1, warten: [{ person: "b", ...first }] },
    { programm: "Godot", plaetze: 2, belegt: 1, warten: [{ person: null, ...pair, rang: 1, anzahl: 1 }, { person: "a", ...pair }] },
    { programm: "Krita", plaetze: 3, belegt: 0, warten: [] },
  ];
  const people = [office("x", [person("a", { wartet_auf_platz: pair })]), office("y", [person("b", { wartet_auf_platz: first })])];
  const state = stand(people, { plaetze });
  assert.deepEqual([queued(first), queued(null)], ["wartet auf Blender, Platz 1", ""]);
  assert.deepEqual(slots(state), {
    short: "3 warten auf Blender, Godot",
    long: [
      "Blender: 1 von 1 Platz belegt", "Godot: 1 von 2 Plätzen belegt", "Krita: 0 von 3 Plätzen belegt",
      "Name b wartet auf Blender, Platz 1", "Ein Skript wartet auf Godot, Platz 1", "Name a wartet auf 2 Plätze für Godot zugleich, Platz 2",
    ].join("\n"),
  });
  assert.deepEqual(slots(stand([])), { short: "", long: "" });
  const [machine, one] = loads(state, "x");
  assert.deepEqual([machine.slots.short, one.queued], ["3 warten auf Blender, Godot", "wartet auf 2 Plätze für Godot zugleich, Platz 2"]);
  assert.equal(card(state, "b").now.slot, "wartet auf Blender, Platz 1");
});

test("nur der Posten WSL sagt in der Leiste unten, was er ist", () => {
  const rows = [{ name: "WSL", sitzung: "s-1", ...load(1) }, { name: "WSL", sitzung: null, ...load(5) }, { name: "Übriges", sitzung: null, ...load(9) }];
  const others = loads(stand([], { andere_last: rows })).filter(({ kind }) => kind === "other");
  assert.deepEqual(others.map(({ name, about }) => [name, about]), [["WSL", ""], ["WSL", "Alles, was in Linux auf diesem PC läuft"], ["Übriges", ""]]);
});

test("ohne Messung ist die Last unbekannt und nicht 0, und kein Balken ragt über sein Ende", () => {
  const [machine, one] = loads(stand([office("x", [person("a")])]), "x");
  for (const { amounts } of [machine, one]) assert.deepEqual(amounts.map(({ text, share }) => [text, share]), [["–", 0], ["–", 0], ["–", 0]]);
  const [, over] = loads(stand([office("x", [person("a", { last: load(130, 9000) })])], { rechner: { ...load(100, 8000), ram_gesamt_mb: 8192 } }), "x");
  assert.deepEqual(over.amounts.map(({ share }) => share), [1, 0, 1]);
  assert.equal(loads(stand([]), undefined).length, 1);
});

test("die Karte sagt, was jemand tut, soll, geschafft hat, sagt und braucht", () => {
  const one = person("a", {
    rolle: "Spiel", taetigkeit: "fasst_zusammen",
    aufgabe: { nr: "12", titel: "Kran" }, fertig: [{ nr: "8", titel: "Kai" }],
    commits_heute: [{ id: "c0ffee", titel: "Greifer umgebaut …", gekuerzt: true, zeit: at("14:54") }],
    nachrichten: [
      { id: "n1", zeit: at("14:52"), von: "b", an: "a", text: "Er fällt …", gekuerzt: true }, { zeit: at("14:30"), von: "a", an: "b", text: "Fertig" },
      { zeit: at("14:20"), von: "du", an: "a", text: "", anhaenge: 1 }, { zeit: at("14:10"), von: "a", an: "fort", text: "?" }, { zeit: at("14:05"), von: "fort", an: "a", text: "!" },
    ],
    last: load(12, 2048, 17, [{ name: "Godot", anzahl: 2, cpu: 9, ram_mb: 1024, gpu: 17 }]),
  });
  const rollen = [{ name: "Spiel", aufgabe: "baut Kräne", tisch: "spiel" }];
  const kanban = { karten: [{ nummer: 12, fertig_wenn: "der Kran steht", braucht: [9, 11], wieder_offen: 1, war_fertig: 1 }, ...[["Grafik", null], ["Mia", "b"], ["spiel", null], ["a", "a"]].map(([name, id], index) => ({ nummer: 20 + index, titel: "Kai", spalte: "als_naechstes", fuer: { name, person: id } }))] };
  const shown = plain(card(stand([office("x", [one, person("b")], { team: team(), rollen, board: {}, kanban })]), "a"));
  assert.deepEqual([shown.name, shown.role, shown.purpose, shown.key], ["Name a", "Spiel", { does: "baut Kräne", whole: "" }, "1"]);
  assert.deepEqual(shown.now, { waits: false, condition: "fasst zusammen", since: "seit 6 min", sentence: "Baut", slot: "", still: "", unmark: "", terminal: "", stale: "" });
  assert.deepEqual(shown.task, { number: "12", title: "Kran", details: ["Fertig, wenn der Kran steht", "Braucht 9, 11", "War schon einmal fertig"] });
  assert.equal(shown.next, "22 · Kai", "die erste für ihre Rolle oder für sie");
  const early = plain(card(stand([office("x", [one], { board: {}, kanban: null })]), "a"));
  assert.deepEqual([early.task, early.next], [{ number: "12", title: "Kran", details: [] }, ""], "bis das Board da ist, nur Nummer und Titel");
  assert.deepEqual(shown.done, {
    rows: [
      { id: "task-0", at: "Aufgabe", text: "8 · Kai", cut: false, folds: false },
      { id: "c0ffee", at: "14:54", text: "Greifer umgebaut …", cut: true, folds: true, label: "Commit" },
    ],
    stale: "",
  });
  assert.deepEqual(shown.messages[0], { id: "n1", at: "14:52", text: "Er fällt …", cut: true, folds: true, who: "von Name b" });
  assert.deepEqual(shown.messages.map(({ at: time, who }) => `${time} ${who}`), [
    "14:52 von Name b", "14:30 an Name b", "14:20 von dir", "14:10 an jemanden, der nicht mehr da ist", "14:05 von jemandem, der nicht mehr da ist",
  ]);
  assert.deepEqual(shown.load.programs, [{ name: "Godot (2)", cpu: "9 %", gpu: "17 %", ram: "1,0 GB" }]);
});

test("die Karte sagt, warum jemand still steht, und nur eine Markierung lässt sich hier aufheben", () => {
  const now = (more) => {
    const { still, unmark, terminal } = card(stand([office("x", [person("a", { zustand: "frei", terminal: "versteckt", ...more })])]), "a").now;
    return { still, unmark, terminal };
  };
  const idle = { post: [{ id: "1", text: "Los", zugestellt: at("14:59"), ohne_zug: true }] };
  assert.deepEqual(now({}), { still: "", unmark: "", terminal: "" });
  assert.deepEqual(now({ markiert: true, ...idle }), { still: "Im Terminal ist etwas markiert, sie steht still.", unmark: "Markierung aufheben", terminal: "Terminal zeigen" });
  const stuck = now(idle);
  assert.match(stuck.still, /drück dort Esc/);
  assert.deepEqual([stuck.unmark, stuck.terminal], ["", "Terminal zeigen"]);
});

test("die Karte sagt, wer dieselben Dateien ändert, höchstens fünf beim Namen", () => {
  const ueberschneidungen = [
    { mit: "Name b (licht)", dateien: ["a.gd", "b.gd"], weitere: 0 },
    { mit: "jemand im Hauptordner", dateien: ["a.gd", "b.gd", "c.gd", "d.gd", "e.gd"], weitere: 3 },
  ];
  const { shared } = card(stand([office("x", [person("a", { ueberschneidungen })])]), "a");
  assert.deepEqual(shared, {
    with: [
      { who: "Auch Name b (licht) ändert gerade:", files: ["a.gd", "b.gd"] },
      { who: "Auch jemand im Hauptordner ändert gerade:", files: ["a.gd", "b.gd", "c.gd", "d.gd", "e.gd", "und 3 weitere"] },
    ],
    stale: "",
  });
  assert.deepEqual(card(stand([office("x", [person("a")])]), "a").shared.with, []);
});

test("die Übergabe sagt, wie alt sie ist, und ob vor dem Feierabend eine neue fehlt", () => {
  const shown = (stand, commits_seitdem = null, zeit = null) => {
    const { text, hint } = plain(card(stand_with({ stand, zeit, commits_seitdem }), "a").handover);
    return hint ? [text, hint] : [text];
  };
  const stand_with = (uebergabe) => stand([office("x", [person("a", { uebergabe })])]);
  const owed = "Vor dem Feierabend fehlt eine neue.";
  assert.deepEqual(shown("geschrieben", 0, at("15:01")), ["Vor 1 min geschrieben."]);
  assert.deepEqual(shown("geschrieben", 0, at("15:02")), ["Eben geschrieben."]);
  assert.deepEqual(shown("geschrieben", 1, at("12:02")), ["Vor 3 h geschrieben, seitdem 1 Commit.", owed]);
  assert.deepEqual(shown("geschrieben", 2, "2026-12-27T18:32:00+01:00"), ["Vor 20 h 30 min geschrieben, seitdem 2 Commits.", owed]);
  assert.deepEqual(shown("keine", 0), ["Am Board steht noch keine."]);
  assert.deepEqual(shown("keine", 2), ["Am Board steht noch keine, aber es gibt 2 Commits.", owed]);
  assert.deepEqual(shown("keine_rolle"), ["Keine Rolle mit Übergabe."]);
  assert.deepEqual(shown("ohne_git"), ["Ohne Git lässt sich nicht sagen, wie alt sie ist."]);
  assert.deepEqual(shown("nicht_gelesen"), ["Noch nicht gelesen."]);
  // Ohne Team-Dateien fehlt der Abschnitt.
  assert.equal(card(stand_with(null), "a").handover, null);
});

test("was unbekannt ist, fehlt auf der Karte, ohne dass sie stolpert", () => {
  const state = stand([office("x", [person("a", { zustand: "wartet_auf_dich" }), person("b", { aufgabe: { nr: null, titel: "Planen" }, taetigkeit: "neu" })])]);
  const waits = card(state, "a");
  assert.deepEqual([waits.now.waits, waits.now.condition, waits.task, waits.done.rows], [true, "wartet auf dich", null, []]);
  assert.deepEqual([waits.load.amounts[0].text, waits.load.programs, waits.messages], ["–", [], []]);
  assert.deepEqual([waits.context.text, waits.context.share, waits.spending.today], ["Unbekannt bis zur nächsten Antwort.", null, null]);
  const other = card(state, "b");
  assert.deepEqual([other.now.condition, other.task], ["arbeitet", { number: null, title: "Planen", details: [] }]);
  assert.equal(card(state, "z"), null);
});

test("fällt eine Quelle aus, steht auf der Karte an ihrer Stelle, von wann die Angabe ist", () => {
  const quellen = ["Personen", "Last", "Git", "Verbrauch"].map((name) => ({ name, ok: false, hinweis: "weg", zuletzt: at("14:40") }));
  const one = person("a", { uebergabe: { stand: "keine", zeit: null, commits_seitdem: 0 } });
  const { now, context, load: demand, done, handover, spending, shared } = card(stand([office("x", [one])], { quellen }), "a");
  assert.deepEqual([now, context, demand, done, handover, spending, shared].map(({ stale }) => stale), Array(7).fill("Stand 14:40 Uhr"));
});

test("nie gelesen ist etwas anderes als veraltet", () => {
  const quellen = [{ name: "Board", ok: false, zuletzt: null }, { name: "Team", ok: false, zuletzt: "2026-12-28T14:40:00+01:00" }, { name: "Git", ok: true, zuletzt: null }];
  assert.deepEqual(["Board", "Team", "Git", "Gibt es nicht"].map((name) => neverRead({ quellen }, name)), [true, false, false, false]);
});

test("versteht das Büro Claude Code nicht mehr, sagt der Satz selbst, was unbekannt ist", () => {
  const hinweis = "Tokens unbekannt, Version 2.2.0 ist neuer als geprüft";
  const [told] = outages(stand([], { quellen: [{ name: "Claude Code", ok: false, hinweis, zuletzt: at("14:00") }] }));
  assert.equal(told.text ?? told, `Claude Code: ${hinweis}`);
  assert.deepEqual([sourceName("Last"), sourceName("Brett von Mondhafen")], ["Last", "Brett von Mondhafen"]);
});

test("eine Karte für die Leitung ist es in beiden Sprachen, jede andere gehört genau ihrem Namen", () => {
  const next = (name, rolle) => {
    const kanban = { karten: [{ nummer: 3, titel: "Kai", spalte: "als_naechstes", fuer: { name, person: null } }] };
    return card(stand([office("x", [person("a", { rolle })], { board: {}, kanban })]), "a").next;
  };
  for (const [name, rolle] of [["Leitung", "Lead"], ["Lead", "Leitung"], ["leitung", "lead"]]) assert.equal(next(name, rolle), "3 · Kai", `${name}, ${rolle}`);
  for (const [name, rolle] of [["Spiel", "Game"], ["Leitung", "Spiel"], ["Leitung", null]]) assert.equal(next(name, rolle), "", `${name}, ${rolle}`);
});
