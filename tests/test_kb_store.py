import json
import os

import pytest

from teamkb.store import KBError, Note, Store, find_pii, normalize_tags, slugify


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "kb")
    s.init()
    return s


def test_init_is_idempotent(tmp_path):
    s = Store(tmp_path / "kb")
    assert s.init() is True
    assert s.init() is False
    assert (tmp_path / "kb" / ".kb").is_file()
    assert "merge=union" in (tmp_path / "kb" / ".gitattributes").read_text()


def test_requires_init(tmp_path):
    with pytest.raises(KBError, match="kb init"):
        Store(tmp_path / "nope").list()


def test_add_and_get_markdown(store):
    note, warnings = store.add(
        "Supplier terms", body="Net 30.\nCall before noon.", tags=["vendor", "Terms"], owner="books"
    )
    assert note.id == "supplier-terms"
    assert warnings == []
    got = store.get("supplier-terms")
    assert got.body == "Net 30.\nCall before noon."
    assert got.tags == ["terms", "vendor"]
    assert got.owner == "books"
    assert got.created
    assert got.created == got.updated
    text = (store.notes_dir / "supplier-terms.md").read_text()
    assert text.startswith("---\nid: supplier-terms\n")


def test_add_json_note(store):
    note, _ = store.add("Reorder points", kind="json", data={"tubes-700c": 12, "chain-11s": 4})
    got = store.get(note.id)
    assert got.kind == "json"
    assert got.data == {"tubes-700c": 12, "chain-11s": 4}
    raw = json.loads((store.notes_dir / f"{note.id}.json").read_text())
    assert raw["data"]["chain-11s"] == 4


def test_ids_do_not_collide(store):
    a, _ = store.add("Holiday hours")
    b, _ = store.add("Holiday hours")
    assert (a.id, b.id) == ("holiday-hours", "holiday-hours-2")


def test_explicit_id_validation(store):
    store.add("x", note_id="my-note")
    with pytest.raises(KBError, match="already exists"):
        store.add("y", note_id="my-note")
    with pytest.raises(KBError, match="invalid id"):
        store.add("y", note_id="Bad ID!")


def test_title_with_colon_and_newline_round_trips(store):
    note, _ = store.add("Rule: one\nline two", body="b")
    assert store.get(note.id).title == "Rule: one\nline two"


def test_empty_title_and_bad_kind(store):
    with pytest.raises(KBError):
        store.add("   ")
    with pytest.raises(KBError):
        store.add("t", kind="xml")


@pytest.mark.parametrize(
    "secret",
    [
        "key is xai-" + "a" * 30,
        "token ghp_" + "b" * 30,
        "password: hunter2hunter2",
        "-----BEGIN RSA PRIVATE KEY-----",  # privacy-check: ignore (test fixture)
        "AKIA" + "ABCDEFGHIJKLMNOP",
    ],
)
def test_secrets_are_refused(store, secret):
    with pytest.raises(KBError, match="secret"):
        store.add("creds", body=secret)
    assert not list(store.notes_dir.iterdir())


def test_secret_refused_on_edit_and_note_unchanged(store):
    store.add("n", body="fine")
    with pytest.raises(KBError):
        store.edit("n", append="api_key=abcdef123456")
    assert store.get("n").body == "fine"
    assert len(store.history("n")) == 1


def test_pii_warns_but_saves(store):
    _, warnings = store.add("Callback", body="Call 555-201-3344 or mail pat@example.com")
    assert "phone number" in warnings
    assert "email address" in warnings
    assert store.exists("callback")


def test_find_pii_clean_text():
    assert find_pii("Order 20 tubes on Monday") == []


def test_search_ranks_title_hits(store):
    store.add("Brake pads", body="Order resin pads", tags=["stock"])
    store.add("Weekly order", body="brake cables and pads")
    store.add("Hours", body="closed sundays")
    hits = store.search("brake pads")
    assert [n.id for _, n in hits] == ["brake-pads", "weekly-order"]
    assert store.search("SUNDAYS")[0][1].id == "hours"
    assert store.search("brake", tags=["stock"])[0][1].id == "brake-pads"
    with pytest.raises(KBError):
        store.search("   ")


def test_search_json_content(store):
    store.add("Reorder", kind="json", data={"item": "tubeless valves"})
    assert store.search("valves")[0][1].id == "reorder"


def test_list_filters(store):
    store.add("a", owner="books", agent="chief", tags=["money"])
    store.add("b", owner="front-desk", agent="desk")
    assert [n.id for n in store.list(owner="BOOKS")] == ["a"]
    assert [n.id for n in store.list(agent="desk")] == ["b"]
    assert [n.id for n in store.list(tags=["money"])] == ["a"]
    assert len(store.list()) == 2


