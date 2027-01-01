// Die Leiste unten: was der Rechner leistet und welche Sitzung wie viel davon braucht, daneben Verbrauch und Limit.

import { button, create, keyed, newsMark, say, write } from "../dom.mjs";
import { loads, staleness } from "../facts.mjs";
import { helpersShort, workingHelpers } from "../helpers.mjs";
import { look } from "../room/colours.mjs";
import { limits, scope, sumToday } from "../spending.mjs";
import { text as words } from "../texts.mjs";

/**
 * @param {(id: string) => HTMLElement} element
 * @param {{machine: () => void, person: (id: string) => void, office: (id: string) => void}} pick
 */
export function bottomBar(element, pick) {
  const spent = spendingButton(element("spending-button"));

  function make({ kind, target, amounts }) {
    const cell = create("li", "", kind);
    const head = pick[kind] ? button("", "head", () => pick[kind](target)) : create("p", "", "head");
    head.append(create("kbd"), create("span"), create("small"), newsMark());
    const values = amounts.map(({ label }) => {
      const row = create("p", "", "amount");
      const bar = create("span", "", "meter");
      bar.append(create("i"));
      row.append(create("span", `${label} `, "label"), bar, create("span", "", "number"));
      return row;
    });
    cell.append(head, ...values, say(create("p", "", "absent"), { text: "person.away" }));
    return cell;
  }

  function update(cell, { kind, name, about, key, away, person, amounts, queued = "", slots = null }, { selected, loadOpen, unread }) {
    const [head, ...values] = cell.children;
    const absent = values.pop();
    head.children[0].hidden = !key;
    write(head.children[0], key ?? "");
    write(head.children[1], name);
    head.children[3].hidden = !unread.has(person?.id);
    // Ein Helfer steht bei seiner Person: Was er braucht, zählt schon zu ihr.
    const helpers = person ? helpersShort(person) : "";
    write(head.children[2], helpers);
    head.children[2].hidden = !helpers;
    head.children[2].dataset.count = `+${person ? workingHelpers(person).length : 0}`;
    head.title = [about || name, queued, helpers && words("aide.with", { helpers })].filter(Boolean).join("\n");
    if (kind === "machine") {
      // Beim Rechner steht daneben, wie viele auf einen Platz warten, und darunter, wer.
      write(head.children[2], slots.short);
      head.children[2].hidden = !slots.short;
      head.title = [words("load.open_hint"), slots.long].filter(Boolean).join("\n");
      head.setAttribute("aria-expanded", String(loadOpen));
    }
    if (person) {
      cell.style.setProperty("--role", look(person).desk);
      head.setAttribute("aria-pressed", String(person.id === selected));
    }
    absent.hidden = !away;
    amounts.forEach(({ text, share }, index) => {
      values[index].hidden = Boolean(away);
      const [, bar, number] = values[index].children;
      bar.firstChild.style.width = `${(share * 100).toFixed(1)}%`;
      write(number, text);
    });
  }

  /**
   * @param {{office: object | null, outside: boolean}} seen aus `Place`
   * @param {{selected: string | null, loadOpen: boolean, unread: Set<string>}} open was sonst gerade offen ist und wessen Antwort neu ist
   */
  return (state, seen, open) => {
    const { office, outside } = seen;
    write(element("load-stand"), staleness(state, "Last"));
    keyed(element("loads"), loads(state, outside ? null : office?.id), make, (cell, column) => update(cell, column, open));
    spent(sumToday(state, scope(state, seen)), limits(state).windows);
  };
}

/** Öffnet die Ansicht „Verbrauch“ und zeigt daraus das Wichtigste. */
function spendingButton(press) {
  const head = create("span", "", "head");
  head.append(create("kbd", "V"), say(create("span"), { text: "spending.title" }));
  const today = create("span", "", "amount");
  today.append(create("span", "", "label"), " ", create("span", "", "number"));
  const rows = ["spending.week", "spending.five_hours_short"].map((key) => {
    const row = create("span", "", "amount");
    const bar = create("span", "", "meter");
    bar.append(create("i"));
    row.append(say(create("span", "", "label"), { text: key }), " ", bar, create("span", "", "number"));
    return row;
  });
  press.append(head, today, ...rows);
  return ({ label, text: sum }, windows) => {
    write(today.firstChild, label);
    write(today.lastChild, sum);
    windows.forEach(({ share, text }, index) => {
      rows[index].children[1].firstChild.style.width = `${(share * 100).toFixed(1)}%`;
      write(rows[index].lastChild, text);
    });
    const title = windows.map(({ name, outlook }) => words("spending.limit", { name, outlook })).join("\n");
    if (press.title !== title) press.title = title;
  };
}
