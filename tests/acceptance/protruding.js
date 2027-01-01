// Was ragt heraus? Liefert je Fund einen Satz. Gekürztes mit „…“ ist erlaubt, Abgeschnittenes und Überstehendes nicht.
() => {
  const found = [];
  const name = (node) => `${node.tagName.toLowerCase()}${node.id ? `#${node.id}` : ""}.${node.className} „${node.textContent.slice(0, 30)}“`;
  const visible = (node) => node.checkVisibility() && node.getClientRects().length > 0;
  const sideways = (node) => node.id === "loads" || node.id === "tabs" || node.matches(".lanes");
  const hiddenLabel = (node) => getComputedStyle(node).clipPath !== "none";
  for (const area of document.querySelectorAll("header, #absence, #day, #load, #tasks, #ideas, #board, #crew, #rules, #recurring, #minutes, #media, #founding, #squads, #settings, #diagnosis, #meeting-bar, #card, #helper, footer, #building, #empty, :popover-open")) {
    if (!visible(area)) continue;
    const edge = area.getBoundingClientRect();
    if (edge.left < 0 || edge.top < 0 || edge.right > innerWidth + 0.5 || edge.bottom > innerHeight + 0.5) found.push(`${name(area)} ragt aus dem Fenster`);
    for (const node of area.querySelectorAll("*")) {
      if (!visible(node) || hiddenLabel(node)) continue;
      const style = getComputedStyle(node);
      const rolls = (value) => value === "auto" || value === "scroll";
      if (node.scrollWidth > node.clientWidth + 1 && node.clientWidth > 0 && style.textOverflow !== "ellipsis" && !(rolls(style.overflowX) && sideways(node))) {
        found.push(`${name(node)} ist breiter als sein Platz: ${node.scrollWidth} > ${node.clientWidth}`);
      }
      // Was in einer rollenden Liste liegt, darf darüber hinausgehen; die Liste selbst nicht.
      const roller = node.parentElement.closest("#loads, #tabs, .lane .cards, .lanes, .detail-body, #building, #empty.first, .body:not(.board-view *, .founding-view *, .media-view *), .media-view :is(.groups, .order, .parts, .side, dl, .lying, .findings), #minutes .body, .with-knowledge, .foot, .list, .rows, .cards, .roll, .hits, .tip.pinned, .choosing, .roles .known, .files, .groups, .areas, .sheet, .result, #absence ul");
      const box = node.getBoundingClientRect();
      // Die Spalten des Boards rollen zusammen seitwärts, jede für sich nach unten.
      const across = roller && (sideways(roller) || roller.closest(".lanes"));
      const inside = roller && area.contains(roller) ? { left: across ? -Infinity : edge.left, right: across ? Infinity : edge.right } : edge;
      if (!node.closest(":popover-open") || area.matches(":popover-open")) {
        if (box.left < inside.left - 0.5 || box.right > inside.right + 0.5) found.push(`${name(node)} ragt seitlich heraus`);
        if (!roller && (box.top < edge.top - 0.5 || box.bottom > edge.bottom + 0.5)) found.push(`${name(node)} ragt oben oder unten heraus`);
      }
    }
  }
  // Zeiten unter einem Verlauf stehen frei nebeneinander, und ein Name braucht Platz für mehr als „…“.
  for (const time of document.querySelectorAll(".ticks span")) {
    const next = [...time.parentElement.children].slice([...time.parentElement.children].indexOf(time) + 1).find(visible);
    if (visible(time) && next && time.getBoundingClientRect().right + 4 > next.getBoundingClientRect().left) found.push(`${name(time)} stößt an ${name(next)}`);
  }
  for (const node of document.querySelectorAll(".facts .name")) if (visible(node) && node.clientWidth < Math.min(node.scrollWidth, 40)) found.push(`${name(node)} hat nur ${node.clientWidth} Punkte`);
  if (document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight) found.push("Die Seite rollt");
  return found.slice(0, 10);
}
