// Läuft vor `app.mjs` und für sich: Scheitert die Seite schon beim Laden, erfährt es das Programm trotzdem.

import { FaultReports } from "./faults.mjs";

const token = document.querySelector('meta[name="kennzeichen"]').content;
const faults = new FaultReports((fault) => {
  // Antwortet das Programm nicht, gibt es auch niemanden, der es aufschreibt.
  fetch("/api/diagnose/fehler", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Officorama-Kennzeichen": token },
    body: JSON.stringify(fault),
  }).catch(() => {});
});

// `true`: Dateien, die nicht laden, melden sich nur an ihrem Element.
addEventListener("error", (event) => faults.heard(event), true);
addEventListener("unhandledrejection", ({ reason }) => faults.report(reason));
