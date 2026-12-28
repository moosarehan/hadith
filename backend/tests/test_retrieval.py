import asyncio
import hashlib
import json
import re
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from qdrant_client import AsyncQdrantClient

from app.config import ROOT, Settings
from app.db import warm
from app.db.hadith_store import HadithStore
from app.errors import ProviderQuotaError, ProviderUnavailableError
from app.llm.nvidia import ModelGoneError, NvidiaHttp, RateLimiter
from app.retrieval.embeddings import NvidiaEmbedder
from app.retrieval.filters import SearchFilters, SearchQueries
from app.retrieval.fusion import diversify, group_near_duplicates, reciprocal_rank_fusion
from app.retrieval.hybrid import Found, HybridRetriever
from app.retrieval.index import index_chunks, load_chunks
from app.retrieval.keyword import keyword_search, match_expression
from app.retrieval.local_embeddings import LocalEmbedder, split_tokens
from app.retrieval.local_reranker import LocalReranker
from app.retrieval.local_vector import LocalVectorIndex, _Rows, _Table
from app.retrieval.reranker import NoReranker, NvidiaReranker
from app.retrieval.vector import VectorIndex, collection_name
from app.runtime import make_embedder, make_llm, readiness_check, warm_embedder
from tests.conftest import FakeClock

ALL = SearchFilters(("bukhari", "muslim", "abudawud"))
PATIENCE = SearchQueries("patience calamity", "صبر", ("الصبر",))
REAL_CORPUS = ROOT / "data" / "hadith.sqlite"


class FakeEmbedder:
    """Bag of hashed words: similar wording gives similar vectors."""

    model, dimensions = "fake/model", 64

    def __init__(self, fail_after=None):
        self.passages = 0
        self.fail_after = fail_after

    def _vector(self, text):
        vector = [0.001] * self.dimensions
        for word in text.lower().split():
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimensions] += 1
        return vector

    async def embed_passages(self, texts):
        if self.fail_after is not None and self.passages >= self.fail_after:
            raise ProviderQuotaError
        self.passages += len(texts)
        return [self._vector(text) for text in texts]

    async def embed_queries(self, texts):
        return [self._vector(text) for text in texts]


class DownEmbedder(FakeEmbedder):
    async def embed_queries(self, texts):
        raise ProviderUnavailableError


class FixedReranker:
    one_passage = False

    async def score(self, query, passages):
        return [10.0 if "kindness to parents" in p else 0.0 for p in passages]


def settings(**changes):
    return Settings(_env_file=None, **changes)


def http_with(handler, clock=None, per_minute=1000):
    clock = clock or FakeClock()
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return NvidiaHttp(client, "key", RateLimiter(per_minute, clock, clock.sleep))


async def make_retriever(store, embedder=None, reranker=None, **changes):
    embedder = embedder or FakeEmbedder()
    index = VectorIndex(AsyncQdrantClient(":memory:"), embedder.model, embedder.dimensions)
    await index_chunks(load_chunks(store, ALL.collections), embedder, index, 4, lambda *_: None)
    return HybridRetriever(store, embedder, index, reranker or NoReranker(), settings(**changes)), index


def test_rrf_arithmetic():
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b", "c"]], 60))
    assert fused == {"a": 1 / 61, "b": 1 / 62 + 1 / 61, "c": 1 / 62}
    assert reciprocal_rank_fusion([["a", "b"], ["b", "c"]])[0][0] == "b"


def test_near_duplicates_only_reorder():
    texts = {"a": "one two three four", "b": "one two three four", "c": "something else entirely here"}
    groups = group_near_duplicates(texts, 0.6)
    assert groups == [["a", "b"], ["c"]]
    assert diversify(["a", "b", "c"], groups) == ["a", "c", "b"]


def test_duplicates_are_compared_in_full_arabic(store):
    texts = store.comparison_texts(["bukhari:4", "bukhari:2", "missing"])
    assert "1499" in texts["bukhari:4"]  # every chunk, and English without Arabic
    assert "الصبر" in texts["bukhari:2"] and "patience" not in texts["bukhari:2"]
    assert texts["missing"] == ""


