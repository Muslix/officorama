import assert from "node:assert/strict";
import { test } from "node:test";

import { ago, gigabytes, moment, percent, since, tokens, whole } from "../../src/officorama/buero/adapters/static/amounts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const plain = (text) => text.replaceAll("\u00a0", " ");

test("Prozent ohne Nachkommastelle, RAM in GB mit einer, die Einheit immer an der Zahl", () => {
  assert.equal(percent(12.4), "12\u00a0%");
  assert.equal(percent(0), "0\u00a0%");
  assert.equal(gigabytes(2100), "2,1\u00a0GB");
  assert.equal(gigabytes(65_536), "64,0\u00a0GB");
  assert.equal(whole(32_640), "32\u00a0GB");
});

test("Tokens rundet man, wie man sie ausspricht", () => {
  const cases = [[0, "0"], [999, "999"], [1000, "1 Tsd."], [335_400, "335 Tsd."], [999_499, "999 Tsd."], [999_500, "1,0 Mio."], [17_940_000, "17,9 Mio."], [999_940_000, "999,9 Mio."], [999_950_000, "1,0 Mrd."]];
  for (const [count, expected] of cases) assert.equal(plain(tokens(count)), expected);
});

test("wie lange etwas schon so ist, in ganzen Schritten", () => {
  const cases = [
    ["2026-12-28T15:01:30+01:00", "seit eben"],
    ["2026-12-28T15:01:00+01:00", "seit 1 min"],
    ["2026-12-28T14:03:00+01:00", "seit 59 min"],
    ["2026-12-28T13:02:00+01:00", "seit 2 h"],
    ["2026-12-28T12:57:00+01:00", "seit 2 h 5 min"],
    ["2026-12-27T15:02:00+01:00", "seit einem Tag"],
    ["2026-12-25T10:00:00+01:00", "seit 3 Tagen"],
    // Quellen lesen in ihrem eigenen Takt: `seit` darf der Uhr ein wenig voraus sein.
    ["2026-12-28T15:02:01+01:00", "seit eben"],
  ];
  for (const [time, expected] of cases) {
    assert.equal(plain(since(time, NOW)), expected);
    // Wie lange etwas her ist, sagt man genauso.
    assert.equal(plain(ago(time, NOW)), expected === "seit eben" ? "eben" : expected.replace("seit", "vor"));
  }
});

test("von einem anderen Tag steht das Datum dabei", () => {
  assert.equal(moment("2026-12-28T14:03:00+01:00", NOW), "14:03");
  assert.equal(moment("2026-12-27T23:59:00+01:00", NOW), "27.12. 23:59");
});
