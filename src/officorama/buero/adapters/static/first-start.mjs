// Was beim allerersten Start schon da ist und was noch fehlt (Spec 12). Reine Logik.

import { text } from "./texts.mjs";

/** So kommt Claude Code auf den PC, aus der Anleitung von Anthropic (code.claude.com/docs/en/setup, 01.01.2027). */
const INSTALL = { windows: "irm https://claude.ai/install.ps1 | iex", linux: "curl -fsSL https://claude.ai/install.sh | bash" };
/** Ohne Anmeldung fragt es beim Start von selbst danach. */
const SIGN_IN = "claude";

/**
 * @typedef {object} Step eine Zeile
 * @property {string} id
 * @property {string} name
 * @property {"there" | "missing" | "later"} state
 * @property {string} words wie es steht
 * @property {string} [how] was zu tun ist
 * @property {string} [command] der Befehl dafür, zum Kopieren
 */

/** @param {{claude: {da: boolean, anmeldung: "da" | "fehlt" | "unklar"}, system: "windows" | "linux"}} facts @returns {Step[]} */
export function steps({ claude, system }) {
  return [program(claude.da, system), signIn(claude, system)];
}

function program(there, system) {
  const row = { id: "claude", name: text("first.claude") };
  if (there) return { ...row, state: "there", words: text("first.claude_there") };
  return { ...row, state: "missing", words: text("first.missing"), how: system === "windows" ? text("first.install_windows") : text("first.install_linux"), command: INSTALL[system] };
}

function signIn({ da: there, anmeldung }, system) {
  const row = { id: "sign-in", name: text("first.sign_in") };
  if (!there) return { ...row, state: "later", words: text("first.sign_in_later") };
  if (anmeldung === "da") return { ...row, state: "there", words: text("first.signed_in") };
  if (anmeldung === "unklar") return { ...row, state: "later", words: text("first.sign_in_unclear") };
  return { ...row, state: "missing", words: text("first.missing"), how: system === "windows" ? text("first.sign_in_windows") : text("first.sign_in_linux"), command: SIGN_IN };
}

/** Was das Büro liest und wo es etwas speichert, in fünf Sätzen. */
export function promises({ liest, speichert }) {
  return [
    text("first.reads_claude", { folder: liest }),
    text("first.reads_project"),
    text("first.keeps", { folder: speichert }),
    text("first.writes"),
    text("first.network"),
  ];
}