@pytest.mark.skipif(not REAL_CORPUS.exists(), reason="needs the downloaded corpus")
def test_the_same_report_in_other_books_is_one_group():
    store = HadithStore(REAL_CORPUS)
    ids = ["tirmidhi:3149", "bukhari:1302", "muslim:6163", "bukhari:4725", "tirmidhi:987", "tirmidhi:2024"]
    groups = group_near_duplicates(store.comparison_texts(ids), Settings(_env_file=None).near_duplicate_threshold)
    store.close()
    assert groups[0] == ["tirmidhi:3149", "muslim:6163", "bukhari:4725"]  # Musa and Khidr
    assert ["tirmidhi:2024"] in groups


@pytest.mark.parametrize("attack", ['" OR 1=1 --', "NEAR(a b)", "a* AND NOT b", "search_text:x", '"""', "()", "%_"])
def test_fts_escaping(store, attack):
    expression = match_expression(attack, "en")
    assert expression is None or all(p.startswith('"') and p.endswith('"') for p in expression.split(" OR "))
    keyword_search(store, attack, "en", ALL, 5)


@pytest.mark.parametrize(("query", "lang"), [("patience calamity", "en"), ("صَبر", "ur"), ("الصَّبْرُ", "ar")])
def test_keyword_languages(store, query, lang):
    assert "bukhari:2" in keyword_search(store, query, lang, ALL, 10)


def test_keyword_filters_and_default_exclusions(store):
    found = keyword_search(store, "patience", "en", ALL, 50)
    assert "abudawud:4" not in found and "muslim:1" not in found  # mawdu, introduction
    only = keyword_search(store, "patience", "en", SearchFilters(("abudawud",), authenticity=("disputed",)), 50)
    assert only == ["abudawud:3"]
    skipped = SearchFilters(("bukhari",), excluded_ids=("bukhari:2",))
    assert keyword_search(store, "patience", "en", skipped, 50) == []
    assert keyword_search(store, "envy", "en", SearchFilters(("muslim",), books=(("muslim", 9),)), 50) == []
    assert keyword_search(store, "envy", "en", SearchFilters(("muslim",), books=()), 50) == []


def test_find_books(store):
    assert store.find_books("virtue", ("bukhari", "muslim")) == [("muslim", 2)]
    assert store.find_books("%", ("muslim",)) == []


async def test_vector_filters_match_keyword_filters(store):
    _, index = await make_retriever(store)
    vector = FakeEmbedder()._vector("patience")
    found = await index.search(vector, "en", ALL, 50)
    assert "abudawud:4" not in found and "muslim:1" not in found and "bukhari:2" in found
    only = await index.search(vector, "en", SearchFilters(("abudawud",), authenticity=("disputed",)), 50)
    assert only == ["abudawud:3"]
    assert await index.search(vector, "en", SearchFilters(("muslim",), books=(("muslim", 9),)), 50) == []
    skipped = await index.search(vector, "en", SearchFilters(("bukhari",), excluded_ids=("bukhari:2",)), 50)
    assert "bukhari:2" not in skipped


async def test_hybrid_search_returns_parents_once(store):
    retriever, _ = await make_retriever(store)
    result = await retriever.search(PATIENCE, ALL)
    assert result.semantic_available and "bukhari:2" in result.hadith_ids[:2]
    assert len(result.hadith_ids) == len(set(result.hadith_ids)) <= 48
    travel = await retriever.search(SearchQueries("fasting and travel", "x"), ALL)
    assert travel.hadith_ids.count("bukhari:4") == 1  # many chunks, one hadith


async def test_other_sides_only_add_to_the_main_search(store):
    plain = SearchQueries("patience calamity", "صبر", ("الصبر",))
    wide = SearchQueries("patience calamity", "صبر", ("الصبر",), (("", "fasting and travel"),))
    async def search(queries, **changes):
        retriever, _ = await make_retriever(store, **changes)
        return (await retriever.search(queries, ALL)).hadith_ids
    small = {"retrieval_top_k": 2, "retrieval_more": 1}
    main, both = await search(plain, **small), await search(wide, **small)
    assert "bukhari:2" in main and "bukhari:2" in both and len(main) == len(both) == 3
    assert "bukhari:4" in both and "bukhari:4" not in main


async def test_the_best_hadith_of_every_search_is_kept(store):
    """Fusion alone prefers what many lists have, and drops a perfect hit of one language."""
    retriever, _ = await make_retriever(store, retrieval_top_k=3, retrieval_more=0)
    many = [["bukhari:2", "bukhari:3", "bukhari:7"]] * 5

    async def lists(searches, filters):
        return Found([[*many, ["muslim:6542", "bukhari:2"]]] + [[]] * (len(searches) - 1), True)

    retriever._lists = lists
    result = await retriever.search(PATIENCE, ALL)
    assert "muslim:6542" in result.hadith_ids and len(result.hadith_ids) == 3


