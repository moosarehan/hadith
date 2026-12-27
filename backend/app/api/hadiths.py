from fastapi import APIRouter

from app.api.deps import CurrentUser, ServicesDep
from app.api.schemas import CollectionOut, HadithOut
from app.corpus.citations import COLLECTION_NAMES, parse_citation
from app.errors import not_found

router = APIRouter(tags=["hadiths"])


# Plain functions: FastAPI runs these blocking SQLite reads in its thread pool.
@router.get("/hadiths/{collection}/{citation}")
def get_hadith(
    collection: str, citation: str, _: CurrentUser, services: ServicesDep
) -> list[HadithOut]:
    enabled = collection in services.settings.enabled_collections
    reference = parse_citation(collection, citation[:20]) if enabled else None
    ids = services.store.find_ids(reference) if reference else []
    if not ids:
        raise not_found("Hadith")
    return [HadithOut.from_hadith(hadith) for hadith in services.store.get_many(ids)]


@router.get("/collections")
def get_collections(_: CurrentUser, services: ServicesDep) -> list[CollectionOut]:
    counts = services.store.collection_counts()
    return [
        CollectionOut(id=name, name=COLLECTION_NAMES[name], count=counts.get(name, 0))
        for name in services.settings.enabled_collections
    ]
