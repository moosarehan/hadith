"""Write 30 random hadiths per book to a CSV for checking by hand."""

import csv
import random

import _bootstrap  # noqa: F401

from app.config import get_settings
from app.db.hadith_store import HadithStore

SAMPLE_SIZE = 30
SITE = "https://sunnah.com"


def search_hint(collection: str, base: str | None, suffix: str | None) -> str:
    if base is None:
        return f"{SITE}/{collection} (no citation number; search by text)"
    return f"{SITE}/{collection}:{base}{suffix or ''}"


def main() -> None:
    settings = get_settings()
    store = HadithStore(settings.hadith_db)
    target = settings.hadith_data_dir / "review_sample.csv"
    picker = random.Random(20261225)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["citation", "chapter", "text_en", "text_ur", "text_ar", "grades", "check_at", "ok"])
        for book in settings.enabled_collections:
            rows = store.connection().execute(
                "SELECT hadith_id, citation_base, citation_suffix FROM hadiths WHERE collection = ?",
                (book,),
            ).fetchall()
            for row in picker.sample(rows, SAMPLE_SIZE):
                hadith = store.get_many([row["hadith_id"]])[0]
                grades = "; ".join(f"{g.scholar}: {g.grade_raw}" for g in hadith.grades)
                hint = search_hint(book, row["citation_base"], row["citation_suffix"])
                writer.writerow(
                    [hadith.citation_label, hadith.chapter_name, hadith.text_en, hadith.text_ur,
                     hadith.text_ar, grades, hint, ""]
                )
    store.close()
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