async def test_the_question_what_becomes_of_somebody_gets_two_turns(store):
    retriever, _ = await make_retriever(store)
    retriever._semantic = lambda *_: asyncio.sleep(0)

    async def found(flat, filters):
        return [[f"{text[:5]}{n}" for n in range(4)] for text, _ in flat]

    retriever._keyword = found
    known = (("", "known"),)
    usual = SearchQueries("q", "", ("", "asked: what is envy?"), known)
    fate = SearchQueries("q", "", ("", "asked: what happens to him on the Day of Resurrection?"), known)
    async def turns(queries):
        lists = (await retriever._lists(queries.sides(), ALL)).lists
        return retriever._in_turns(queries, queries.sides(), lists)[:4]

    assert await turns(usual) == ["asked0", "known0", "asked1", "known1"]
    assert await turns(fate) == ["asked0", "asked1", "known0", "asked2"]


def test_the_same_saying_is_found_in_another_translation(store):
    patience, parents = store.get_many(["bukhari:2", "bukhari:7"])
    other = replace(patience, hadith_id="x:1", text_en="Loose.", text_ar="عن فلان قال «إنما الصبر عند الصدمة الأولى».")
    assert store.same_saying(other) == ["Patience is at the first stroke of a calamity."]
    assert store.translated_elsewhere([patience, parents]) == {"bukhari:2": [], "bukhari:7": []}  # nothing is quoted


def test_a_saying_inside_a_longer_report_is_the_same(store, monkeypatch):
    hadith = store.get_many(["bukhari:2"])[0]
    saying = "إنما الصبر عند الصدمة الأولى فاصبروا"
    texts = {
        "short": f'"{saying}"',
        "sermon": f'خرج علينا فقال "يا أيها الناس اتقوا الله وأطعموا الطعام {saying} وأفشوا السلام"',
        "other": '"إنما الصبر ضياء والصلاة نور والصدقة برهان"',
        "unquoted": saying,
    }
    found = [replace(hadith, hadith_id=i, text_ar=text) for i, text in texts.items()]
    monkeypatch.setattr(store, "get_many", lambda ids: found)
    assert store.containing(list(texts)) == {"short": {"sermon"}, "sermon": {"short"}}


def test_a_saying_told_in_another_order_is_the_same(store, monkeypatch):
    hadith = store.get_many(["bukhari:2"])[0]
    texts = {
        "one": '"لا تقاطعوا ولا تدابروا ولا تباغضوا ولا تحاسدوا وكونوا إخوانا"',
        "other": '"إياكم والظن ولا تجسسوا ولا تحاسدوا ولا تباغضوا ولا تدابروا وكونوا عباد الله إخوانا"',
        "about it": '"الحسد يأكل الحسنات كما تأكل النار الحطب والصلاة نور"',
        "sermon": f'"{"يا أيها الناس اتقوا ربكم وصلوا خمسكم وصوموا شهركم وأدوا زكاة أموالكم وأطيعوا أمراءكم " }'
                  'ولا تدابروا ولا تباغضوا ولا تحاسدوا وكونوا إخوانا وأفشوا السلام وأطعموا الطعام وصلوا الأرحام"',
    }
    found = [replace(hadith, hadith_id=i, text_ar=text) for i, text in texts.items()]
    monkeypatch.setattr(store, "get_many", lambda ids: found)
    # In a small test database every word is rare, but in a different measure than in the real one.
    monkeypatch.setattr(store, "_rareness", lambda words: {w: 0.5 if w in ("لا", "ولا", "الله") else 6.0 for w in words})
    assert store.retold(list(texts)) == {"one": {"other"}, "other": {"one"}}


def test_words_that_many_hadiths_have_count_little(store):
    weight = store._rareness({"الله", "الصدمه", "nowhere"})
    assert 0 <= weight["الله"] < weight["nowhere"]


async def test_the_same_saying_in_other_words_is_one_report(store):
    retriever, index = await make_retriever(store)
    retriever._index = SimpleNamespace(alike=lambda ids, _: {"bukhari:2": {"abudawud:3"}})
    groups = retriever.same_reports(["bukhari:2", "bukhari:4", "abudawud:3"])
    assert groups == [["bukhari:2", "abudawud:3"], ["bukhari:4"]]


