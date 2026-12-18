"""Shared storage for captured pages on Vercel, using Vercel Blob.

Serverless instances each have their own /tmp, so a page captured on one instance is
invisible to the others. When a Blob store is connected, every file a capture writes
(page, history copy, sources.json, changes.jsonl) is uploaded, and each request first
downloads files that other instances have written since. The bundled pages stay the base;
Blob holds only what was written after deploy.

Each upload gets its own pathname (<prefix>/<team>/<file>~<time_ns>), so a URL never changes
content and CDN caching can't serve an old version. The newest version of a file wins;
older ones are deleted. Concurrent writes to the same file keep the last one (fine for a demo).

Credentials, as set by connecting a Blob store to the Vercel project:
  BLOB_READ_WRITE_TOKEN, or BLOB_STORE_ID plus the per-request OIDC token.
"""

from __future__ import annotations

import contextvars
import logging
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from .corpus import get_corpus_dir

log = logging.getLogger(__name__)

API_URL = os.environ.get("VERCEL_BLOB_API_URL", "https://vercel.com/api/blob")
API_VERSION = "13"
PREFIX = os.environ.get("EVIDENCE_BLOB_PREFIX", "vendor-evidence-desk").strip("/")
SEP = "~"

# Vercel passes a short-lived OIDC token on each request; the API stores it here.
oidc_token: contextvars.ContextVar[str | None] = contextvars.ContextVar("oidc_token", default=None)


class BlobStore:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._transport = transport
        self._applied: dict[tuple[str, str], str] = {}  # (team, relpath) -> blob pathname on disk
        self._lock = threading.Lock()
        self.access = os.environ.get("EVIDENCE_BLOB_ACCESS", "private")

    # ------------------------------------------------------------ auth

    def _auth(self) -> tuple[str, str] | None:
        """(bearer token, store id), or None when no store is connected."""
        rw = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
        store_id = os.environ.get("BLOB_STORE_ID", "").strip().removeprefix("store_")
        oidc = oidc_token.get() or os.environ.get("VERCEL_OIDC_TOKEN", "").strip()
        if oidc and store_id:
            return oidc, store_id
        if rw:
            parts = rw.split("_")
            return rw, parts[3] if len(parts) > 3 else ""
        return None

    def enabled(self) -> bool:
        return self._auth() is not None

    def _client(self) -> httpx.Client:
        token, store_id = self._auth()  # type: ignore[misc]
        return httpx.Client(transport=self._transport, timeout=15, headers={
            "authorization": f"Bearer {token}", "x-api-version": API_VERSION,
            "x-vercel-blob-store-id": store_id})

    # ------------------------------------------------------------ API calls

    def _list(self, http: httpx.Client, prefix: str) -> list[dict]:
        blobs, cursor = [], None
        while True:
            params = {"prefix": prefix, "limit": "1000", **({"cursor": cursor} if cursor else {})}
            r = http.get(API_URL, params=params)
            r.raise_for_status()
            data = r.json()
            blobs += data.get("blobs", [])
            cursor = data.get("cursor")
            if not data.get("hasMore") or not cursor:
                return blobs

    def _put(self, http: httpx.Client, pathname: str, body: bytes) -> None:
        def send(access: str) -> httpx.Response:
            return http.put(f"{API_URL}/", params={"pathname": pathname}, content=body, headers={
                "x-vercel-blob-access": access, "x-add-random-suffix": "0",
                "x-content-type": "text/plain; charset=utf-8"})

        r = send(self.access)
        if r.status_code in (400, 403):  # the store's access type differs from our guess
            other = "public" if self.access == "private" else "private"
            r2 = send(other)
            if r2.is_success:
                self.access, r = other, r2
        r.raise_for_status()

    def _delete(self, http: httpx.Client, urls: list[str]) -> None:
        if urls:
            http.post(f"{API_URL}/delete", json={"urls": urls})

    # ------------------------------------------------------------ sync

    def _latest(self, blobs: list[dict], team: str) -> dict[str, list[dict]]:
        """relpath -> that file's versions, newest first."""
        base = f"{PREFIX}/{team}/"
        out: dict[str, list[dict]] = {}
        for b in blobs:
            rel, sep, version = b["pathname"].removeprefix(base).rpartition(SEP)
            if sep and version.isdigit() and ".." not in Path(rel).parts:
                out.setdefault(rel, []).append({**b, "_v": int(version)})
        for versions in out.values():
            versions.sort(key=lambda b: b["_v"], reverse=True)
        return out

    def pull(self, team: str) -> None:
        """Download files other instances have written since this one last looked."""
        if not self.enabled():
            return
        folder = get_corpus_dir(team)
        try:
            with self._lock, self._client() as http:
                for rel, versions in self._latest(self._list(http, f"{PREFIX}/{team}/"), team).items():
                    newest = versions[0]
                    if self._applied.get((team, rel)) == newest["pathname"]:
                        continue
                    r = http.get(newest["url"])
                    if r.status_code == 404:  # replaced and deleted meanwhile; next request picks it up
                        continue
                    r.raise_for_status()
                    target = folder / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(r.content)
                    self._applied[(team, rel)] = newest["pathname"]
        except httpx.HTTPError as e:
            log.warning("Blob pull for %s failed: %s", team, e)

    def push(self, team: str, files: list[Path]) -> None:
        """Upload files this instance just wrote, then drop their older versions."""
        if not self.enabled() or not files:
            return
        folder = get_corpus_dir(team)
        try:
            with self._lock, self._client() as http:
                existing = self._latest(self._list(http, f"{PREFIX}/{team}/"), team)
                for path in files:
                    rel = path.relative_to(folder).as_posix()
                    pathname = f"{PREFIX}/{team}/{rel}{SEP}{time.time_ns()}"
                    self._put(http, pathname, path.read_bytes())
                    self._applied[(team, rel)] = pathname
                    self._delete(http, [b["url"] for b in existing.get(rel, [])])
        except httpx.HTTPError as e:
            log.warning("Blob push for %s failed: %s", team, e)
            raise StoreError("The page was captured but could not be saved to shared storage. Try again.") from e


class StoreError(RuntimeError):
    pass


def _snapshot(folder: Path) -> dict[Path, tuple[int, int]]:
    return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in folder.rglob("*") if p.is_file()}


store = BlobStore()


@contextmanager
def synced(team: str):
    """Use around anything that writes to a team's folder: pulls first, uploads what changed."""
    store.pull(team)
    folder = get_corpus_dir(team)
    before = _snapshot(folder) if store.enabled() else {}
    yield folder
    if store.enabled():
        after = _snapshot(folder)
        store.push(team, sorted(p for p, sig in after.items() if before.get(p) != sig))
