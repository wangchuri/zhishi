"""Exercise the real SQLite card scheduler with isolated devices and a shared plugin store."""
from types import SimpleNamespace

import pytest

from src.plugins.builtin.english.wordbook import review_store as store


class Data:
    offline = False

    def __init__(self):
        self.rows = {}

    def set(self, namespace, key, value):
        if self.offline:
            raise OSError("offline")
        self.rows[key] = value

    def list(self, namespace, *, cursor, limit):
        keys = [k for k in sorted(self.rows) if not cursor or k > cursor]
        return [{"record_id": k, "payload": self.rows[k]} for k in keys[:limit]]


@pytest.fixture
def devices(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "builtin_decks", lambda: [
        dict(id=d, title=d, short=d, words=[{"word": "alpha"}, {"word": "beta"}])
        for d in ("cet4", "cet6")
    ])
    cloud = Data()
    return [SimpleNamespace(data_dir=tmp_path / name, data=cloud) for name in ("a", "b")]


def test_restart_and_cross_device(devices):
    a, b = devices
    store.decks(a)
    store.select_deck(a, "cet6")
    assert store.decks(b)["selected_deck"] == "cet6"
    store.grade(a, deck_id="cet6", word="alpha", rating="good")
    for device in (a, b, b):
        assert store.decks(device)["selected_deck"] == "cet6"
        result = store.next_card(device, "cet6")
        assert result["card"]["word"] == "beta"
        assert result["reviewed_today"] == 1
        assert result["new_total"] == 1
    store.grade(b, deck_id="cet6", word="beta", rating="easy")
    store.decks(a)
    assert store.next_card(a, "cet6")["reviewed_today"] == 2
    other = SimpleNamespace(data_dir=a.data_dir.parent / "other", data=Data())
    assert store.decks(other)["selected_deck"] == ""
    assert store.next_card(other, "cet6")["reviewed_today"] == 0


def test_offline_custom_deck_retries(devices):
    a, b = devices
    store.decks(a)
    a.data.offline = True
    deck = store.create_deck(a, "我的词书")["deck_id"]
    store.add_card(a, deck_id=deck, word="apple", meaning="苹果")
    store.grade(a, deck_id=deck, word="apple", rating="good")
    assert store.next_card(a, deck)["reviewed_today"] == 1
    a.data.offline = False
    store.decks(a)
    assert store.decks(b)["selected_deck"] == deck
    assert store.next_card(b, deck)["reviewed_today"] == 1
    conn = store._connect(b)
    try:
        card = conn.execute("SELECT * FROM cards WHERE deck_id=?", (deck,)).fetchone()
        assert card["meaning"] == "苹果"
        assert card["reps"] == 1 and card["fsrs_state"] and card["due_at"]
    finally:
        conn.close()


def test_upgrade_exports_existing_progress_once(devices):
    a, b = devices
    store.grade(a, deck_id="cet4", word="alpha", rating="hard")
    a.data.rows.clear()
    store.decks(a)
    store.decks(b)
    assert store.next_card(b, "cet4")["reviewed_today"] == 1
    assert len(a.data.rows) == 1


def test_host_outbox_push_and_pull(db, devices, monkeypatch):
    from src.models.plugin import PluginData
    from src.plugins import data_store, data_sync

    a, b = devices
    a.data = b.data = SimpleNamespace(
        set=lambda ns, key, value: data_store.set_record(db, "english", ns, key, value),
        list=lambda ns, **opts: data_store.list_records(db, "english", ns, **opts),
    )
    cloud = {}
    monkeypatch.setattr(data_sync, "schedule_push", lambda: None)
    monkeypatch.setattr(data_sync, "_access_token", lambda _: "token")

    def post(path, token, body):
        cloud.update(body["tables"])
        return {"written": {k: [r["id"] for r in rows] for k, rows in cloud.items()},
                "accepted": 2, "skipped_ids": {}}

    monkeypatch.setattr(data_sync, "_post", post)
    monkeypatch.setattr(data_sync, "_get", lambda *args, **kwargs: {
        "tables": cloud, "next_seq": 2, "has_more": False,
    })
    store.decks(a)
    store.grade(a, deck_id="cet6", word="alpha", rating="good")
    assert data_sync.push(db)["pushed"] == 2
    assert set(cloud) == {"plugin:english:review_v1"}
    # Simulate an empty plugin cache on a second device, leaving the source SQLite intact.
    db.query(PluginData).filter_by(plugin_id="english").delete()
    db.commit()
    assert data_sync.pull(db)["applied"] == 2
    assert store.decks(b)["selected_deck"] == "cet6"
    assert store.next_card(b, "cet6")["card"]["word"] == "beta"


def test_out_of_order_and_invalid_records(devices):
    a, b = devices
    store.decks(a)
    store.grade(a, deck_id="cet4", word="alpha", rating="good")
    old = dict(a.data.rows)
    store.decks(b)
    store.grade(b, deck_id="cet4", word="alpha", rating="easy")
    b.data.rows = {"bad": {"stamp": "invalid"}, **old}
    store.decks(b)
    conn = store._connect(b)
    try:
        assert conn.execute("SELECT last_rating FROM cards WHERE deck_id='cet4' AND word='alpha'").fetchone()[0] == "easy"
    finally:
        conn.close()