def test_alike_compares_the_meaning_of_short_hadiths():
    rows = _Rows()
    vectors = {"a": [[1, 0]], "b": [[1, 0.1]], "c": [[0, 1]], "long": [[1, 0]] * 3}
    for hadith_id, own in vectors.items():
        for vector in own:
            rows.add(vector, {"hadith_id": hadith_id, "collection": "x", "book_number": 1, "authenticity": "", "is_introduction": False})
    index = LocalVectorIndex({"en": _Table(rows)})
    assert index.alike(list(vectors), 0.95) == {"a": {"b"}, "b": {"a"}}
    assert LocalVectorIndex({}).alike(["a"], 0.95) == {}


async def test_the_same_report_from_a_better_source_is_kept(store):
    """Of two reports with the same words the first one stays, and that may be the one from another book."""
    retriever, _ = await make_retriever(store, retrieval_top_k=1, retrieval_more=1)
    first, twin = "abudawud:1", "bukhari:2"
    retriever._store = SimpleNamespace(
        comparison_texts=lambda ids: {i: "same words in both of them" if i in (first, twin) else i for i in ids},
        authenticity=lambda ids: {i: "sahih_by_collection" if i == twin else "hasan" for i in ids},
    )  # fmt: skip
    assert retriever._better_sources([first, "bukhari:3", twin]) == {first: twin}
    assert retriever._better_sources([twin, first]) == {first: twin}
    assert retriever._better_sources([first, "bukhari:3"]) == {}


async def test_the_topic_is_searched_by_itself(store):
    retriever, _ = await make_retriever(store, embedder=DownEmbedder())
    away = SearchQueries("nothing like it", "x", topic=("", "kindness", ""))
    assert away.sides() == [[("kindness", "en")]]
    assert "bukhari:7" in (await retriever.search(away, ALL)).hadith_ids
    assert "bukhari:7" not in (await retriever.search(replace(away, topic=()), ALL)).hadith_ids


def test_every_known_hadith_is_a_search_of_its_own():
    queries = SearchQueries("a", "ب", ("ما حق الجار", "", "پڑوسی کا کیا حق ہے"), (("الصبر ضياء", "patience is light"), ("", "be kind")))
    asked = [("ما حق الجار", "ar"), ("پڑوسی کا کیا حق ہے", "ur")]
    known = [[("الصبر ضياء", "ar"), ("patience is light", "en")], [("be kind", "en")]]
    assert queries.question() == [("a", "en"), ("ب", "ur")] and queries.sides() == [asked, *known]


async def test_a_hadith_that_only_points_at_another_one_is_not_found(store):
    """"The tradition above was also transmitted through another chain" answers nothing by itself."""
    retriever, _ = await make_retriever(store)
    queries = SearchQueries("disputed report about patience", "صبر")
    assert "abudawud:3" in (await retriever.search(queries, ALL)).hadith_ids
    store.pointers["abudawud:3"] = "abudawud:2"
    assert "abudawud:3" not in (await retriever.search(queries, ALL)).hadith_ids


async def test_reranker_changes_order(store):
    retriever, _ = await make_retriever(store, reranker=FixedReranker())
    result = await retriever.search(SearchQueries("patience parents deeds", "صبر"), ALL)
    assert result.hadith_ids[0] == "bukhari:7"


async def test_the_order_goes_by_the_meaning_and_by_one_english_passage(store):
    """The meaning is a plain English question, and the local model reads English only."""
    asked = []

    class OnePassage(FixedReranker):
        one_passage = True

        async def score(self, query, passages):
            asked.append((query, passages))
            return [0.0] * len(passages)

    retriever, _ = await make_retriever(store, reranker=OnePassage())
    await retriever.search(replace(PATIENCE, meaning="What about fasting on a journey?"), ALL)
    [(query, passages)] = asked
    assert query == "What about fasting on a journey?"
    english = [text for _, text in store.search_chunks(["bukhari:4"], "en")]
    assert len(english) > 1 and len(set(english) & set(passages)) <= 1  # many passages, but one is enough
    assert not any(re.search("[\u0600-\u06ff]{3}", text) for text in passages)


async def test_local_reranker_without_its_model_keeps_the_order(tmp_path):
    reranker = LocalReranker(tmp_path, 1)
    assert await reranker.score("q", []) == [] and await reranker.score("q", ["a"]) is None


