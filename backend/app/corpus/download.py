"""Download the pinned dataset once and record what was fetched."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

COMMIT = "df57907be35291c91ad6a6691180e22ca9920784"
LANGS = ("ara", "eng", "urd")
BOOKS = ("bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah")


def source_url(lang: str, book: str) -> str:
    return (
        "https://raw.githubusercontent.com/fawazahmed0/hadith-api/"
        f"{COMMIT}/editions/{lang}-{book}.json"
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fetch(client: httpx.Client, raw_dir: Path, lang: str, book: str, known: dict) -> dict:
    name = f"{lang}-{book}.json"
    path = raw_dir / name
    if path.exists():
        digest = sha256_file(path)
        if name in known and known[name]["sha256"] != digest:
            raise RuntimeError(f"{name} differs from data/manifest.json; delete it to re-download")
    else:
        response = client.get(source_url(lang, book))
        response.raise_for_status()
        json.loads(response.content)
        digest = hashlib.sha256(response.content).hexdigest()
        if name in known and known[name]["sha256"] != digest:
            raise RuntimeError(f"downloaded {name} does not match data/manifest.json")
        temporary = path.with_suffix(".part")
        temporary.write_bytes(response.content)
        temporary.replace(path)
    return {
        "file": name,
        "url": source_url(lang, book),
        "size": path.stat().st_size,
        "sha256": digest,
    }


def download_all(data_dir: Path, books: tuple[str, ...] = BOOKS) -> list[dict]:
    """Fetch missing files, verify existing ones, and write the manifest."""
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = data_dir / "manifest.json"
    known: dict[str, dict] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        known = {entry["file"]: entry for entry in manifest["files"]}
    jobs = [(lang, book) for book in books for lang in LANGS]
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        with ThreadPoolExecutor(max_workers=6) as pool:
            entries = list(pool.map(lambda job: _fetch(client, raw_dir, *job, known), jobs))
    known.update({entry["file"]: entry for entry in entries})
    manifest = {"commit": COMMIT, "files": sorted(known.values(), key=lambda e: e["file"])}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return entries
