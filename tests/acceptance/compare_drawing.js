async (theme) => {
  // Ein Büro füllt sich, arbeitet, schreibt einander, hängt Zettel auf, macht Pause und leert sich wieder. Alle halbe Sekunde wird das laufend geflickte
  // Bild mit einem verglichen, das ganz neu entsteht. Zurück kommt je Vergleich, wie viele Punkte abweichen.
  const load = (name) => import(`/static/room/${name}.mjs`);
  const [{ Crew }, { compose, viewOf }, { helperLook, look, YOUR_LOOK }, { Paint }, { memberOf }] = await Promise.all(
    ["crew", "scene", "colours", "paint", "helping"].map(load));
  const [width, height] = [1280, 676];
  const blank = (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h });
  const view = viewOf(width, height, { top: 8, right: 12, bottom: 34, left: 12 });
  const [start, later] = ["2026-01-01T10:00:00Z", "2026-01-01T10:10:00Z"];
  const desks = ["leitung", "spiel", "grafik", "industrie", "performance", "tester"];
  const person = (id) => ({
    id, tisch: desks.includes(id) ? id : null, rolle: desks.includes(id) ? id : null, zustand: "arbeitet", taetigkeit: "schreibt",
    seit: start, last: null });
  const team = desks.map(person);
  const guests = ["gast-1", "gast-2", "gast-3"].map(person);
  // Was an den Tafeln hängt: Um 8 kommt ein Zettel dazu, um 14 wird eine Aufgabe fertig.
  const by = (id) => ({ id, name: id, rolle: id });
  const slip = (nummer, id) => ({ nummer, ueberholt: false, von: by(id) });
  const hung = (spalte, ...wissen) => ({
    board: { fragen: 1, aenderung: 1, neue_ideen: 0, beitraege_offen: 0, beitraege: [] },
    kanban: {
      wissen, fragen: [{ nummer: 9, frage: "Rot?", hintergrund: "", antworten: [], von: by("spiel"), antwort: null }],
      karten: ["in_arbeit", "als_naechstes", spalte].map((each, i) => ({ nummer: i + 1, titel: "Kran", fertig_wenn: "", spalte: each, hat: by("spiel"), gebaut_von: [], fuer: null })) } });
  const before = hung("in_arbeit", slip(4, "spiel"));
  const pinned = hung("in_arbeit", slip(4, "spiel"), slip(5, "grafik"));
  const done = hung("fertig", slip(4, "spiel"), slip(5, "grafik"));
  const office = (personen, godot = [], boards = before) => ({
    wandfarbe: "salbei", renderplatz: true, rollen: desks.map((id) => ({ name: id, tisch: id, ausstattung: id })), team: null, ...boards, personen, godot: godot.map((id, index) => ({ platz: index + 1, person: id })) });
  // Zwei Helfer kommen um 2, einer davon als Gast. Um 12 ist der eine fertig und legt sein Ergebnis hin, der andere bricht ab.
  const aide = (id, art, stand) => ({ id, art, name: art, auftrag: "Kran", stand, taetigkeit: "liest", satz: "", seit: "2026-01-01T09:00:00Z", beendet: null, tokens: 1 });
  const [codex, agent] = [(stand) => aide("codex", "codex", stand), (stand) => aide("suche", "unteragent", stand)];
  const helped = (state, one, two) => ({ ...state, personen: state.personen.map((each) => (each.id === "industrie" ? { ...each, helfer: [one] } : each)), gaeste: [two] });
  const doing = ["schreibt", "liest", "denkt", "fasst_zusammen", "rendert", "testet"];
  const paused = ["frei", "wartet_auf_dich", "hold", "arbeitet", "frei", "arbeitet"];
  const note = { von: "spiel", an: "grafik", text: "Bitte prüfen", zeit: later };
  const day = [
    [0, office([]), start],
    [0.5, office([...team, ...guests]), start],
    [2, helped(office([...team, ...guests]), codex("arbeitet"), agent("arbeitet")), start],
    [8, helped(office([...team.map((one, i) => ({ ...one, taetigkeit: doing[i] })), ...guests], ["spiel", "tester"], pinned), codex("arbeitet"), agent("arbeitet")), start],
    [12, helped(office([...team.map((one, i) => ({ ...one, taetigkeit: doing[i] })), ...guests], ["spiel", "tester"], pinned), codex("fertig"), agent("abgebrochen")), start],
    [14, office([...team.map((one, i) => ({ ...one, zustand: paused[i] })), guests[2]], [], done), later],
    [20, office([...team.slice(0, 2), { ...team[2], zustand: "weg", nachrichten: [note] }], [], done), later],
  ];
  // Einer spricht am Tisch eines anderen, der dabei aufschaut; für den dritten, der gegangen ist, bleibt ein Zettel.
  const said = (von, an) => ({ von, an, text: "Hallo", zeit: later });
  // Dazu kommt der Nutzer herein und geht wieder.
  const letters = [[4, said("du", "spiel")], [9, said("leitung", "industrie")], [19.9, note]];
  const looks = new Map([["du", YOUR_LOOK], ...[...team, ...guests].map((one) => [one.id, look(one)]),
    [memberOf("codex"), helperLook(codex(), team[3])], [memberOf("suche"), helperLook(agent(), null)]]);
  const pixels = (canvas) => canvas.getContext("2d").getImageData(0, 0, width, height).data;
  const [crew, canvas] = [new Crew(), blank(width, height)];
  const paint = new Paint(canvas, blank);
  const found = [];
  let state = null;
  let talked = false;
  let visited = false;
  let hanging = false;
  let wandering = false;
  let brought = false;
  for (let frame = 0; frame < 26 * 60; frame += 1) {
    while (day.length && frame / 60 >= day[0][0]) {
      const [, next, now] = day.shift();
      state = next;
      crew.show(state, now);
    }
    while (letters.length && frame / 60 >= letters[0][0]) crew.errands.send(letters.shift()[1]);
    crew.step(1 / 60);
    if (crew.errands.speeches().size) talked = true;
    if (crew.members.get("du")?.act === "spricht") visited = true;
    if (crew.members.get("grafik")?.act === "haengt_auf") hanging = true;
    if (crew.pinned.visible(crew.now).some(({ lift }) => lift > 0.5)) wandering = true;
    if (crew.members.get(memberOf("codex"))?.act === "bringt" && crew.results().length) brought = true;
    const show = (onto) => onto.show({ ...compose(view, theme, state, crew, looks), ratio: [1, 1] });
    show(paint);
    if (frame % 30) continue;
    const fresh = blank(width, height);
    show(new Paint(fresh, blank));
    const [one, other] = [pixels(canvas), pixels(fresh)];
    let different = 0;
    for (let i = 0; i < one.length; i += 4) {
      if ([0, 1, 2].some((part) => Math.abs(one[i + part] - other[i + part]) > 24)) different += 1;
    }
    found.push(different);
  }
  if (!visited) throw new Error("Der Nutzer fehlt im Vergleich");
  if (!talked || !crew.errands.notes(crew.now).size) throw new Error("Gespräch oder Zettel fehlen im Vergleich");
  if (!hanging || !wandering) throw new Error("Neuer Zettel oder wandernde Karte fehlen im Vergleich");
  if (!brought) throw new Error("Das Ergebnis eines Helfers fehlt im Vergleich");
  return found;
}
