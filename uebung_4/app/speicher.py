"""Gemeinsamer Speicher für alle Replikas: Verbindung zu Valkey (Redis) und Sperre.

Solange REDIS_URL nicht gesetzt ist, gibt verbindung() None zurück. Dann
arbeiten sitzung.py und memory.py wie in Übung 3 mit Dateien. So läuft alles
weiter mit docker compose, und im Cluster schaltet eine Zeile in der
ConfigMap auf den gemeinsamen Speicher um:

    REDIS_URL=redis://zustand:6379/0

Valkey spricht dasselbe Protokoll wie Redis. Deshalb benutzen wir das
Python-Paket redis als Client.
"""

import os
import uuid
from contextlib import contextmanager
from functools import cache

import redis

REDIS_URL = os.environ.get("REDIS_URL", "")


@cache
def verbindung() -> redis.Redis | None:
    """Eine Verbindung pro Prozess. decode_responses: str statt bytes."""
    if not REDIS_URL:
        return None
    return redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=5)


class Besetzt(Exception):
    """Ein anderer Prozess (oder Pod) arbeitet gerade an derselben Sitzung."""


# Löscht die Sperre nur, wenn sie noch uns gehört. GET und DEL laufen in Valkey
# als ein Lua-Skript, also ohne dass ein anderer Client dazwischenkommt.
_FREIGEBEN = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


@contextmanager
def sperre(name: str, sekunden: int = 180):
    """Exklusive Sperre über alle Pods hinweg. api.py benutzt sie für jede Sitzung.

    SET key wert NX EX sekunden setzt den Schlüssel nur, wenn es ihn noch
    nicht gibt, und lässt ihn nach `sekunden` von selbst verfallen. Stirbt
    der Pod, der die Sperre hält, ist sie also spätestens dann wieder frei.
    Der Zufallswert (token) sorgt dafür, dass wir beim Freigeben nicht die
    Sperre eines anderen löschen, falls unsere schon abgelaufen war.
    """
    r = verbindung()
    if r is None:  # ohne gemeinsamen Speicher gibt es nur einen Prozess
        yield
        return
    schluessel, token = f"sperre:{name}", uuid.uuid4().hex
    if not r.set(schluessel, token, nx=True, ex=sekunden):
        raise Besetzt(name)
    try:
        yield
    finally:
        r.eval(_FREIGEBEN, 1, schluessel, token)
