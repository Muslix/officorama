// Neue Versionen: der Streifen über dem Raum und der Teil unter „Einstellungen“, „Über“ (Spec 12).

import { putOffUpdate, understoodUpdate, updateNow, lookForUpdates, goBack, lossesOfGoingBack } from "../actions.mjs";
import { moment } from "../amounts.mjs";
import { button, create, once, refill, say, write } from "../dom.mjs";
import { text } from "../texts.mjs";
import { notice, standing } from "../versions.mjs";

/** Neues und Behobenes als zwei kurze Listen. @param {"h3" | "h5"} heading passend zur Überschrift darüber */
const lists = (heading) => ({ neues, behoben }) => {
  const parts = [["update.new", neues], ["update.fixed", behoben]].filter(([, items]) => items.length);
  return parts.map(([key, items]) => {
    const part = create("section");
    const list = create("ul");
    list.append(...items.map((words) => create("li", words)));
    part.append(say(create(heading), { text: key }), list);
    return part;
  });
};

const updateButton = (pressed) => say(button("", "main-button", pressed), { text: "update.now", title: "update.now_hint" });

/**
 * @param {HTMLElement} strip leeres Element über dem Raum
 * @param {{fetch: typeof fetch, token: string}} server
 * @param {() => Promise<void>} renew fragt den Server neu
 */
export function updateStrip(strip, server, renew) {
  let news = null;
  let unfolded = false;

  const title = create("h2");
  title.id = "update-title";
  const words = create("p", "", "what");
  const about = create("div", "", "about-update");
  about.setAttribute("role", "status");
  about.append(title, words);
  const trouble = create("p", "", "trouble");
  trouble.setAttribute("role", "alert");
  const what = say(button("", "quiet-button", () => {
    unfolded = !unfolded;
    unfold();
  }), { text: "update.what" });
  const now = updateButton(() => act(now, () => updateNow(server, news.version)));
  const later = say(button("", "quiet-button", () => act(later, () => putOffUpdate(server, news.version))), { text: "update.later", title: "update.later_hint" });
  const understood = say(button("", "main-button", () => act(understood, () => understoodUpdate(server))), { text: "update.understood" });
  const press = create("div", "", "press");
  press.append(what, later, now, understood);
  const more = create("div", "", "more");
  more.id = "update-more";
  what.setAttribute("aria-controls", more.id);
  strip.replaceChildren(about, press, trouble, more);

  function unfold() {
    more.hidden = !(unfolded && news);
    what.setAttribute("aria-expanded", String(!more.hidden));
    say(what, { text: unfolded ? "update.less" : "update.what" });
  }

  const act = (node, work) => once(node, async () => {
    const answer = await work();
    write(trouble, answer.trouble ?? "");
    await renew();
  });

  return (facts) => {
    const seen = notice(facts);
    strip.hidden = !seen;
    if (!seen) return;
    strip.dataset.kind = seen.kind;
    news = seen.news ?? null;
    write(title, seen.title);
    write(words, seen.words);
    for (const node of [what, later, now]) node.hidden = !news;
    understood.hidden = !["done", "trouble"].includes(seen.kind);
    if (news) refill(more, news, lists("h3"));
    unfold();
  };
}

/** Unter „Über“: die Version, ob es eine neuere gibt, und der Weg zurück. */
export function versionPart(server, renew) {
  const root = create("div", "", "versions");
  let facts = null;
  let known = "";
  /** Was beim Zurückgehen fehlte; `null`, solange niemand danach fragt. */
  let losses = null;

  const version = create("p");
  const state = create("p", "", "hint");
  const look = say(button("", "choice", () => act(look, () => lookForUpdates(server))), { text: "update.look" });
  const running = create("div");
  running.append(say(create("h4"), { text: "settings.version" }), version, state, look);

  const title = create("h4");
  const more = create("div", "", "more");
  const now = updateButton(() => act(now, () => updateNow(server, facts.neu.version)));
  const newer = create("div");
  newer.append(title, more, now);

  const before = create("p");
  const back = button("", "choice", async () => {
    await act(back, async () => {
      const { answer, trouble: refused } = await lossesOfGoingBack(server);
      losses = answer?.verloren ?? null;
      return { trouble: refused };
    });
    // Der Knopf ist weg, und was verloren ginge, steht vielleicht unter dem Rand.
    if (losses !== null) cancel.focus();
  });
  const loses = create("div", "", "loses");
  const really = button("", "main-button", () => act(really, async () => {
    const answer = await goBack(server, facts.vorige.version);
    losses = null;
    return answer;
  }));
  const cancel = say(button("", "quiet-button", () => {
    losses = null;
    show();
    back.focus();
  }), { text: "update.cancel" });
  const sure = create("div", "", "row");
  sure.append(really, cancel);
  const earlier = create("div");
  earlier.append(say(create("h4"), { text: "update.before" }), before, back, loses, sure);

  const trouble = create("p", "", "trouble");
  trouble.setAttribute("role", "alert");
  root.append(running, newer, earlier, trouble);

  const act = (node, work) => once(node, async () => {
    const answer = await work();
    write(trouble, answer.trouble ?? "");
    await renew();
    show();
  });

  const when = (time) => moment(time, facts.jetzt);

  function show() {
    write(version, known || text("settings.version_unknown"));
    const busy = Boolean(facts?.arbeit?.schritt);
    write(state, facts ? standing(facts, when) : "");
    look.hidden = !facts;
    look.disabled = busy;
    newer.hidden = !facts?.neu;
    if (facts?.neu) {
      write(title, text("update.news", { version: facts.neu.version }));
      refill(more, facts.neu, lists("h5"));
      now.disabled = busy;
    }
    earlier.hidden = !facts?.vorige;
    if (!facts?.vorige) return;
    const { version: last, zeit: until } = facts.vorige;
    write(before, text("update.before_since", { version: last, date: when(until) }));
    write(back, text("update.back", { version: last }));
    write(really, text("update.back_really", { version: last }));
    back.hidden = losses !== null;
    back.disabled = really.disabled = busy;
    loses.hidden = sure.hidden = losses === null;
    if (losses !== null) refill(loses, losses, lossesOf);
  }

  return {
    root,
    see(next) {
      // Was verloren ginge, gilt nur für die Version, nach der jemand fragte.
      if (facts?.vorige?.version !== next.vorige?.version) losses = null;
      facts = next;
      show();
    },
    /** @param {string} words was der Server über die laufende Version sagt */
    name(words) {
      known = words;
      show();
    },
  };
}

function lossesOf(losses) {
  if (!losses.length) return [say(create("p"), { text: "update.back_free" })];
  const list = create("ul");
  list.append(...losses.map((words) => create("li", words)));
  return [say(create("p", "", "warning"), { text: "update.back_loses" }), list, say(create("p", "", "hint"), { text: "update.back_keeps" })];
}
