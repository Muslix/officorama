import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { promises, steps } from "../../src/officorama/buero/adapters/static/first-start.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

afterEach(() => speak("de"));

const found = (da, anmeldung, system = "windows") => steps({ claude: { da, anmeldung }, system });
const states = (rows) => rows.map(({ id, state }) => `${id}: ${state}`);

test("ist alles da, gibt es nichts zu tun", () => {
  const rows = found(true, "da");
  assert.deepEqual(states(rows), ["claude: there", "sign-in: there"]);
  assert.ok(rows.every(({ how, command }) => !how && !command));
});

test("ohne Claude Code steht da, wie es auf den PC kommt, und die Anmeldung wartet so lange", () => {
  const [program, signIn] = found(false, "fehlt");
  assert.equal(program.state, "missing");
  assert.match(program.how, /PowerShell/);
  assert.equal(program.command, "irm https://claude.ai/install.ps1 | iex");
  assert.deepEqual([signIn.state, signIn.command], ["later", undefined]);
  // Ein Eintrag von früher hilft ohne das Programm nicht.
  assert.equal(found(false, "da")[1].state, "later");
});

test("fehlt nur die Anmeldung, steht da, womit sie beginnt", () => {
  const [program, signIn] = found(true, "fehlt");
  assert.deepEqual([program.state, signIn.state, signIn.command], ["there", "missing", "claude"]);
  assert.match(signIn.how, /kostenlose Konto/);
});

test("was nicht zu erkennen ist, wird nicht als fehlend gemeldet", () => {
  const [, signIn] = found(true, "unklar");
  assert.equal(signIn.state, "later");
  assert.match(signIn.words, /nicht zu erkennen/);
});

test("auf Linux nennt es das Terminal", () => {
  assert.match(found(false, "fehlt", "linux")[0].how, /Terminal/);
  assert.match(found(false, "fehlt", "linux")[0].command, /^curl .*install\.sh/);
  assert.match(found(true, "fehlt", "linux")[1].how, /Terminal/);
});

test("fünf Sätze sagen, was das Büro liest und wo es etwas speichert", () => {
  for (const language of ["de", "en"]) {
    speak(language);
    const said = promises({ liest: "C:\\Heim\\.claude", speichert: "C:\\Heim\\Officorama" });
    assert.equal(said.length, 5);
    assert.ok(said[0].includes("C:\\Heim\\.claude"));
    assert.ok(said[2].includes("C:\\Heim\\Officorama"));
    for (const sentence of said) assert.equal(sentence.match(/[a-z]\.(?: |$)/g).length, 1, sentence);
  }
});
