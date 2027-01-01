// Hell, dunkel oder wie das System. Die Wahl steht in den Einstellungen (ADR 0046).

/** `light` oder `dark` für eine Wahl; Unbekanntes gilt als `system`. */
export function themeFor(choice, systemIsDark) {
  if (choice === "hell") return "light";
  if (choice === "dunkel") return "dark";
  return systemIsDark ? "dark" : "light";
}

/**
 * @param {MediaQueryList} system meldet, ob das System dunkel ist
 * @param {string} first die Wahl des Nutzers
 * @param {(theme: "light" | "dark", choice: string) => void} apply bekommt jede Änderung, auch die erste
 */
export function followTheme(system, first, apply) {
  let choice = first;
  const update = () => apply(themeFor(choice, system.matches), choice);
  system.addEventListener("change", update);
  update();
  return (next) => {
    choice = next;
    update();
  };
}