RERANKER = Path(__file__).parents[1] / "data" / "models" / "ms-marco-MiniLM-L6-v2"


@pytest.mark.skipif(not RERANKER.exists(), reason="needs the downloaded reranker")
async def test_local_reranker_knows_what_fits():
    texts = ["The time of the noon prayer.", "Gabriel kept recommending kindness to the neighbour.", "word " * 900]
    scores = await LocalReranker(RERANKER, 2).score("What are the rights of the neighbour?", texts)
    assert max(scores) == scores[1]


async def test_reranker_failure_keeps_rrf_order(store):
    failing = NvidiaReranker(http_with(lambda _: httpx.Response(500)), "http://x", "m")
    plain, _ = await make_retriever(store)
    broken, _ = await make_retriever(store, reranker=failing)
    assert (await broken.search(PATIENCE, ALL)) == (await plain.search(PATIENCE, ALL))


async def test_embedding_outage_falls_back_to_keywords(store):
    retriever, _ = await make_retriever(store, embedder=DownEmbedder())
    result = await retriever.search(PATIENCE, ALL)
    assert not result.semantic_available and "bukhari:2" in result.hadith_ids


async def test_qdrant_outage_falls_back_to_keywords(store):
    index = VectorIndex(AsyncQdrantClient(url="http://127.0.0.1:1", timeout=1, check_compatibility=False), "m", 64)
    retriever = HybridRetriever(store, FakeEmbedder(), index, NoReranker(), settings())
    result = await retriever.search(PATIENCE, ALL)
    assert not result.semantic_available and "bukhari:2" in result.hadith_ids


async def test_interrupted_index_resumes(store):
    chunks = load_chunks(store, ALL.collections)
    client = AsyncQdrantClient(":memory:")
    first = FakeEmbedder(fail_after=16)
    index = VectorIndex(client, first.model, first.dimensions)
    with pytest.raises(ProviderQuotaError):
        await index_chunks(chunks, first, index, 4, lambda *_: None)
    saved = await index.count(ALL.collections)
    assert saved == 16
    second = FakeEmbedder()
    assert await index_chunks(chunks, second, index, 4, lambda *_: None) == len(chunks) - saved
    assert await index.count(ALL.collections) == len(chunks)
    third = FakeEmbedder()
    assert await index_chunks(chunks, third, index, 4, lambda *_: None) == 0 and third.passages == 0


def test_collection_name_separates_models():
    assert collection_name("nvidia/a-8b", 1024) != collection_name("nvidia/a-8b", 2048)


async def test_embedding_input_types_and_payload():
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        rows = [{"index": i, "embedding": [0.5] * 4} for i in range(len(body["input"]))]
        return httpx.Response(200, json={"data": rows[::-1]})

    embedder = NvidiaEmbedder(http_with(handler), "http://x/v1", "m", 4)
    await embedder.embed_passages(["a", "b"])
    await embedder.embed_queries(["q"])
    assert [body["input_type"] for body in seen] == ["passage", "query"]
    assert seen[0]["dimensions"] == 4 and seen[0]["truncate"] == "NONE"


@pytest.mark.parametrize("raw", ["[1.0, 2.0]", "[1.0, 2.0, 3.0, NaN]"])
async def test_bad_vectors_are_rejected(raw):
    body = '{"data": [{"index": 0, "embedding": %s}]}' % raw
    embedder = NvidiaEmbedder(http_with(lambda _: httpx.Response(200, text=body)), "http://x", "m", 4)
    with pytest.raises(ProviderUnavailableError):
        await embedder.embed_queries(["q"])


async def test_rate_limiter_waits_for_the_window():
    clock = FakeClock()
    limiter = RateLimiter(2, clock, clock.sleep)
    for _ in range(3):
        await limiter.acquire()
    assert clock.slept == [60.0]


@pytest.mark.parametrize(
    ("statuses", "error", "calls"),
    [([429, 200], None, 2), ([500, 503, 200], None, 3), ([429, 429, 429, 200], None, 4), ([429] * 5, ProviderQuotaError, 5),
     ([500] * 3, ProviderUnavailableError, 3), ([410], ModelGoneError, 1), ([400], ProviderUnavailableError, 1)],
)
async def test_retries(statuses, error, calls):
    clock, made = FakeClock(), []

    def handler(_):
        made.append(1)
        return httpx.Response(statuses[len(made) - 1], json={}, headers={"Retry-After": "7"})

    http = http_with(handler, clock)
    if error:
        with pytest.raises(error):
            await http.post("http://x", {}, 1, "test")
    else:
        await http.post("http://x", {}, 1, "test")
    assert len(made) == calls
    if statuses[0] == 429:
        assert clock.slept[0] == 7


