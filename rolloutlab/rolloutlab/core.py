"""Persistence, evaluation, and concurrency controls for feature flags."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from threading import RLock
from typing import Any

KEY = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")

class Conflict(Exception): pass
class Missing(Exception): pass
class Invalid(Exception): pass

@dataclass(frozen=True)
class Flag:
    key: str
    enabled: bool
    percentage: int
    salt: str
    countries: tuple[str, ...]
    denied_users: tuple[str, ...]
    version: int

    def public(self) -> dict[str, Any]:
        return {"key": self.key, "enabled": self.enabled, "percentage": self.percentage,
                "countries": list(self.countries), "denied_users": list(self.denied_users),
                "version": self.version}

def validate(key: str, enabled: bool, percentage: int, countries: list[str], denied_users: list[str]):
    if not KEY.fullmatch(key): raise Invalid("key must be 2-64 lowercase letters, digits, _ or -")
    if type(enabled) is not bool or type(percentage) is not int or not 0 <= percentage <= 100:
        raise Invalid("enabled must be boolean and percentage an integer from 0 to 100")
    for values in (countries, denied_users):
        if not isinstance(values, list) or len(values) > 100 or any(not isinstance(v, str) or not v or len(v) > 128 for v in values):
            raise Invalid("invalid targeting list")
    if len(set(countries)) != len(countries) or len(set(denied_users)) != len(denied_users):
        raise Invalid("targeting lists cannot contain duplicates")

def decision(flag: Flag, user: str, country: str | None = None) -> dict[str, Any]:
    if not user or len(user) > 256: raise Invalid("user must contain 1-256 characters")
    if country is not None and (not country or len(country) > 128): raise Invalid("invalid country")
    # Independent of Python's process-randomized hash(). Changing the salt would reshuffle users.
    digest = sha256(f"{flag.salt}:{flag.key}:{user}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") % 10000
    reason = ("disabled" if not flag.enabled else "denied_user" if user in flag.denied_users
              else "country_not_allowed" if flag.countries and country not in flag.countries
              else "rollout" if bucket < flag.percentage * 100 else "outside_rollout")
    return {"key": flag.key, "user": user, "enabled": reason == "rollout",
            "reason": reason, "bucket": bucket, "version": flag.version}

class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.cache: dict[str, Flag] = {}
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS flags (
                    key TEXT PRIMARY KEY, enabled INTEGER NOT NULL, percentage INTEGER NOT NULL,
                    salt TEXT NOT NULL, countries TEXT NOT NULL, denied_users TEXT NOT NULL,
                    version INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS history (
                    key TEXT NOT NULL, version INTEGER NOT NULL, snapshot TEXT NOT NULL,
                    action TEXT NOT NULL, PRIMARY KEY(key, version));
                CREATE TABLE IF NOT EXISTS exposures (
                    key TEXT NOT NULL, version INTEGER NOT NULL, user TEXT NOT NULL,
                    enabled INTEGER NOT NULL, PRIMARY KEY(key, version, user));
            """)

    def _db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _flag(row):
        return Flag(row["key"], bool(row["enabled"]), row["percentage"], row["salt"],
                    tuple(json.loads(row["countries"])), tuple(json.loads(row["denied_users"])), row["version"])

    def get(self, key: str, *, cached: bool = True) -> Flag:
        with self.lock:
            if cached and key in self.cache: return self.cache[key]
            with self._db() as db: row = db.execute("SELECT * FROM flags WHERE key=?", (key,)).fetchone()
            if row is None: raise Missing(key)
            flag = self._flag(row)
            if cached: self.cache[key] = flag
            return flag

    def put(self, key: str, *, enabled: bool, percentage: int, countries: list[str],
            denied_users: list[str], expected_version: int | None = None, action: str = "update") -> Flag:
        validate(key, enabled, percentage, countries, denied_users)
        with self.lock:
            db = self._db()
            try:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT * FROM flags WHERE key=?", (key,)).fetchone()
                if row is None:
                    if expected_version is not None: raise Conflict("flag does not exist")
                    version = 1
                    salt = sha256(("rolloutlab:" + key).encode()).hexdigest()[:24]
                else:
                    if expected_version != row["version"]: raise Conflict("stale or absent expected_version")
                    version = row["version"] + 1
                    salt = row["salt"]  # Keep existing assignments stable across percentage edits.
                values = (key, int(enabled), percentage, salt, json.dumps(countries),
                          json.dumps(denied_users), version)
                db.execute("INSERT OR REPLACE INTO flags VALUES (?,?,?,?,?,?,?)", values)
                flag = Flag(key, enabled, percentage, salt, tuple(countries), tuple(denied_users), version)
                db.execute("INSERT INTO history VALUES (?,?,?,?)",
                           (key, version, json.dumps(flag.public()), action if row else "create"))
                db.commit()
                self.cache[key] = flag
                return flag
            except Exception:
                db.rollback(); raise
            finally: db.close()

    def rollback(self, key: str, target_version: int, expected_version: int) -> Flag:
        with self.lock:
            with self._db() as db:
                row = db.execute("SELECT snapshot FROM history WHERE key=? AND version=?", (key,target_version)).fetchone()
            if row is None: raise Missing("target version")
            snapshot = json.loads(row["snapshot"])
            return self.put(key, enabled=snapshot["enabled"], percentage=snapshot["percentage"],
                            countries=snapshot["countries"], denied_users=snapshot["denied_users"],
                            expected_version=expected_version, action=f"rollback_to_{target_version}")

    def history(self, key: str):
        with self._db() as db:
            return [dict(row) for row in db.execute(
                "SELECT version,action,snapshot FROM history WHERE key=? ORDER BY version", (key,))]

    def exposure(self, key: str, user: str, country: str | None = None):
        # Re-evaluate server-side: clients cannot forge the assignment stored in the ledger.
        with self.lock:
            result = decision(self.get(key), user, country)
            with self._db() as db:
                cur = db.execute("INSERT OR IGNORE INTO exposures VALUES (?,?,?,?)",
                                 (key,result["version"],user,int(result["enabled"])))
            return {**result, "recorded": cur.rowcount == 1}

    def exposure_count(self, key: str):
        with self._db() as db:
            return [dict(row) for row in db.execute(
                "SELECT version, COUNT(*) AS unique_users, SUM(enabled) AS enabled_users "
                "FROM exposures WHERE key=? GROUP BY version ORDER BY version", (key,))]
