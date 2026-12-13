"""Durable personal memory. Raw trades and session files remain authoritative."""
from contextlib import contextmanager, closing
import json
import re
import sqlite3
from uuid import NAMESPACE_URL, uuid4, uuid5

from .memory_policy import normalized, refresh
from .files import FileError
from .sessions import timestamp
from .storage import digest


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def fingerprint(value):
    return digest(encode(value).encode())


def terms(text):
    words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.casefold())
    return {token for word in words for token in (
        [word] if word.isascii() or len(word) < 3 else [word[i:i+2] for i in range(len(word)-1)])}


class Memory:
    def __init__(self, files):
        self.path = files.internal("memory.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS progress(owner TEXT PRIMARY KEY, revision TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS chunks(source TEXT PRIMARY KEY, owner TEXT, revision TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS notes(
                    id TEXT PRIMARY KEY, source TEXT, kind TEXT, body TEXT, evidence TEXT,
                    manual INTEGER, muted INTEGER DEFAULT 0, updated TEXT);
                CREATE INDEX IF NOT EXISTS notes_source ON notes(source);
                CREATE TABLE IF NOT EXISTS memory_documents(
                    name TEXT PRIMARY KEY, layout TEXT NOT NULL, updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS note_info(
                    id TEXT PRIMARY KEY, facet TEXT, event TEXT, state TEXT DEFAULT 'active');
                CREATE TRIGGER IF NOT EXISTS cleanup_note AFTER DELETE ON notes
                    BEGIN DELETE FROM note_info WHERE id=OLD.id; END;
                CREATE INDEX IF NOT EXISTS info_state ON note_info(state);
                CREATE VIRTUAL TABLE IF NOT EXISTS note_index USING fts5(id UNINDEXED, tokens);
                CREATE TRIGGER IF NOT EXISTS remove_index AFTER DELETE ON notes
                    BEGIN DELETE FROM note_index WHERE rowid=OLD.rowid; END;
                CREATE TABLE IF NOT EXISTS suppressed(hash TEXT PRIMARY KEY);
            """)

            columns = {row[1] for row in db.execute("PRAGMA table_info(notes)")}
            if "scope" not in columns:
                db.execute("ALTER TABLE notes ADD COLUMN scope TEXT NOT NULL DEFAULT 'normal'")
            db.execute("CREATE INDEX IF NOT EXISTS notes_scope ON notes(scope,muted,updated)")

            db.execute("""DELETE FROM note_index WHERE NOT EXISTS (
                SELECT 1 FROM notes WHERE notes.rowid=note_index.rowid AND notes.id=note_index.id)""")
            for row in db.execute("""
                SELECT rowid,id,body FROM notes WHERE rowid NOT IN (SELECT rowid FROM note_index)
            """).fetchall():
                self.index(db, *row)
            refresh(db)

    @staticmethod
    def index(db, rowid, uid, body):
        db.execute("INSERT OR REPLACE INTO note_index(rowid,id,tokens) VALUES (?,?,?)",
                   (rowid, uid, " ".join(sorted(terms(body)))))

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.create_function("normalized", 1, normalized, deterministic=True)
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def put(db, key, value):
        db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, encode(value)))

    @staticmethod
    def get(db, key, default=None):
        row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def settings(self):
        with self.db() as db:
            return {r[0]: json.loads(r[1]) for r in db.execute("SELECT * FROM meta")}

    def set(self, key, value):
        with self.db() as db:
            self.put(db, key, value)

    def reject(self, content):
        with self.db() as db:
            prior = self.get(db, "rejections", [])
            hashes = [fingerprint(normalized(content)), *prior]
            self.put(db, "rejections", list(dict.fromkeys(hashes))[:64])
            self.put(db, "proposal", None)
            self.put(db, "epoch", str(uuid4()))

    def progress(self):
        with self.db() as db:
            return dict(db.execute("SELECT owner, revision FROM progress"))

    def revisions(self, owner):
        with self.db() as db:
            return dict(db.execute("SELECT source,revision FROM chunks WHERE owner=?", (owner,)))

    def invalidate(self, db, sources):
        if not sources:
            return
        for row in db.execute("SELECT id,evidence FROM notes WHERE manual=1").fetchall():
            if set(json.loads(row["evidence"])).intersection(sources):
                db.execute("DELETE FROM notes WHERE id=?", (row["id"],))
        for source in sources:
            db.execute("DELETE FROM notes WHERE source=?", (source,))
            db.execute("DELETE FROM chunks WHERE source=?", (source,))
            db.execute("DELETE FROM meta WHERE key=?", ("manual:" + source,))
        self.dirty(db)
        refresh(db)

    def dirty(self, db):
        db.execute("DELETE FROM notes WHERE source='derived'")
        self.put(db, "proposal", None)
        self.put(db, "epoch", str(uuid4()))
        self.put(db, "dirty", True)

    def forget_owner(self, owner):
        with self.db() as db:
            sources = [r[0] for r in db.execute("SELECT source FROM chunks WHERE owner=?", (owner,))]
            sources.extend(r[0] for r in db.execute("SELECT source FROM notes WHERE source LIKE ?", (owner + "/%",)))
            self.invalidate(db, sources)
            db.execute("DELETE FROM progress WHERE owner=?", (owner,))
            db.execute("DELETE FROM meta WHERE key LIKE ?", ("manual:" + owner + "/%",))

    def stale_evidence(self, refs):
        with self.db() as db:
            return [ref for ref in refs if self.get(db, "corrected:" + ref)]

    @staticmethod
    def suppress(db, body, *, history_only=False):
        db.execute("INSERT OR IGNORE INTO suppressed VALUES (?)", (fingerprint(normalized(body)),))
        clause = "AND id IN (SELECT id FROM note_info WHERE state IN ('cold','hidden'))" if history_only else ""
        db.execute(f"DELETE FROM notes WHERE manual=0 AND normalized(body)=? {clause}", (normalized(body),))

    def insert(self, db, source, kind, body, evidence, manual=False, uid=None, muted=False,
               scope="normal", facet=None, event=None):
        body = body.strip()
        if not body:
            return
        if not manual and db.execute("SELECT 1 FROM suppressed WHERE hash IN (?,?)",
                                     (fingerprint(body), fingerprint(normalized(body)))).fetchone():
            return
        uid = uid or str(uuid4())
        # Explicit deletion also fires cleanup triggers on SQLite without recursive triggers.
        db.execute("DELETE FROM notes WHERE id=?", (uid,))
        cursor = db.execute("""INSERT INTO notes(id,source,kind,body,evidence,manual,muted,updated,scope)
                      VALUES (?,?,?,?,?,?,?,?,?)""",
                   (uid, source, kind, body, encode(evidence), manual, muted, timestamp(), scope))

        self.index(db, cursor.lastrowid, uid, body)
        db.execute("INSERT OR REPLACE INTO note_info(id,facet,event) VALUES (?,?,?)", (uid, facet, event))
        return uid

    def commit(self, owner, revision, chunks, results, obsolete, epoch):
        with self.db() as db:
            if self.get(db, "epoch") != epoch:
                raise FileError("整理期间记忆已变更，请重试。")
            self.invalidate(db, obsolete)
            added = False
            for source, value in chunks.items():
                db.execute("INSERT OR REPLACE INTO chunks VALUES (?,?,?)", (source, owner, value))
                if db.execute("SELECT 1 FROM notes WHERE source=? AND manual=1", (source,)).fetchone():
                    continue
                for item in results.get(source, []):
                    uid = self.insert(db, source, item["kind"], item["body"], item["evidence"],
                                      scope=item.get("scope", "normal"), facet=item.get("facet"),
                                      event=item.get("event"))
                    added = added or bool(uid)
            if added:
                refresh(db)
                # Retain previously validated patterns while new evidence is staged.
                self.put(db, "proposal", None)
                self.put(db, "epoch", str(uuid4()))
                self.put(db, "dirty", True)
            db.execute("INSERT OR REPLACE INTO progress VALUES (?,?)", (owner, revision))

    def integrate(self, epoch, observations, proposal, *, coverage=None):
        with self.db() as db:
            if self.get(db, "epoch") != epoch:
                raise FileError("记忆已更新，请重新整理。")
            db.execute("DELETE FROM notes WHERE source='derived'")
            for item in observations:
                uid = str(uuid5(NAMESPACE_URL, "tradememory:experience:" + item["body"]))
                self.insert(db, "derived", "经验", item["body"], item["evidence"], uid=uid)
            refresh(db)
            self.put(db, "coverage", coverage)
            self.put(db, "proposal", proposal)
            self.put(db, "dirty", False)
            self.put(db, "epoch", str(uuid4()))

    def snapshot(self):
        """One consistent, bounded view. No evidence IDs or derived guesses in the prompt."""
        with self.db() as db:
            rows = db.execute("""
                SELECT body, scope FROM notes
                WHERE muted=0 AND NOT EXISTS (
                    SELECT 1 FROM note_info WHERE note_info.id=notes.id AND state!='active')
                  AND kind='偏好' AND length(body)<=160
                  AND (manual=1 OR scope='profile')
                ORDER BY (scope='pinned') DESC, manual DESC, updated DESC, id LIMIT 32
            """)
            profile, core, seen = [], [], set()
            for body, scope in rows:
                if normalized(body) not in seen:
                    (profile if scope == "profile" else core).append(body)
                    seen.add(normalized(body))
            topics = [r[0] for r in db.execute(
                "SELECT DISTINCT kind FROM notes WHERE muted=0 ORDER BY kind")]
            return profile, core, topics

    def notes(self, include_muted=False, keys=None):
        with self.db() as db:
            clause = ""
            params = [include_muted, bool(keys)]
            if keys:
                # terms() emits only CJK or alphanumerics. Quote operators like AND as literals.
                clause = "AND n.rowid IN (SELECT rowid FROM note_index WHERE note_index MATCH ?)"
                params.append(" OR ".join(f'"{key}"' for key in sorted(keys)[:128]))
            rows = db.execute(f"""
                SELECT n.*,i.event FROM notes n LEFT JOIN note_info i ON i.id=n.id
                WHERE (n.muted=0 OR ?) AND (i.state IS NULL OR i.state='active'
                    OR (? AND i.state='cold' AND n.scope!='profile'))
                {clause}
                ORDER BY n.manual DESC,n.updated DESC,n.rowid DESC
            """, params).fetchall()
        return [dict(dict(row), evidence=json.loads(row["evidence"])) for row in rows]

    def search(self, query, limit=12, include_muted=False, category="全部"):
        keys = terms(query)
        ranked = []
        seen = set()
        for row in self.notes(include_muted, keys):
            if category != "全部" and row["kind"] != category:
                continue
            if row["kind"] == "事后图" and not include_muted:
                continue
            if (row["kind"], normalized(row["body"])) in seen:
                continue
            seen.add((row["kind"], normalized(row["body"])))
            overlap = len(keys & terms(row["body"]))
            if keys and not overlap:
                continue
            ranked.append((overlap + 3 * row["manual"] + 2 * (row["kind"] == "偏好"), row))
        return [row for _, row in sorted(ranked, key=lambda pair: -pair[0])[:limit]]

    def lookup(self, uid):
        with self.db() as db:
            return db.execute("""SELECT n.body FROM notes n JOIN note_info i ON i.id=n.id
                                 WHERE n.id=? AND i.state IN ('active','cold')""", (uid,)).fetchone()

    def edit(self, args, source, epoch):
        op = args["operation"]
        with self.db() as db:
            if self.get(db, "epoch") != epoch:
                raise FileError("记忆发生变化，请重新读取。")
            uid = args.get("id")
            if op != "remember":
                row = db.execute("SELECT * FROM notes WHERE id=?", (uid,)).fetchone()
                if not row:
                    raise FileError("指定记忆不存在。")
                self.suppress(db, row["body"])
                db.execute("DELETE FROM notes WHERE id=?", (uid,))
                if op in ("correct", "forget"):
                    for ref in json.loads(row["evidence"]):
                        self.put(db, "corrected:" + ref, True)
            self.dirty(db)
            if op in ("mute", "unmute"):
                self.insert(db, source, row["kind"], row["body"], json.loads(row["evidence"]),
                            True, uid, op == "mute", row["scope"])
            elif op != "forget":
                if not args["body"].strip():
                    raise FileError("请提供需要记住的内容。")
                scope = args.get("scope") or (row["scope"] if op == "correct" else "normal")
                kind = args.get("kind") or (row["kind"] if op == "correct" else "偏好")
                if scope != "normal" and kind != "偏好":
                    raise FileError("仅确认过的偏好可加入常驻档案。")
                self.insert(db, source, kind, args["body"], [source], True,
                            uid if op == "correct" else None, scope=scope)
            refresh(db)
            self.put(db, "manual:" + source, True)
