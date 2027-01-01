import assert from "node:assert/strict";
import { test } from "node:test";

import { noticeOf, Notices } from "../../src/officorama/buero/adapters/static/notices.mjs";

const entry = (name, more = {}) => ({ id: name, name, kind: "Rückfrage", text: `Was will ${name}?`, inquiry: null, ...more });

/** Ein Browser zum Nachstellen. Seine Sperren halten so lange wie die echten. */
function browser({ permission = "granted", clicked = true, watched = false } = {}) {
  const seen = { shown: [], asked: 0, opened: [], held: new Set() };
  class Notification extends EventTarget {
    static permission = permission;
    static requestPermission() {
      seen.asked += 1;
    }
    constructor(title, options) {
      super();
      Object.assign(this, { title, ...options, closed: false });
      seen.shown.push(this);
    }
    close() {
      this.closed = true;
    }
  }
  const locks = {
    async request(name, { ifAvailable }, act) {
      if (ifAvailable && seen.held.has(name)) return act(null);
      seen.held.add(name);
      await act({ name });
      seen.held.delete(name);
    },
  };
  const world = { Notification, locks, clicked: () => clicked, watched: () => watched, open: (entries) => seen.opened.push(entries) };
  return { seen, world, Notification, notices: new Notices(world) };
}

const settled = () => new Promise(setImmediate);

test("eine Mitteilung sagt, wer was will", () => {
  assert.deepEqual(noticeOf(entry("Kai")), { title: "Kai: Rückfrage", body: "Was will Kai?" });
  const inquiry = { id: "1", fragen: [{ frage: "Rot oder weiß?" }] };
  assert.equal(noticeOf(entry("Kai", { inquiry, text: "" })).body, "Rot oder weiß?");
});

test("sie kommt stumm, und ein Klick führt hin", () => {
  const { seen, notices } = browser();
  notices.turn(true);
  notices.tell([entry("Kai")]);
  const [notice] = seen.shown;
  assert.deepEqual([notice.title, notice.silent], ["Kai: Rückfrage", true]);
  notice.dispatchEvent(new Event("click"));
  assert.equal(notice.closed, true);
  assert.deepEqual(seen.opened, [entry("Kai")]);
});

test("fragen zwei zugleich oder kurz nacheinander, meldet sich jeder, und keine Mitteilung ersetzt die andere", () => {
  const { seen, notices } = browser();
  notices.turn(true);
  // Die Sperre des ersten hält noch, wenn die anderen kommen.
  notices.tell([entry("Kai")]);
  notices.tell([entry("Mia"), entry("Tom")]);
  assert.deepEqual(seen.shown.map(({ title }) => title), ["Kai: Rückfrage", "Mia: Rückfrage", "Tom: Rückfrage"]);
  assert.equal(new Set(seen.shown.map(({ tag }) => tag)).size, 3);
});

test("nichts kommt ohne Neues, ausgeschaltet, ohne Erlaubnis oder wenn der Nutzer hinsieht", () => {
  for (const [how, on, entries] of [[{}, true, []], [{}, false, [entry("Kai")]], [{ permission: "denied" }, true, [entry("Kai")]], [{ watched: true }, true, [entry("Kai")]]]) {
    const { seen, notices } = browser(how);
    notices.turn(on);
    notices.tell(entries);
    assert.equal(seen.shown.length, 0, JSON.stringify([how, on]));
  }
});

test("von mehreren Fenstern meldet jeden Eintrag nur eines", () => {
  const { seen, world, notices } = browser();
  const other = new Notices(world);
  for (const each of [notices, other]) each.turn(true);
  // Das eine erfährt beides auf einmal, das andere nacheinander.
  notices.tell([entry("Kai"), entry("Mia")]);
  other.tell([entry("Kai")]);
  other.tell([entry("Mia")]);
  assert.deepEqual(seen.shown.map(({ tag }) => tag), ["Kai", "Mia"]);
});

test("bis der Browser die Sperre gibt, kann sich alles ändern: Dann kommt nichts mehr", () => {
  const changes = [
    ["nichts", () => {}, 1],
    ["ausgeschaltet", ({ notices }) => notices.turn(false), 0],
    ["Erlaubnis entzogen", ({ Notification }) => { Notification.permission = "denied"; }, 0],
    ["der Nutzer sieht hin", ({ world }) => { world.watched = () => true; }, 0],
  ];
  for (const [what, change, shown] of changes) {
    const made = browser();
    made.notices.turn(true);
    let grant;
    made.world.locks = { request: (_name, _how, act) => { grant = () => act({}); } };
    made.notices.tell([entry("Kai")]);
    change(made);
    grant();
    assert.equal(made.seen.shown.length, shown, what);
  }
});

test("gefragt wird nur beim Einschalten durch einen Klick und nur, solange nichts entschieden ist", () => {
  const asked = (how, on = true) => {
    const { seen, notices } = browser(how);
    notices.turn(on);
    return seen.asked;
  };
  assert.equal(asked({ permission: "default" }), 1);
  assert.equal(asked({ permission: "default" }, false), 0);
  assert.equal(asked({ permission: "default", clicked: false }), 0);
  assert.equal(asked({ permission: "denied" }), 0);
  assert.equal(asked({}), 0);
});

test("wach bleibt das Fenster nur, solange es melden soll und darf", async () => {
  const { seen, Notification, notices } = browser({ permission: "default" });
  const awake = () => seen.held.has("mitteilungen-wach");
  notices.turn(true);
  assert.equal(awake(), false);
  Notification.permission = "granted";
  notices.settle();
  assert.equal(awake(), true);
  notices.turn(false);
  await settled();
  assert.equal(awake(), false);
});

test("eingeschaltet sagt es, was fehlt, und mit Erlaubnis, dass auch Windows blockieren kann", () => {
  const hint = (permission, on = true) => {
    const { notices } = browser({ permission });
    notices.turn(on);
    return notices.hint();
  };
  assert.match(hint("default"), /darf noch nichts melden/);
  assert.match(hint("denied"), /lässt keine Mitteilungen/);
  assert.match(hint("granted"), /blockiert sie vielleicht Windows/);
  assert.equal(hint("denied", false), "");
  const without = new Notices({ ...browser().world, Notification: undefined });
  without.turn(true);
  assert.match(without.hint(), /lässt keine Mitteilungen/);
});
