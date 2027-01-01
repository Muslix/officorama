"""Zeile für Zeile der Aufbau aus docs/spec.md, 3.2. Alle Inhalte sind erfunden."""

import json
from dataclasses import replace
from datetime import datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.shared.language import sentence
from officorama.sitzungen.adapters.transcript_rows import entries
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.events import (
    Answered,
    Compacted,
    EffortSet,
    Ending,
    Entry,
    MessageReceived,
    MessageSent,
    Said,
    Spent,
    Titled,
    Told,
    ToolFinished,
    ToolStarted,
    TurnEnded,
    UserWrote,
    Woken,
)
from officorama.sitzungen.domain.tokens import Tokens

STAMP = "2026-12-28T09:00:00.250Z"
AT = datetime.fromisoformat(STAMP)


def read(kind: str, /, **values: object) -> tuple[Entry, ...] | None:
    row = {"parentUuid": "u-1", "type": kind, "timestamp": STAMP} | values
    return entries(json.dumps(row, separators=(",", ":")).encode())


def helper_read(kind: str, /, **values: object) -> tuple[Entry, ...] | None:
    """Dieselbe Zeile, aber aus der Datei eines Helfers."""
    row = {"type": kind, "timestamp": STAMP} | values
    return entries(json.dumps(row).encode(), "h-1")


def user(content: object, **values: object) -> tuple[Entry, ...] | None:
    return read("user", message={"role": "user", "content": content}, **values)


def assistant(*blocks: object, model: str = "claude-opus-5-6") -> tuple[Entry, ...] | None:
    return read("assistant", message={"id": "msg_1", "model": model, "content": list(blocks)})


def result(**values: object) -> dict[str, object]:
    return {"type": "tool_result", "tool_use_id": "t-1"} | values


READS = sentence("doing.reads", what="tor.gd")


def test_a_tool_begins() -> None:
    given = {"command": "godot --path game", "description": "Startet das Spiel"}
    started = ToolStarted(AT, "t-1", "Bash", Activity.TESTING, "Startet das Spiel")
    assert read("call-started", toolUseId="t-1", name="Bash", input=given) == (started,)


def test_the_answer_names_the_same_call() -> None:
    use = {"type": "tool_use", "id": "t-1", "name": "Read", "input": {"file_path": "tor.gd"}}
    assert assistant({"type": "text", "text": "Ich sehe nach."}, use) == (
        Answered(AT, "msg_1"),
        Said(AT, "Ich sehe nach."),
        ToolStarted(AT, "t-1", "Read", Activity.READING, READS, answer="msg_1"),
    )


@pytest.mark.parametrize(
    ("block", "row", "failed", "cancelled"),
    [
        (result(is_error=False, content="ok"), {}, False, False),
        (result(content=[{"type": "text", "text": "ok"}]), {}, False, False),
        (result(is_error=True, content="Exit code 1"), {}, True, False),
        (result(is_error=True), {}, True, False),
        (result(is_error=True, content="Nein"), {"toolDenialKind": "user-rejected"}, False, True),
        (result(is_error=True, content="Nein"), {"toolDenialKind": "permission-rule"}, True, False),
        (result(content="halb"), {"toolUseResult": {"interrupted": True}}, False, True),
        (
            result(is_error=True, content="The user doesn't want to proceed with this tool use."),
            {},
            False,
            True,
        ),
        (
            result(is_error=True, content="[Request interrupted by user for tool use]"),
            {},
            False,
            True,
        ),
    ],
)
def test_a_tool_ends(
    block: dict[str, object], row: dict[str, object], failed: bool, cancelled: bool
) -> None:
    error = block.get("content", "") if failed else ""
    assert user([block], **row) == (ToolFinished(AT, "t-1", failed, cancelled, str(error)),)


OVER = "<task-notification>\n<task-id>b7</task-id>\n<status>{}</status>\n</task-notification>"


@pytest.mark.parametrize(
    ("block", "told", "task", "over"),
    [
        (result(content="läuft"), {"backgroundTaskId": "b7"}, "b7", ()),
        (result(content="weg"), {"task_id": "b7", "message": "weg"}, "", ("b7",)),
        (result(content="weg"), {"shell_id": "b7"}, "", ("b7",)),
        (result(content="Nein", is_error=True), {"task_id": "b7"}, "", ()),
        (result(content=OVER.format("completed")), {}, "", ("b7",)),
        (result(content=OVER.format("running")), {}, "", ()),
    ],
)
def test_a_command_in_the_background_begins_and_ends(
    block: dict[str, object], told: dict[str, object], task: str, over: tuple[str, ...]
) -> None:
    found = user([block], toolUseResult=told)
    assert found
    [ended] = found
    assert isinstance(ended, ToolFinished)
    assert (ended.task, ended.over) == (task, over)


def test_a_message_to_another_session() -> None:
    given = {"to": "Grafik", "summary": "Tor fertig", "message": "Das Tor ist fertig."}
    use = {"type": "tool_use", "id": "t-1", "name": "SendMessage", "input": given}
    sent = MessageSent(AT, "t-1", "Grafik", "Tor fertig", "Das Tor ist fertig.")
    assert sent in (assistant(use) or ())


