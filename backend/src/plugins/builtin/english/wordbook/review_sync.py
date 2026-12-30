"""Bridge word_cards.db and the host's account-scoped, offline plugin outbox.

Keep built-in dictionaries local. Each device owns a snapshot per touched card,
so an offline device cannot overwrite another device's newer cloud record.
"""
import hashlib
import json
import logging
import sqlite3
import uuid
from datetime import datetime, timezone

NS = "review_v1"
log = logging.getLogger(__name__)


def init(db):
    db.execute("CREATE INDEX IF NOT EXISTS idx_review_events ON reviews(deck_id,word,reviewed_at)")
    db.execute("CREATE TABLE IF NOT EXISTS review_pending (key TEXT PRIMARY KEY, payload TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS review_seen (key TEXT PRIMARY KEY, stamp TEXT)")


def meta(db, key):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else ""


def _key(db, *parts):
    device = meta(db, "review_device")
    if not device:
        device = uuid.uuid4().hex
        db.execute("INSERT INTO meta VALUES ('review_device', ?)", (device,))
    return hashlib.sha256(json.dumps([device, *parts]).encode()).hexdigest()


def _queue(db, key, payload):
    db.execute("INSERT OR REPLACE INTO review_pending VALUES (?,?)",
               (key, json.dumps(payload, ensure_ascii=False)))
    db.execute("INSERT OR REPLACE INTO review_seen VALUES (?,?)", (key, payload["stamp"]))


def select_deck(db, deck):
    if meta(db, "selected_deck") == deck:
        return
    stamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    db.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)",
                   [("selected_deck", deck), ("selection_time", stamp)])
    _queue(db, _key(db, "selection"), {"selected": deck, "stamp": stamp})


def queue_card(db, deck, word=None):
    info = dict(db.execute("SELECT * FROM decks WHERE id=?", (deck,)).fetchone())
    payload = {"deck": info, "stamp": info["created_at"]}
    if word is not None:
        card = dict(db.execute("SELECT * FROM cards WHERE deck_id=? AND word=?", (deck, word)).fetchone())
        payload.update(card=card, stamp=card["updated_at"])
        # Historical scheduling lives in fsrs_state. Only the current day's
        # events are needed to restore the daily counter and new-card quota.
        payload["reviews"] = [list(r) for r in db.execute(
            "SELECT rating,reviewed_at,prev_due,next_due,was_new FROM reviews "
            "WHERE deck_id=? AND word=? AND reviewed_at>=? ORDER BY id",
            (deck, word, datetime.now(timezone.utc).date().isoformat()))]
    _queue(db, _key(db, deck, word), payload)


def bootstrap(db):
    if meta(db, "review_export_v1"):
        return
    db.execute("BEGIN IMMEDIATE")
    if meta(db, "review_export_v1"):
        db.commit()
        return
    for row in db.execute("SELECT id FROM decks WHERE builtin=0"):
        queue_card(db, row[0])
    for row in db.execute("SELECT deck_id,word FROM cards JOIN decks ON deck_id=decks.id "
                          "WHERE builtin=0 OR reps>0"):
        queue_card(db, *row)
    db.execute("INSERT INTO meta VALUES ('review_export_v1','1')")
    db.commit()


def flush(api, db):
    # The card and its pending snapshot are committed together. Failed handoff
    # (e.g. signed out) must not lose the grade or require grading again.
    try:
        for key, payload in db.execute("SELECT key,payload FROM review_pending").fetchall():
            api.data.set(NS, key, json.loads(payload))
            db.execute("DELETE FROM review_pending WHERE key=? AND payload=?", (key, payload))
            db.commit()
    except Exception:
        db.rollback()
        log.warning("英语复习进度已保存在本机，稍后重试入队", exc_info=True)


def _apply(db, data):
    stamp = data["stamp"]
    datetime.fromisoformat(stamp)
    if "selected" in data:
        if stamp > meta(db, "selection_time"):
            db.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)",
                           [("selected_deck", data["selected"]), ("selection_time", stamp)])
        return
    info = data["deck"]
    deck = info["id"]
    if not info["builtin"] and deck.startswith("custom-"):
        db.execute("INSERT OR IGNORE INTO decks VALUES (?,?,?,0,?)",
                   (deck, info["title"], info["short"], info["created_at"]))
    card = data.get("card")
    if not card:
        return
    word = card["word"]
    if card["deck_id"] != deck or card["updated_at"] != stamp:
        raise ValueError("inconsistent card")
    if card["fsrs_state"]:
        from fsrs import Card
        Card.from_dict(json.loads(card["fsrs_state"]))
    db.execute("""
        INSERT INTO cards(deck_id,word,phonetic,meaning,example,state,due_at,reps,lapses,
                          ease,last_rating,last_reviewed_at,fsrs_state,created_at,updated_at)
        VALUES(:deck_id,:word,:phonetic,:meaning,:example,:state,:due_at,:reps,:lapses,
               :ease,:last_rating,:last_reviewed_at,:fsrs_state,:created_at,:updated_at)
        ON CONFLICT(deck_id,word) DO UPDATE SET
          state=excluded.state,due_at=excluded.due_at,reps=excluded.reps,lapses=excluded.lapses,
          ease=excluded.ease,last_rating=excluded.last_rating,last_reviewed_at=excluded.last_reviewed_at,
          fsrs_state=excluded.fsrs_state,updated_at=excluded.updated_at,
          phonetic=excluded.phonetic,meaning=excluded.meaning,example=excluded.example
        WHERE (cards.state='new' AND excluded.state!='new')
           OR (cards.updated_at < excluded.updated_at AND
               (cards.state='new' OR excluded.state!='new'))
    """, card)
    for rating, at, prev, due, fresh in data.get("reviews", []):
        db.execute("""INSERT INTO reviews(deck_id,word,rating,reviewed_at,prev_due,next_due,was_new)
                      SELECT ?,?,?,?,?,?,? WHERE NOT EXISTS (
                        SELECT 1 FROM reviews WHERE deck_id=? AND word=? AND reviewed_at=?
                        AND rating=? AND next_due=?)""",
                   (deck, word, rating, at, prev, due, fresh, deck, word, at, rating, due))


def refresh(api, db):
    bootstrap(db)
    flush(api, db)
    cursor = None
    try:
        while True:
            rows = api.data.list(NS, limit=500, cursor=cursor)
            for item in rows:
                key, payload = item["record_id"], item["payload"]
                if not isinstance(payload, dict) or not isinstance(payload.get("stamp"), str):
                    continue
                seen = db.execute("SELECT stamp FROM review_seen WHERE key=?", (key,)).fetchone()
                if seen and seen[0] >= payload["stamp"]:
                    continue
                db.execute("SAVEPOINT incoming")
                try:
                    _apply(db, payload)
                    db.execute("INSERT OR REPLACE INTO review_seen VALUES (?,?)", (key, payload["stamp"]))
                except (KeyError, ValueError, TypeError, sqlite3.Error):
                    db.execute("ROLLBACK TO incoming")
                    log.warning("忽略无效的复习记录", exc_info=True)
                finally:
                    db.execute("RELEASE incoming")
            if len(rows) < 500:
                break
            cursor = rows[-1]["record_id"]
        db.commit()
    except Exception:
        db.rollback()
        log.warning("暂时无法读取同步进度，继续使用本机记录", exc_info=True)