def test_edit_keeps_history_and_versions(store):
    store.add("Policy", body="v1 text", agent="chief")
    _, _, changed = store.edit("policy", body="v2 text", agent="books")
    assert changed
    store.edit("policy", append="v3 line", add_tags=["rules"], agent="chief")
    hist = store.history("policy")
    assert [h["version"] for h in hist] == [1, 2, 3]
    assert [h["agent"] for h in hist] == ["chief", "books", "chief"]
    assert store.get("policy", version=1).body == "v1 text"
    assert store.get("policy", version=2).body == "v2 text"
    assert store.get("policy", version=3).body == "v2 text\nv3 line"
    assert store.get("policy").tags == ["rules"]
    with pytest.raises(KBError, match="versions"):
        store.get("policy", version=9)


def test_edit_noop_does_not_log(store):
    store.add("n", body="same")
    _, _, changed = store.edit("n", body="same")
    assert not changed
    assert len(store.history("n")) == 1


def test_edit_title_owner_and_tags(store):
    store.add("n", tags=["a", "b"])
    note, _, _ = store.edit("n", title="New title", owner="qa", remove_tags=["a"])
    assert (note.title, note.owner, note.tags) == ("New title", "qa", ["b"])


def test_edit_json(store):
    store.add("cfg", kind="json", data={"a": 1})
    store.edit("cfg", data={"a": 2}, set_data=True)
    assert store.get("cfg").data == {"a": 2}
    assert store.get("cfg", version=1).data == {"a": 1}
    with pytest.raises(KBError, match="JSON note"):
        store.edit("cfg", body="text")
    store.add("md")
    with pytest.raises(KBError, match="Markdown"):
        store.edit("md", data={}, set_data=True)


def test_missing_note(store):
    with pytest.raises(KBError, match="no note"):
        store.get("ghost")
    with pytest.raises(KBError, match="no note"):
        store.history("ghost")


def test_no_temp_files_left(store):
    for i in range(5):
        store.add(f"n{i}", body="x" * 1000)
    assert not [p for p in store.notes_dir.iterdir() if p.name.startswith(".tmp-")]


def test_verify_healthy_and_problems(store):
    store.add("good", body="ok")
    assert store.verify() == []
    (store.notes_dir / "broken.md").write_text("no front matter")
    (store.notes_dir / ".tmp-abc").write_text("partial")
    (store.history_dir / "orphan.jsonl").write_text("{}\n")
    (store.notes_dir / "wrongid.md").write_text("---\nid: other\ntitle: t\n---\n\nx\n")
    problems = "\n".join(store.verify())
    assert "broken.md: cannot parse" in problems
    assert "leftover temp file" in problems
    assert "orphan.jsonl: no matching note" in problems
    assert "wrongid.md: id field says 'other'" in problems
    with pytest.raises(KBError, match="damaged"):
        store.get("broken")


def test_verify_uninitialized(tmp_path):
    assert "no knowledge base marker" in Store(tmp_path).verify()[0]


def test_survives_reset_by_copying_folder(store, tmp_path):
    """A 'reset' is a fresh machine with only the synced folder: everything comes back."""
    store.add("Opening checklist", body="lights, till, pumps", tags=["daily"])
    store.edit("opening-checklist", append="unlock bike rack")
    import shutil

    new_root = tmp_path / "new-machine" / "kb"
    shutil.copytree(store.root, new_root)
    fresh = Store(new_root)
    assert fresh.verify() == []
    assert fresh.get("opening-checklist").body.endswith("unlock bike rack")
    assert len(fresh.history("opening-checklist")) == 2


def test_helpers():
    assert slugify("  Hello, World!! ") == "hello-world"
    assert slugify("!!!") == "note"
    assert normalize_tags(["B,a", "#a", " c "]) == ["a", "b", "c"]
    with pytest.raises(KBError):
        normalize_tags(["bad tag"])


def test_note_parse_errors():
    with pytest.raises(KBError):
        Note.parse("---\nid: x\n", "md")
    with pytest.raises(KBError):
        Note.parse("---\nnot a pair\n---\n", "md")
    with pytest.raises(KBError):
        Note.parse("---\ntitle: x\n---\n", "md")
    with pytest.raises(KBError):
        Note.parse("[]", "json")


def test_files_are_lf_and_utf8(store):
    store.add("Café hours", body="Ouvert 9h–17h")
    raw = (store.notes_dir / "caf-hours.md").read_bytes()
    assert b"\r\n" not in raw
    assert "Ouvert 9h–17h" in raw.decode("utf-8")
    assert os.path.getsize(store.history_dir / "caf-hours.jsonl") > 0
