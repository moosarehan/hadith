"""Self-RAG steps 3 and 4: checks in code, then the model. Errors never pass."""

import asyncio
import re
from collections.abc import Sequence

from app.corpus.citations import parse_references
from app.corpus.normalize import normalize
from app.db.hadith_store import Hadith
from app.graph.compare import compare
from app.graph.evidence import gesture
from app.graph.nodes.generate import about, chances
from app.graph.state import ChatState, GraphDeps, is_ruling
from app.language import LANGUAGE_NAMES, foreign_words, written_language
from app.romanize import romanize

COPIED_WORDS = 12  # fewer words in a row are never a copy
LONG_COPY = 20  # this many always are
MOST = 0.6
# Grades come only from stored data. Ambiguous words such as a bare "weak" are left out.
_GRADING = re.compile(
    r"\b(?:hasan\s+sahih|da'?if|zaeef|mawdu|mutawatir|authentic|fabricated|mustanad)\b"
    r"|حسن\s*صحیح|حسن\s*صحيح|(?:حدیث|روایت|سند)\s+(?:ضعیف|صحیح|حسن)\s+ہے|हसन\s*सही",
    re.IGNORECASE,
)

# A slip of the writer that the checking model reads over, because it knows what is meant.
_REVELATION_TO_ALLAH = re.compile(
    r"(?<!رسول )(?<!رسولِ )(?<!نبی )(?<!خلیل )(?<!کلیم )(?<!روح )\b(?:اللہ|الله|خدا)(?:\s+(?:تعالیٰ|تعالی|پاک))?\s+(?:پر|کو)\s+(?:یہ\s+|ایک\s+)?(?:وحی|آیت|آیات|قرآن)\b"
    r"|(?<!रसूल )(?<!नबी )(?<!ख़लील )(?<!कलीम )(?<!रूह )अल्लाह(?:\s+(?:तआला|ताला|पाक))?\s+(?:पर|को)\s+(?:यह\s+|एक\s+)?(?:वह्य|वह़्य|वही|आयत|क़ुरआन|कुरआन|क़ुरान|कुरान)"
    r"|\b(?:revelation|verses?|ayah|qur'?an)\s+(?:came|was\s+sent|were\s+sent|was\s+revealed|were\s+revealed)"
    r"(?:\s+down)?\s+(?:to|upon|on)\s+(?:Allah|God)\b(?!['’]s)",
    re.IGNORECASE,
)

# "Whether it is true of him or not, it is backbiting": the writer likes to throw two cases together.
_EITHER_WAY = re.compile(
    r"\b(?:چاہے|خواہ)\b[^۔]{0,80}?\bیا\b[^۔]{0,20}?\b(?:نہ|نہیں)\b|\bہو یا (?:نہ|نہیں) ہو\b"
    r"|चाहे [^।]{0,80}? या [^।]{0,20}?(?:न|ना|नहीं)(?!\w)|हो या (?:न|ना|नहीं) हो"
    r"|\bwhether\b[^.]{0,80}?\bor not\b",
    re.IGNORECASE,
)
_SAYS_EITHER_WAY = re.compile(
    r"\b(?:whether|even if|even though|although|either|no matter)\b|چاہے|خواہ|اگرچہ", re.IGNORECASE
)

_SISTERS = re.compile(r"\bبہن|\bsisters?\b|बहन|बहिन|\bأخت|\bاخت", re.IGNORECASE)


def _words(text: str, lang: str) -> list[str]:
    return re.findall(r"\w+", normalize(text, lang))


def _runs(text: str, lang: str) -> set[tuple[str, ...]]:
    words = _words(text, lang)
    return {tuple(words[i : i + COPIED_WORDS]) for i in range(len(words) - COPIED_WORDS + 1)}


def _copied_words(text: str, hadith: Hadith) -> str:
    """A passage of the draft that reproduces a hadith, or nothing.

    A list such as "the five duties" shares some words in a row with its hadith in any wording,
    so a short run counts only when it is most of that hadith.
    """
    sources = (("en", hadith.text_en), ("ur", hadith.text_ur), ("ar", hadith.text_ar))
    for lang, source in sources:
        if not source:
            continue
        known = _runs(source, lang)
        words = _words(text, lang)
        limit = min(LONG_COPY, max(COPIED_WORDS, round(len(_words(source, lang)) * MOST)))
        length = 0
        for end in range(COPIED_WORDS, len(words) + 1):
            if tuple(words[end - COPIED_WORDS : end]) not in known:
                length = 0
                continue
            length = length + 1 if length else COPIED_WORDS
            if length >= limit:
                return " ".join(words[end - length : end])
    return ""