async def test_a_busy_provider_is_asked_again_after_longer_and_longer_waits():
    clock, made = FakeClock(), []
    http = http_with(lambda _: made.append(1) or httpx.Response(429, json={}), clock)
    with pytest.raises(ProviderQuotaError):
        await http.post("http://x", {}, 1, "test")
    assert len(made) == 5 and all(b > a for a, b in pairwise(clock.slept)) and 20 < sum(clock.slept) <= 30
    with pytest.raises(ProviderQuotaError):
        await http.post("http://x", {}, 1, "test", attempts=1)  # as the reranker, which nobody waits for
    assert sum(clock.slept) <= 30


async def test_reranker_maps_scores_by_index():
    body = {"rankings": [{"index": 1, "logit": 2.0}, {"index": 0, "logit": -1.0}]}
    reranker = NvidiaReranker(http_with(lambda _: httpx.Response(200, json=body)), "http://x", "m")
    assert await reranker.score("q", ["a", "b"]) == [-1.0, 2.0]


async def test_local_file_gives_the_same_results_as_qdrant(store, tmp_path, monkeypatch):
    read = []
    monkeypatch.setattr("app.retrieval.local_vector.read_ahead", read.append)
    embedder = FakeEmbedder()
    client = AsyncQdrantClient(path=str(tmp_path / "q"))
    index = VectorIndex(client, embedder.model, embedder.dimensions)
    chunks = load_chunks(store, ALL.collections)
    await index_chunks(chunks, embedder, index, 8, lambda *_: None)
    cases = [ALL, SearchFilters(("abudawud",), authenticity=("disputed",)),
             SearchFilters(("muslim",), books=(("muslim", 2),)), SearchFilters(("muslim",), books=()),
             SearchFilters(("bukhari",), excluded_ids=("bukhari:2",))]
    vector = embedder._vector("patience envy")
    expected = [set(await index.search(vector, "en", case, 50)) for case in cases]
    blocked = LocalVectorIndex.load(tmp_path / "q", embedder.model, embedder.dimensions)
    assert not blocked.available  # the indexer still holds the file
    await client.close()
    local = LocalVectorIndex.load(tmp_path / "q", embedder.model, embedder.dimensions)
    assert await local.count(ALL.collections) == len(chunks)
    assert read and read[-1].is_file()  # row by row, a cold disk takes minutes
    assert [set(await local.search(vector, "en", case, 50)) for case in cases] == expected
    assert (await local.search(vector, "en", ALL, 1))[0] in expected[0]
    reopened = AsyncQdrantClient(path=str(tmp_path / "q"))  # loading released the file
    again = FakeEmbedder()
    await index_chunks(chunks, again, VectorIndex(reopened, again.model, again.dimensions), 8, lambda *_: None)
    assert again.passages == 0  # saved vectors survive a restart, so indexing resumes
    await reopened.close()


async def test_local_file_does_not_sync_every_point(tmp_path):
    client = AsyncQdrantClient(path=str(tmp_path / "q"))
    index = VectorIndex(client, "m", 2)
    await index.ensure_collection()
    db = client._client.collections[index.name].storage.storage
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert db.execute("PRAGMA synchronous").fetchone()[0] == 1
    await client.close()


async def test_missing_local_file_skips_the_embedding_call(store, tmp_path):
    class Counting(FakeEmbedder):
        async def embed_queries(self, texts):
            raise AssertionError("no embedding call expected")

    index = LocalVectorIndex.load(tmp_path / "none", "m", 64)
    result = await HybridRetriever(store, Counting(), index, NoReranker(), settings()).search(PATIENCE, ALL)
    assert not result.semantic_available and "bukhari:2" in result.hadith_ids