def test_a_message_that_is_no_text() -> None:
    given = {"to": "Grafik", "message": {"type": "shutdown_request"}}
    use = {"type": "tool_use", "id": "t-1", "name": "SendMessage", "input": given}
    assert MessageSent(AT, "t-1", "Grafik", "", "") in (assistant(use) or ())


def test_a_message_arrives() -> None:
    origin = {"kind": "peer", "name": "Spiel", "from": "uds:x", "body": "Das Tor ist fertig."}
    received = MessageReceived(AT, "Spiel", "uds:x", "Das Tor ist fertig.")
    assert user("<peer>…</peer>", origin=origin) == (received,)
    del origin["body"]
    raw = (MessageReceived(AT, "Spiel", "uds:x", "Roh"),)
    assert user("Roh", origin=origin) == raw
    assert user("Roh", origin=origin, isMeta=True) == raw  # im Terminal nicht zu sehen


def test_the_user_writes() -> None:
    assert user("Bau ein Tor", origin={"kind": "human"}) == (UserWrote(AT, "Bau ein Tor"),)
    blocks = [{"type": "image"}, {"type": "text", "text": "So eins"}]
    assert user(blocks, origin={"kind": "human"}) == (UserWrote(AT, "So eins"),)


@pytest.mark.parametrize(
    ("attachment", "found"),
    [
        (
            {"commandMode": "prompt", "prompt": "Und eine Tür"},
            UserWrote(AT, "Und eine Tür", meanwhile=True),
        ),
        (
            {"origin": {"kind": "peer", "name": "Spiel", "from": "x", "body": "Da"}, "prompt": "…"},
            MessageReceived(AT, "Spiel", "x", "Da"),
        ),
        (
            {"commandMode": "task-notification", "prompt": "Helfer fertig"},
            Told(AT, "Helfer fertig"),
        ),
    ],
)
def test_what_is_written_during_a_turn(attachment: dict[str, object], found: Entry) -> None:
    queued = {"type": "queued_command"} | attachment
    assert read("attachment", attachment=queued) == (found,)
    assert helper_read("attachment", attachment=queued) == ()


def test_what_a_hook_tells_during_a_turn() -> None:
    about: dict[str, object] = {"type": "hook_additional_context", "hookEvent": "PostToolUse"}
    said = about | {"content": ["Eins", 2, "Drei"]}
    assert read("attachment", attachment=said) == (Told(AT, "Eins"), Told(AT, "Drei"))
    assert read("attachment", attachment=about | {"content": "Eins"}) == (Told(AT, "Eins"),)
    assert helper_read("attachment", attachment=said) == ()


def test_other_attachments_are_none_of_our_business() -> None:
    nested = {"type": "file", "content": {"type": "user"}}
    assert read("attachment", attachment=nested) == ()


@pytest.mark.parametrize(
    ("text", "row"),
    [
        ("Zusammenfassung", {"isCompactSummary": True}),
        ("Nur zu sehen", {"isVisibleInTranscriptOnly": True}),
        ("Hinweis", {"isMeta": True, "origin": None}),
        ("<local-command-stdout>ok</local-command-stdout>", {}),
        ("<command-name>/clear</command-name>", {}),
    ],
)
def test_not_every_user_row_is_an_input(text: str, row: dict[str, object]) -> None:
    assert user(text, **({"origin": {"kind": "human"}} | row)) == ()


def test_a_turn_can_begin_without_anyone_writing() -> None:
    assert user("Helfer fertig", origin={"kind": "task-notification"}) == (
        Woken(AT, "Helfer fertig"),
    )


@pytest.mark.parametrize("suffix", ["", " for tool use"])
def test_the_user_interrupts(suffix: str) -> None:
    text = f"[Request interrupted by user{suffix}]"
    assert user([{"type": "text", "text": text}]) == (TurnEnded(AT, Ending.INTERRUPTED),)


def test_an_api_error_ends_the_turn() -> None:
    broken = TurnEnded(AT, Ending.BROKEN, reason="API Error: 500")
    assert assistant({"type": "text", "text": "API Error: 500"}, model="<synthetic>") == (broken,)


@pytest.mark.parametrize(("row", "helpers"), [({}, 0), ({"pendingBackgroundAgentCount": 2}, 2)])
def test_a_turn_ends(row: dict[str, object], helpers: int) -> None:
    assert read("system", subtype="turn_duration", **row) == (TurnEnded(AT, Ending.DONE, helpers),)


def test_other_notes_of_the_system_mean_nothing() -> None:
    assert read("system", subtype="local_command") == ()


def test_the_context_is_compacted() -> None:
    about = {"trigger": "auto", "preTokens": 370000}
    compacted = read("system", subtype="compact_boundary", compactMetadata=about)
    assert compacted == (Compacted(AT, 370000),)
    assert read("system", subtype="compact_boundary") == (Compacted(AT, None),)


