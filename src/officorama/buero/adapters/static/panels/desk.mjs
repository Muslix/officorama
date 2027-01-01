// Der Reiter „Pull Requests“ in der Git-Ansicht (Spec 3.16): verbinden, was offen ist, und die letzten Läufe auf dem Hauptbranch.

import { freshness, hostOf, nothingOpen, requests, runs, terms } from "../desks.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { roleColour } from "../room/colours.mjs";
import { text } from "../texts.mjs";

/**
 * @param {object} actions
 * @param {(office: string, address: string | null) => Promise<{trouble: string | null}>} actions.connect `null` trennt
 * @param {(office: string, token: string) => Promise<{trouble: string | null}>} actions.signIn
 * @param {(office: string) => Promise<void>} actions.refresh
 */
export function deskPanel({ connect, signIn, refresh }) {
  const root = create("div", "", "desk");
  let [office, remote] = [null, null];
  /** Ob der Nutzer ein anderes Token eintragen will, obwohl das alte noch gilt. */
  let replacing = false;

  const trouble = create("p", "", "told trouble");
  trouble.setAttribute("role", "status");
  const waiting = create("p", "", "hint");

  const offer = create("form", "", "offer");
  const [title, project, moved, about, plain] = [say(create("h3"), { text: "desk.title" }), create("p"), create("p", "", "moved"), create("p"), say(create("p", "", "moved"), { text: "desk.plain" })];
  const address = field("url", "desk.address");
  const confirm = create("button", "", "choice");
  address.input.addEventListener("input", warn);
  offer.append(title, project, moved, about, address.root, plain, confirm);
  offer.addEventListener("submit", (event) => {
    event.preventDefault();
    act(confirm, () => connect(office.id, address.root.hidden ? remote.server : address.input.value));
  });

  const login = create("form", "", "login");
  const secret = field("password", null);
  secret.input.autocomplete = "off";
  secret.input.spellcheck = false;
  say(secret.hint, { text: "desk.token_hint" });
  const save = say(create("button", "", "choice"), { text: "desk.save" });
  const pageOfTokens = say(outward(), { text: "desk.token_page" });
  const row = create("div", "", "row");
  row.append(save, pageOfTokens);
  login.append(secret.root, row);
  login.addEventListener("submit", (event) => {
    event.preventDefault();
    act(save, async () => {
      const result = await signIn(office.id, secret.input.value);
      // Das Token bleibt nicht in der Seite.
      if (!result.trouble) [secret.input.value, replacing] = ["", false];
      return result;
    });
  });

  const nothing = create("p", "", "hint");
  const list = create("ul", "", "requests");
  const rest = outward();
  const main = create("h3");
  const none = create("p", "", "hint");
  const log = create("ul", "", "runs");
  const found = create("div", "", "found");
  found.append(nothing, list, rest, main, none, log);

  const link = create("details", "", "link");
  const place = outward();
  const kept = say(create("p", "", "hint"), { text: "desk.kept" });
  const replace = say(button("", "choice", () => {
    replacing = true;
    login.hidden = false;
    secret.input.focus();
  }), { text: "desk.replace" });
  const cut = say(button("", "choice", () => act(cut, () => connect(office.id, null))), { text: "desk.disconnect", title: "desk.disconnect_hint" });
  const tools = create("div", "", "row");
  tools.append(replace, cut);
  const where = create("p");
  where.append(place);
  link.append(create("summary"), where, kept, tools);

  root.append(trouble, waiting, offer, login, found, link);

  async function act(press, work) {
    const mine = office.id;
    await once(press, async () => {
      const { trouble: why } = await work();
      if (office?.id !== mine) return;
      write(trouble, why ?? "");
      if (!why) await refresh(mine);
    });
  }

  function warn() {
    plain.hidden = !(address.root.hidden ? remote.server : address.input.value).trim().toLowerCase().startsWith("http:");
  }

  function showOffer({ dienst, bisher }) {
    write(project, text("desk.project", { project: dienst.projekt, server: hostOf(dienst.server) }));
    write(moved, bisher ? text("desk.moved", { server: hostOf(bisher) }) : "");
    write(about, terms(dienst));
    address.root.hidden = dienst.fest;
    write(address.hint, text("desk.address_hint", { host: hostOf(dienst.server) }));
    // Nur beim ersten Mal: Sonst überschriebe jeder Stand, was der Nutzer gerade tippt.
    if (address.input.dataset.of !== `${office.id} ${dienst.server}`) {
      address.input.dataset.of = `${office.id} ${dienst.server}`;
      address.input.value = dienst.server;
    }
    write(confirm, text("desk.confirm", { server: hostOf(dienst.server) }));
    warn();
  }

  function showFound(answer, now) {
    const { stand, dienst } = answer;
    write(nothing, nothingOpen(answer));
    keyed(list, requests(answer, office, now), requestRow, (line, each) => {
      const [head, about, marks] = line.children;
      write(head.children[0], each.number);
      write(head.children[1], each.title);
      head.children[1].href = each.page;
      write(about.children[0], each.branch);
      write(about.children[1], each.by);
      about.children[1].classList.toggle("here", Boolean(each.person));
      about.children[1].style.setProperty("--role", roleColour(each.person?.rolle ?? "", office));
      refill(marks, each.marks, (all) => all.map(({ words, tone }) => create("li", words, tone)));
    });
    rest.hidden = stand.offen <= stand.pull_requests.length;
    rest.href = `${dienst.seite}/pulls`;
    write(rest, rest.hidden ? "" : text("desk.less", { shown: stand.pull_requests.length, count: stand.offen, server: hostOf(dienst.server) }));
    main.hidden = !stand.hauptbranch;
    write(main, stand.hauptbranch ? text("desk.runs", { branch: stand.hauptbranch }) : "");
    write(none, stand.hauptbranch && !stand.laeufe.length ? text("desk.no_runs", { branch: stand.hauptbranch }) : "");
    keyed(log, runs(answer, now), runRow, (line, each) => {
      const [state, title, when, failed] = line.children;
      write(state, each.state);
      state.className = `state ${each.tone}`;
      write(title, each.title);
      title.href = each.page;
      write(when, each.when);
      write(failed, each.failed);
    });
  }

  return {
    root,
    /** @param {{answer: object | null, trouble: string | null}} known */
    show(known, next, now) {
      const { answer } = known;
      if (next.id !== office?.id) {
        [replacing, secret.input.value, link.open] = [false, "", false];
        write(trouble, "");
      }
      office = next;
      remote = answer?.dienst ?? null;
      const connected = Boolean(answer?.verbunden);
      const problem = known.trouble ?? answer?.problem ?? "";
      const forgejo = connected && remote.art === "forgejo";
      write(waiting, waitingFor(known, connected, problem));
      waiting.classList.toggle("trouble", Boolean(problem));
      offer.hidden = !remote || connected;
      if (!offer.hidden) showOffer(answer);
      login.hidden = !(forgejo && (answer.anmelden || replacing));
      if (forgejo) {
        write(secret.name, text("desk.token", { server: hostOf(remote.server) }));
        pageOfTokens.href = `${remote.server}/user/settings/applications`;
      }
      found.hidden = !connected || !answer.stand;
      if (!found.hidden) showFound(answer, now);
      // Trennen geht auch, wenn origin nicht mehr zum bestätigten Server führt.
      const before = answer?.bisher ?? null;
      link.hidden = !connected && !before;
      if (link.hidden) return;
      write(link.firstChild, [text("desk.connection"), freshness(answer)].filter(Boolean).join(" · "));
      write(place, connected ? text("desk.project", { project: remote.projekt, server: hostOf(remote.server) }) : hostOf(before));
      if (connected) place.href = remote.seite;
      else place.removeAttribute("href");
      kept.hidden = !answer.token;
      replace.hidden = !answer.token || !login.hidden;
    },
  };

  function waitingFor({ answer }, connected, problem) {
    if (problem) return problem;
    if (!answer) return text("branches.loading");
    if (!remote) return text("desk.no_server");
    return connected && !answer.stand ? text("desk.asking", { server: hostOf(remote.server) }) : "";
  }
}

function requestRow() {
  const line = create("li");
  const head = create("div", "", "head");
  head.append(create("span", "", "number"), outward());
  const about = create("p", "", "about");
  about.append(create("code"), create("span", "", "by"));
  line.append(head, about, create("ul", "", "marks"));
  return line;
}

function runRow() {
  const line = create("li");
  line.append(create("span", "", "state"), outward(), create("span", "", "when"), create("span", "", "failed"));
  return line;
}

/** Eine Seite im Browser des Nutzers. Sie erfährt nicht, woher er kommt. */
function outward() {
  const link = create("a");
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function field(type, name) {
  const root = create("label", "", "wanted");
  const words = create("span");
  if (name) say(words, { text: name });
  const input = create("input");
  input.type = type;
  input.required = true;
  const hint = create("span", "", "hint");
  root.append(words, input, hint);
  return { root, name: words, input, hint };
}