def check_statement(
    text: str, cited: Sequence[str], hadiths: Sequence[Hadith], language: str, question: str = ""
) -> list[str]:
    """Problems that code can detect. An empty list means none."""
    found = []
    if not cited:
        found.append("It cites no hadith.")
    if set(cited) - {h.hadith_id for h in hadiths}:
        found.append("It cites an id that was not supplied.")
    labels = {h.citation_label for h in hadiths}
    if any(reference.label not in labels for reference in parse_references(text).references):
        found.append("It contains a reference that was not supplied.")
    if _GRADING.search(text):
        found.append("It judges authenticity. Remove that remark.")
    if _REVELATION_TO_ALLAH.search(text):
        found.append("It says that a revelation came to Allah. It comes from Allah to the Prophet ﷺ.")
    own = [h for h in hadiths if h.hadith_id in cited]
    if _EITHER_WAY.search(text) and not any(_SAYS_EITHER_WAY.search(f"{h.text_en} {h.text_ur}") for h in own):
        found.append(
            'It says "whether ... or not", but the hadith does not. If the hadith has two cases, tell what holds'
            " in each of them: if ..., it is this; if not, it is that."
        )
    if _SISTERS.search(text) and any("اختان" in normalize(h.text_ar or "", "ar") and gesture(h) for h in own):
        found.append(
            "It speaks of sisters, but these are two fingers held together. Leave the sisters out and say that"
            " they will be very close to each other."
        )
    if foreign := foreign_words(text, language, allowed=question):
        found.append(f"It mixes scripts: {', '.join(foreign)}. Use {LANGUAGE_NAMES[language]} only.")
    if copied := next(filter(None, (_copied_words(text, h) for h in hadiths)), ""):
        found.append(
            f'It repeats a hadith word for word here: "{copied}". Say it differently: summarise it,'
            " or change the order of the points."
        )
    return found


async def verify(state: ChatState, deps: GraphDeps) -> dict:
    draft = state["draft"]
    if not draft:
        return _failed([], "The answer is empty.")
    hadiths = await asyncio.to_thread(deps.store.get_many, state["evidence_ids"])
    language = written_language(state["language"])
    # Statements that passed before a repair are not checked again.
    new = {n: s for n, s in enumerate(draft, start=1) if not s.get("checked")}
    problems = {
        n: await asyncio.to_thread(
            check_statement, s["text"], s["hadith_ids"], hadiths, language, state["question"]
        )
        for n, s in new.items()
    }
    supplied = set(state["evidence_ids"])
    comparable = {n: s for n, s in new.items() if set(s["hadith_ids"]) & supplied}
    # There is one chance to repair a draft, so all problems are collected at once.
    question = about(state)
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    checks = await compare(comparable, hadiths, question, deps.llm, words)
    for n, check in checks.items():
        problems[n] += [check.problem] if check.problem else []
    strays = {n for n, check in checks.items() if not check.helps}
    if len(strays) == len(draft):
        exactly = " exactly" if question["particular_question"] else ""
        feedback = [f"No statement answers{exactly} what the user asks. If the hadiths do not say it, say so."]
        feedback += [f"Statement {n}: {' '.join(found)}" for n, found in problems.items() if found]
        return _failed(draft, " ".join(feedback))
    if state["route"] == "exact_lookup" or not state["topic_named"]:
        strays = set()  # the user named these hadiths, or knows that they are only related
    checked = [
        s if n not in new
        else s | {"problem": " ".join(problems[n])} if problems[n]
        else s | {"checked": True}
        for n, s in enumerate(draft, start=1)
        if n not in strays
    ]  # fmt: skip
    good = [s for s in checked if s.get("checked")]
    if len(good) == len(checked):
        return _passed(good, state)
    if state["regeneration_count"] < chances(state, deps.settings.max_regenerations, only_some=True):
        return _failed(checked, "", only_some=True)
    # A partial answer to a question about a ruling could mislead, so there it is all or nothing.
    if good and not is_ruling(state):
        return _passed(good, state) | {"notices": [*state["notices"], "partly_verified"]}
    return _failed(checked, "Statements could not be verified.")


def _passed(statements: list[dict], state: ChatState) -> dict:
    write = romanize if state["language"] == "roman_ur" else str
    return {
        "verification": {"passed": True, "feedback": "", "only_some": False},
        "answer": [{"text": write(s["text"]), "hadith_ids": s["hadith_ids"]} for s in statements],
        "status": "answered",
    }


def _failed(draft: list[dict], feedback: str, only_some: bool = False) -> dict:
    return {
        "draft": draft,
        "verification": {"passed": False, "feedback": feedback, "only_some": only_some},
    }