def test_titles_and_effort() -> None:
    assert read("ai-title", aiTitle="Tor bauen") == (Titled("Tor bauen", chosen=False),)
    assert read("custom-title", customTitle="Mein Tor") == (Titled("Mein Tor", chosen=True),)
    assert read("api-request", params={"output_config": {"effort": "xhigh"}}) == (
        EffortSet("xhigh"),
    )
    # Ein Modell ohne Stufen: Die des vorigen gilt dann nicht mehr.
    assert read("api-request", params={}) == (EffortSet(None),)


def test_a_helper_only_uses_tools() -> None:
    use = {"type": "tool_use", "id": "t-1", "name": "Read", "input": {"file_path": "tor.gd"}}
    message = {"id": "msg_9", "model": "claude-opus-5-6", "content": [use]}
    started = ToolStarted(AT, "t-1", "Read", Activity.READING, READS, "h-1", "msg_9")
    assert read("assistant", isSidechain=True, agentId="h-1", message=message) == (started,)
    assert helper_read("assistant", message=message) == (started,)
    # Sein Auftrag, seine Fehler, sein Zugende und sein Aufwand sind nicht die der Sitzung.
    assert user("Such das Tor", isSidechain=True, origin={"kind": "human"}) == ()
    assert user("[Request interrupted by user]", isSidechain=True) == ()
    error: dict[str, object] = {"model": "<synthetic>", "content": "Fehler"}
    assert helper_read("assistant", message=error) == ()
    assert helper_read("system", subtype="turn_duration") == ()
    assert helper_read("api-request", params={"output_config": {"effort": "low"}}) == ()


@pytest.mark.parametrize(
    "line",
    [
        b'{"type":"last-prompt","lastPrompt":"x"}',
        b'{"type":"user","message":{"content":"halb',
        b'["type","user",{"type":"user"}]',
        b'{"type":"neuheit","x":{"type":"user"}}',
        b'{"type":"user"}',
        b'{"type":"user","timestamp":"gestern","message":{"content":"x"}}',
        b'{"type":"user","timestamp":"2026-12-28T10:00:00","message":{"content":"x"}}',
        b'{"type":"user","timestamp":"2026-12-28T10:00:00Z","message":{"content":5}}',
        b'{"type":"call-started","timestamp":"2026-12-28T10:00:00Z","toolUseId":"t"}',
        b'{"type":"ai-title"}',
        b'{"type":"user","message":"\xff"}',
        b'{"type":"user","message":' + b"[" * 200_000,
    ],
)
def test_what_we_do_not_understand_is_skipped(line: bytes) -> None:
    assert entries(line) is None


KINDS = ["call-started", "assistant", "user", "system", "api-request", "ai-title", "attachment"]
KEYS = [
    *("message", "content", "type", "origin", "kind", "name", "input", "id", "text", "params"),
    *("toolUseId", "tool_use_id", "is_error", "output_config", "effort", "attachment", "prompt"),
    *("subtype", "isSidechain", "agentId", "to", "compactMetadata"),
]
ANY = st.recursive(
    st.none() | st.booleans() | st.integers() | st.sampled_from(["tool_use", "tool_result", "x"]),
    lambda inner: (
        st.lists(inner, max_size=3) | st.dictionaries(st.sampled_from(KEYS), inner, max_size=5)
    ),
    max_leaves=20,
)


@given(st.sampled_from(KINDS), st.dictionaries(st.sampled_from(KEYS), ANY))
def test_no_shape_of_a_row_is_an_error(kind: str, row: dict[str, object]) -> None:
    found = entries(json.dumps(row | {"type": kind, "timestamp": STAMP}).encode())
    assert found is None or isinstance(found, tuple)


def test_an_answer_says_what_it_cost() -> None:
    usage = {
        "input_tokens": 3,
        "cache_creation_input_tokens": 900,
        "cache_creation": {"ephemeral_5m_input_tokens": 200, "ephemeral_1h_input_tokens": 700},
        "cache_read_input_tokens": 5000,
        "output_tokens": 40,
    }
    message: dict[str, object] = {"id": "msg_1", "model": "claude-opus-5-6", "content": []}
    message["usage"] = usage
    spent = Spent(AT, "msg_1", "claude-opus-5-6", Tokens(3, 200, 700, 5000, 40))
    assert read("assistant", message=message) == (Answered(AT, "msg_1"), spent)
    assert helper_read("assistant", message=message) == (replace(spent, helper="h-1"),)
    bare = message | {"usage": {"output_tokens": 7, "cache_creation_input_tokens": 5}}
    less = Spent(AT, "msg_1", "claude-opus-5-6", Tokens(0, 5, 0, 0, 7))
    assert read("assistant", message=bare) == (Answered(AT, "msg_1"), less)


def test_the_same_input_is_recognised() -> None:
    def digest(command: str) -> int:
        use = {"type": "tool_use", "id": "t-1", "name": "Bash", "input": {"command": command}}
        found = assistant(use)
        assert found
        assert isinstance(found[-1], ToolStarted)
        return found[-1].given

    assert digest("ls") == digest("ls")
    assert digest("ls") != digest("ls -l")