async def test_failed_reranker_rests_then_is_tried_again_in_the_background():
    calls, now, works = [], [0.0], [False]

    def handler(_):
        calls.append(1)
        return httpx.Response(200, json={"rankings": [{"index": 0, "logit": 2.0}]}) if works[0] else httpx.Response(500)

    reranker = NvidiaReranker(http_with(handler), "http://x", "m", clock=lambda: now[0])
    for _ in range(3):
        assert await reranker.score("q", ["a"]) is None
    assert len(calls) == 1

    async def ask_at(moment):
        now[0] = moment
        before = len(calls)
        scores = await reranker.score("q", ["a"])
        waited = len(calls) - before  # calls that the question itself had to wait for
        if reranker._probe:
            await reranker._probe
        return scores, waited

    assert await ask_at(301) == (None, 0) and len(calls) == 2
    assert await ask_at(899) == (None, 0) and len(calls) == 2  # the second pause is twice as long
    works[0] = True
    assert await ask_at(902) == (None, 0) and len(calls) == 3
    assert await ask_at(903) == ([2.0], 1)  # it is back


async def test_search_data_stays_in_memory_while_somebody_is_there(store, monkeypatch):
    warmed, now = [], [100.0]
    monkeypatch.setattr(warm, "AGAIN_AFTER", 0)
    monkeypatch.setattr(warm, "STAY_WARM", 3)
    monkeypatch.setattr(warm, "time", SimpleNamespace(monotonic=lambda: now[0]))

    async def once():
        warmed.append(1)
        now[0] += 1
        raise OSError("a disk error must not reach anybody")

    keeper = warm.KeepWarm(once)
    assert warmed == []  # nobody is there yet
    keeper.wake()
    keeper.wake()  # the same user again: still one task
    await keeper._task
    assert len(warmed) == 3  # and then an idle server lets go
    keeper.wake()
    await keeper._task
    assert len(warmed) == 6
    embedder, index = local_embedder(), LocalVectorIndex({})
    await HybridRetriever(store, embedder, index, NoReranker(), Settings(_env_file=None)).warm()
    assert embedder._tokenizer.seen == []  # without vectors there is nothing to compare


class FakeEncoding:
    def __init__(self, text):
        self.ids = [0, *range(10, 10 + len(text.split())), 2]


class FakeTokenizer:
    def __init__(self):
        self.seen = []

    def encode_batch(self, texts):
        self.seen += texts
        return [FakeEncoding(text) for text in texts]

    def token_to_id(self, token):
        return 1


class FakeSession:
    """Returns every token id as its own vector, so a mean over real tokens is easy to check."""

    def get_inputs(self):
        return []

    def run(self, _, inputs):
        ids = inputs["input_ids"].astype(np.float32)
        return [np.stack([ids, np.ones_like(ids)], axis=2)]


def local_embedder():
    embedder = LocalEmbedder(ROOT / "nowhere", "m", 2, 1)
    embedder._tokenizer, embedder._session = FakeTokenizer(), FakeSession()
    return embedder


async def test_local_embedder_prefixes_and_ignores_padding():
    embedder = local_embedder()
    alone = await embedder.embed_passages(["a b"])
    together = await embedder.embed_passages(["one two three four five six", "a b"])
    await embedder.embed_queries(["a b"])
    assert embedder._tokenizer.seen[0] == "passage: a b" and embedder._tokenizer.seen[-1] == "query: a b"
    assert np.allclose(alone[0], together[1]) and np.isclose(np.linalg.norm(alone[0]), 1)


async def test_local_embedder_without_model_files_is_unavailable(tmp_path):
    with pytest.raises(ProviderUnavailableError):
        await LocalEmbedder(tmp_path, "m", 2, 1).embed_queries(["a"])


@pytest.mark.parametrize("length", [512, 513, 1300])
def test_long_texts_are_windowed_not_cut(length):
    ids = [0, *range(10, 8 + length), 2]
    parts = split_tokens(ids)
    assert all(len(p) <= 512 and p[0] == 0 and p[-1] == 2 for p in parts)
    assert {i for p in parts for i in p} == set(ids) and (len(parts) == 1) == (length <= 512)


async def test_missing_local_model_is_reported_as_not_ready_for_semantic(tmp_path, store):
    settings = Settings(
        _env_file=None, embedding_provider="local", hadith_data_dir=tmp_path,
        enabled_collections="bukhari,muslim,abudawud",
    )

    class Index:
        available = True

        async def count(self, collections):
            return 10**6

    index = Index()
    problem = await warm_embedder(settings, make_embedder(settings, None), index)
    llm = make_llm(settings, RateLimiter(1))
    report = await readiness_check(settings, store, index, llm, problem)()
    assert report["ready"] and any("download_model" in p for p in report["problems"])
