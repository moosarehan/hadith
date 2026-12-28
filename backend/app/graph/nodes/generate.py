import asyncio
import re
from collections.abc import Callable, Sequence
from contextlib import suppress
from functools import partial

from app.db.hadith_store import Hadith, HadithStore
from app.errors import AppError
from app.graph.evidence import for_prompt, reasons
from app.graph.intent import asks_why
from app.graph.state import ChatState, GraphDeps, asked, is_ruling
from app.language import LANGUAGE_NAMES, foreign_words, in_urdu_letters, with_own_letters, written_language
from app.llm.provider import StructuredOutputError
from app.llm.schemas import (
    MOST_STEPS, Answer, Draft, Explanation, HardWord, LongExplanation, OwnWords, Picture, PointedAnswer, Repairs, Step,
)
from app.romanize import is_listed

_BROKEN_JSON = re.compile(r"""["'\s]*[}\]][\s,{}\[\]"']*$""")  # the model closed the wrong bracket
# "..., references: [bukhari:3188, muslim:4538]." The website shows the hadiths beside each statement anyway.
_REFERENCES = re.compile(r"""(?:[\s،,.۔]+[^\s،,.۔:()\[\]][^،,.۔:()\[\]]{0,40}:)?\s*
    [\[(]([^()\[\]\d]{2,40}\d+[a-z]?(?:\s*[,،;][^()\[\]\d]*\d+[a-z]?)*)\s*[\])][\s.۔।]*$""", re.VERBOSE)
_FULL_STOP = {"ur": "۔", "hi": "।"}
_SHORTER = " This was tried before. Write one or two short sentences, only with what is certain."
_UNTOLD = (
    "This is only a note in English. Tell it in the language of the answer, in one or two short sentences of"
    " everyday words. Leave it out if other_statements tell it already."
)
_STRETCH = re.compile(r"\s*(?:\d+\s*[-–]\s*)?(\d+)\s*:\s*")  # "2-17: An angel healed all three men"
_SENTENCE = re.compile(r"(?<=[.۔।!?؟])\s+")
# "May Allah be pleased with him" is no word that a reader looks up.
_BLESSING = re.compile(r"ﷺ|رضی اللہ|علیہ السلام|علیہا السلام|علیہ وسلم|रज़ि|रज़ि|अलैहि|peace be upon|pleased with", re.IGNORECASE)
# Said by code, since the writer liked to tell the hadith again as its own reason, or made one up.
NO_REASON = {
    "en": "The hadith does not state the reason in so many words.",
    "ur": "حدیث میں اس کی وجہ صاف لفظوں میں نہیں بتائی گئی۔",
    "hi": "हदीस में इसकी वजह साफ़ लफ़्ज़ों में नहीं बताई गई।",
    "ar": "لم يذكر الحديث السبب صراحة.",
}
# The writer often says the same once more. "It does not say why, but ..." goes on with something new and stays.
_SAYS_IT_TOO = re.compile(
    r"نہیں (?:بتا|بیان|دی گئ)|नहीं (?:बता|बयान|दी गई)|\b(?:not|n't) (?:say|state|tell|give|mention|explain)\b|\bلم (?:يذكر|يبين|يوضح)",
    re.IGNORECASE,
)
_WHY = re.compile(r"\b(?:کیوں|وجہ|why|reason|لماذا|سبب|السبب)\b|क्यों|वजह|कारण", re.IGNORECASE)
_BUT = re.compile(r"\b(?:بلکہ|لیکن|مگر|but|only|بل|لكن)\b|बल्कि|लेकिन|मगर", re.IGNORECASE)
MEANS = {
    "en": "\"{word}\" means {meaning}",
    "ur": "{word} کا مطلب ہے {meaning}",
    "hi": "{word} का मतलब है {meaning}",
    "ar": "ومعنى {word}: {meaning}",
}
# A statement that begins like this speaks of somebody whom the one before it named.
# "He swallows it is is". Only words that are never said twice on purpose, as in بار بار (again and again).
_TWICE = re.compile(
    r"(?<!\w)(ہے|ہیں|کہ|کا|کی|کے|کو|نے|سے|تھا|تھی|تھے|है|हैं|कि|का|की|के|को|ने|से|the|is|of|and|to|a)(?:\s+\1)+(?!\w)", re.IGNORECASE
)
_GOES_ON = re.compile(
    r"(?:(?:then|when|after|and|پھر|جب|تو|اور|फिर|जब|और)\s+)?"
    r"(?:he|she|they|him|his|her|their|وہ|انہوں|انھوں|اسے|انہیں|انھیں|اس نے|ان سے|ان کو"
    r"|वह|वे|उसने|उन्होंने|उसे|उन्हें|उनसे)(?!\w)",
    re.IGNORECASE,
)
# "Zainab bin Jahsh" is a slip of some translations. These names stand before "bint" in all others.
_DAUGHTER = re.compile(
    r"\b(فاطمہ|زینب|صفیہ|حفصہ|میمونہ|عائشہ|خولہ|حمنہ|سودہ|ضباعہ|سہلہ|سبیعہ|خدیجہ|ام \w+) بن\b(?! ام\b)"
)
_URDU_WORD = re.compile(r"(?<![\w\u0900-\u097f])[\u0621-\u06d3]+(?![\w\u0900-\u097f])")  # not a part of a word
SLIPS = 3  # words of another language in one statement
MOST_PARTS = 6  # statements of an explanation
# A story of so many words is told in steps. Without them the model wrote forty short sentences in a row,
# and in so many the checker overlooks a wrong one.
LONG, VERY_LONG = 250, 500
WORDS_OF_A_SCENE, ENOUGH_SCENES = 100, 12  # a scene of a story has fewer words than that
LONG_PART = 300  # letters; nobody reads a whole story in one paragraph
COMMON = 100  # an Urdu word that so many hadiths have, such as sin, sword or orphan, needs no meaning
SAME_EVENT = 0.6
SAID_ALREADY = 0.75  # so much of the first step's words in the opening means that it repeats it
NEAR_THE_END = 1  # the last scene is sometimes only a remark
# The share of an explanation's words that do not stand in the translation. Of 45 explanations in Urdu, those with less
# only told the hadith again.
NEW_WORDS = {"ur": 0.13, "en": 0.3}
_TOLD_AGAIN = (
    "This only tells the hadith again, and the reader has just read it. Keep who says what in one short statement."
    " Then say in one or two more what is meant: put everyday words in the place of its words, and tell what every"
    ' picture or figure of speech stands for, such as "the upper hand is better than the lower one" = "it is better to'
    ' give than to ask others". Add no rule, event, promise or story that is not in it, and'
    ' no second name for a word that every child knows. Where it is about Paradise or Hell, say what can bring a person'
    ' there, not that he will surely go there.'
)
_LOOK_AGAIN = (
    "You say that the hadith does not tell why. Read the places in reasons again. If it promises or threatens this for"
    ' a deed or for a kind of person, then that deed is why: "he was forgiven because he took a thorny branch off the'
    ' road". Then told is true, not_told is empty, and the first statement says it with "because". Only if all these'
    " places are about something else, answer as before."
)
SCHEMAS = {"explain": Explanation, "explain_long": LongExplanation}
SAID_BEFORE = 0.9  # so much of a statement's words in another one means that it says nothing new


async def generate(state: ChatState, deps: GraphDeps) -> dict:
    """Write the answer. After a failed check, write it again or only the statements that failed."""
    earlier = state["verification"]
    write = _repair if earlier and earlier["only_some"] else _write
    try:
        draft = await write(state, deps)
    except AppError:
        # The hadiths are found already, and they are worth more to the user than an error message.
        limit = deps.settings.max_regenerations
        return {"draft": [], "regeneration_count": limit, "notices": [*state["notices"], "busy"]}
    used = [hadith_id for s in draft for hadith_id in s["hadith_ids"]]
    # In a story "The leper refused" and "The bald man refused" are two things, though only one word differs.
    story = _task(state, about(state)["particular_question"]) == "explain"
    update: dict = {
        "draft": _without_repeats(draft, 1 if story else SAID_BEFORE),
        "used_ids": list(dict.fromkeys(state["used_ids"] + used)),
        "regeneration_count": state["regeneration_count"] + bool(earlier),
    }
    if write is _repair and len(draft) < sum(not s.get("extra") for s in state["draft"]):
        update["notices"] = [*state["notices"], "partly_verified"]
    return update


def _without_repeats(statements: list[dict], share: float = SAID_BEFORE) -> list[dict]:
    """Leave out a statement whose words, or this share of them, and hadiths are in a longer or an earlier one."""
    words = [set(re.findall(r"\w+", s["text"].casefold())) for s in statements]
    kept: list[int] = []
    for n in sorted(range(len(statements)), key=lambda n: -len(words[n])):
        if not any(
            len(words[n] & words[other]) >= share * len(words[n])
            and set(statements[n]["hadith_ids"]) <= set(statements[other]["hadith_ids"])
            for other in kept
        ):
            kept.append(n)
    return [statements[n] for n in sorted(kept)]


def about(state: ChatState) -> dict:
    """What the writer and the checker of an answer both need to know about the question."""
    return {
        "question": asked(state),
        "is_fatwa_question": is_ruling(state),
        "asked_to_explain": state["route"] == "exact_lookup",
        "particular_question": state["particular"],
        "topic_named": state["topic_named"],
    }


def _task(state: ChatState, particular: bool) -> str:
    """To answer, to explain a named hadith, or to say an answer again in another language."""
    if state["again"] == "translate":
        return "translate"
    return "explain" if state["route"] == "exact_lookup" and not particular else "generate"


def chances(state: ChatState, limit: int, only_some: bool) -> int:
    """How often an answer may be written again.

    Single statements of an explanation get one chance more: without the second of three men a story has a hole.
    """
    return limit + (only_some and _task(state, state["particular"]) == "explain")


def _shape(task: str, particular: bool) -> type[Draft]:
    if task != "generate":
        return SCHEMAS.get(task, Draft)
    return PointedAnswer if particular else Answer


async def _write(state: ChatState, deps: GraphDeps) -> list[dict]:
    hadiths = await asyncio.to_thread(deps.store.get_many, state["evidence_ids"])
    language = written_language(state["language"])
    data = about(state) | {
        "answer_language": LANGUAGE_NAMES[language],
        "hadiths": for_prompt(hadiths, await asyncio.to_thread(deps.store.translated_elsewhere, hadiths)),
    }
    task = _task(state, data["particular_question"])
    if data["particular_question"] and asks_why(state["question"]):
        data["reasons"] = [place for h in hadiths for place in reasons(h)]
    if task == "explain" and (longest := max(map(_length, hadiths))) > LONG:
        task = "explain_long"
        data["most_steps"] = MOST_STEPS if longest > VERY_LONG else MOST_PARTS
    if state["again"]:
        data[state["again"]] = [
            {"text": s["text"], "hadith_ids": s["hadith_ids"]} for s in state["said_before"]
        ]
    if state["verification"]:
        data["previous_statements"] = [
            {"text": s["text"], "hadith_ids": s["hadith_ids"]} for s in state["draft"]
        ]
        data["feedback"] = state["verification"]["feedback"]
    try:
        draft = await deps.llm.structured(task, data, _shape(task, data["particular_question"]))
        problem, told = "", []
        if isinstance(draft, LongExplanation):
            problem, told = _missing(draft, language, longest), [draft.opening, *(s.text for s in draft.steps)]
        elif isinstance(draft, Explanation):
            problem = _still_hard(draft) or await asyncio.to_thread(_only_told_again, draft, hadiths, language, deps.store)
            told = [s.text for s in draft.statements]
        elif isinstance(draft, PointedAnswer) and not draft.told and data.get("reasons"):
            problem, told = _LOOK_AGAIN, [s.text for s in draft.statements]
        if problem:
            again = {"previous_statements": [{"text": text} for text in told], "feedback": problem}
            with suppress(AppError):  # then the first one is better than none
                draft = await deps.llm.structured(task, data | again, type(draft))
    except StructuredOutputError:
        return []  # verify rejects an empty draft
    if isinstance(draft, LongExplanation):
        long_one = max(hadiths, key=_length)
        draft.steps = await _with_forgotten(draft, long_one, language, deps)
        statements = _paragraphs(_in_order(draft, hadiths))
    else:
        statements = [{"text": s.text, "hadith_ids": s.hadith_ids} for s in draft.statements]
        if statements and isinstance(draft, PointedAnswer):
            everywhere = {"hadith_ids": list(state["evidence_ids"])}
            if data.get("reasons") == []:
                new = [s for s in statements if not _only_denies(s["text"])]
                statements = [everywhere | {"text": NO_REASON[language], "checked": True}, *new]
            elif not draft.told and draft.not_told.strip():
                statements.insert(0, everywhere | {"text": draft.not_told.strip()})
        if isinstance(draft, Explanation):
            statements = _with_pictures(statements, draft.pictures, state["evidence_ids"])
    if isinstance(draft, LongExplanation | Explanation):
        words = await asyncio.to_thread(lambda: deps.store.vocabulary)
        count = partial(words.count, lang="ur") if language == "ur" else lambda word: 0
        statements = _with_meanings(statements, draft.hard_words, language, count)
    texts = [_without_references(s["text"], hadiths) for s in statements]
    texts = await _tidy(texts, language, state, deps)
    written = [s | {"text": text} for s, text in zip(statements, texts, strict=True)]
    return _joined(written, data.get("most_steps", MOST_PARTS)) if task in SCHEMAS else written


def _only_denies(text: str) -> bool:
    return bool(_SAYS_IT_TOO.search(text) and _WHY.search(text)) and not _BUT.search(text)


def _with_pictures(statements: list[dict], pictures: Sequence[Picture], known: Sequence[str]) -> list[dict]:
    """What the figures of speech mean behind the statements, and for the checker how the writer takes them."""
    statements = list(statements)
    for row in pictures:
        text = row.in_easy_words.strip()
        said = " ".join(s["text"] for s in statements)
        if text and row.hadith_id in known and not _repeats(text, said):
            last = max((n for n, s in enumerate(statements) if row.hadith_id in s["hadith_ids"]), default=len(statements))
            statements.insert(last + 1, {"text": text, "hadith_ids": [row.hadith_id]})
    return [
        s | {"pictures": taken}
        if (taken := [f"{p.picture} = {p.stands_for}" for p in pictures if p.hadith_id in s["hadith_ids"]])
        else s
        for s in statements
    ]


def _with_meanings(
    statements: list[dict], hard_words: Sequence[HardWord], language: str, count: Callable[[str], int]
) -> list[dict]:
    """The statements, each hard word explained right behind the first one that uses it."""
    statements = [s | {"text": s["text"].strip()} for s in statements]
    told: list[str] = []
    for row in hard_words:
        word, meaning = row.word.strip(" .۔।\"'"), row.meaning.strip(" .۔।\"'")
        found = re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
        first = next((s for s in statements if word and found.search(s["text"])), None)
        if first is None or not meaning or _BLESSING.search(word) or count(word) > COMMON:
            continue
        if _circular(word, meaning) or foreign_words(f"{word} {meaning}", language):
            continue
        if any(_circular(word, known) for known in told):  # "deceiver" is explained, so "deception" is clear
            continue
        if _repeats(meaning, first["text"]):  # the hadith itself tells what backbiting is
            continue
        told.append(word)
        stop = _FULL_STOP.get(language, ".")
        text = first["text"] if first["text"][-1] in ".۔।!?؟" else first["text"] + stop
        first["text"] = f"{text} {MEANS[language].format(word=word[0].upper() + word[1:], meaning=meaning)}{stop}"
    return statements


def _without_meaning(statement: dict, language: str) -> str:
    """The text without the meanings of the words that the problem speaks about."""
    word, stop = r"(?P<word>[^.۔।؟?!]+?)", "[.۔।]"
    meaning = re.compile(rf"(?<={stop} )" + re.escape(MEANS[language]).replace(r"\{word\}", word).replace(
        r"\{meaning\}", "[^.۔।]+") + stop)  # fmt: skip
    for found in meaning.finditer(text := statement["text"]):
        if found["word"].lower() in statement["problem"].lower():
            text = text.replace(f" {found[0]}", "")
    return text


def _circular(word: str, meaning: str) -> bool:
    """"A deceiver is one who deceives": whoever does not know the word does not know its meaning either."""
    parts, others = ([w for w in re.findall(r"\w+", text.lower()) if len(w) > 2] for text in (word, meaning))
    return any(a.startswith(b) or b.startswith(a) for a in parts for b in others)


def _still_hard(draft: Explanation) -> str:
    """What the writer of an explanation has to do again, or nothing."""
    rows = [row.word for row in draft.hard_words if _circular(row.word, row.meaning)]
    if not rows:
        return ""
    return (
        f"Nobody understands these words through the meanings you gave, since these use the same word again:"
        f" {', '.join(rows)}. In the statements, put an everyday word or a short description in their place"
        " wherever they stand, and leave them out of hard_words."
    )


def _only_told_again(draft: Explanation, hadiths: Sequence[Hadith], language: str, store: HadithStore) -> str:
    """What the writer has to do again if the reader learns nothing that the translation above does not say."""
    if any(p.in_easy_words.strip() for p in draft.pictures):
        return ""
    text = " ".join(s.text for s in draft.statements)
    words = {word for word in re.findall(r"\w+", text.casefold()) if len(word) > 2}
    if len(draft.statements) < 1 + len(hadiths):  # a single sentence only repeats
        return _TOLD_AGAIN
    if language == "ur":
        new = len(store.vocabulary.new_words(text, (h.text_ur for h in hadiths))) / max(1, len(words))
    elif language == "en":
        there = {word for h in hadiths for word in re.findall(r"\w+", (h.text_en or "").casefold())}
        new = len(words - there) / max(1, len(words))
    else:
        return ""  # the reader sees no translation in this language
    return _TOLD_AGAIN if new < NEW_WORDS[language] else ""


def _missing(story: LongExplanation, language: str, words: int) -> str:
    """What the writer of a story of so many words has to do again, or nothing."""
    texts = [story.opening, *(step.text for step in story.steps)]
    # After a long list of English scenes the model sometimes stays in English.
    if sum(len(foreign_words(text, language)) > SLIPS for text in texts) * 2 > len(texts):
        return f"The opening and the steps must be written in {LANGUAGE_NAMES[language]}."
    if len(story.scenes) < min(words / WORDS_OF_A_SCENE, ENOUGH_SCENES):
        return "Your list of scenes is much too short. Go through the hadith sentence by sentence, to its very end."
    return ""


def _same_event(one: str, other: str) -> bool:
    """Whether two English notes share most of the words that matter."""
    a, b = ({w[:5] for w in re.findall(r"[a-z]{4,}", text.lower())} for text in (one, other))
    return len(a & b) >= SAME_EVENT * max(min(len(a), len(b)), 1)


def _end(scenes: str) -> int:
    """The last scene of "2-17", by which a chapter is known. 0 is no part of the story."""
    return max(map(int, re.findall(r"\d+", scenes)), default=0)


def _chapters(story: LongExplanation) -> dict[int, str]:
    """The chapters by their last scenes. Scenes at the end that are in none of them become one more.

    The model sometimes counts wrongly, and its last chapter tells the end although the number says otherwise.
    Then the forgotten scenes come before it, and it is the one that goes to the last scene.
    """
    chapters = {_end(found[0]): _STRETCH.sub("", c) for c in story.chapters if (found := _STRETCH.match(c))}
    last, most = max(chapters, default=0), len(story.scenes)
    rest = story.scenes[last:]
    if len(rest) <= NEAR_THE_END:
        return chapters
    while chapters and rest and _same_event(rest[-1], chapters[last]):
        rest.pop()
    if len(rest) < most - last:
        chapters[most] = chapters.pop(last)
        for step in story.steps:
            if _end(step.scenes) == last:
                step.scenes = str(most)
    if rest:
        chapters[last + len(rest)] = " ".join(rest)
    return chapters


async def _with_forgotten(story: LongExplanation, hadith: Hadith, language: str, deps: GraphDeps) -> list[Step]:
    """The steps, with one for every chapter. The model now and then forgets one or stops before the end."""
    chapters, steps = _chapters(story), story.steps
    told = {_end(step.scenes) for step in steps}
    rows = {n: chapter for n, chapter in chapters.items() if n not in told}
    if not rows:
        return steps
    data = {
        "question": "What happens in this story?",
        "answer_language": LANGUAGE_NAMES[language],
        "statements": [
            {"statement": n, "text": chapter, "hadith_ids": [hadith.hadith_id], "problem": _UNTOLD}
            for n, chapter in rows.items()
        ],
        "other_statements": [story.opening, *(step.text for step in steps)],
        "hadiths": for_prompt([hadith]),
    }
    try:
        result = await deps.llm.structured("repair", data, Repairs)
    except AppError:
        return steps
    return steps + [
        Step(scenes=str(s.statement), hadith_id=hadith.hadith_id, text=s.text)
        for s in result.statements
        if s.statement in rows and not any(_repeats(s.text, step.text) for step in steps)
    ]


def _repeats(text: str, said: str) -> bool:
    """Whether nearly all words of a sentence were in the one before it."""
    words, known = re.findall(r"\w+", text.lower()), set(re.findall(r"\w+", said.lower()))
    return sum(word in known for word in words) > SAID_ALREADY * len(words)


def _in_order(story: LongExplanation, hadiths: Sequence[Hadith]) -> list[dict]:
    """The opening and then the steps in the order of the chapters. Other hadiths come after the long one."""
    longest = max(hadiths, key=_length).hadith_id
    steps = sorted(story.steps, key=lambda step: (_end(step.scenes) == 0, _end(step.scenes)))
    if any(map(_end, (step.scenes for step in steps))):
        # A step of the story without a chapter is a remark of the model, such as "another report has more details".
        steps = [step for step in steps if _end(step.scenes) or step.hadith_id != longest]
    if len(steps) > 1 and _repeats(steps[0].text, story.opening):
        del steps[0]
    known = {h.hadith_id for h in hadiths}  # now and then the model writes the id of a hadith that it remembers
    told = [
        {"text": step.text, "hadith_ids": [step.hadith_id if step.hadith_id in known else longest]} for step in steps
    ]
    return [{"text": story.opening, "hadith_ids": [longest]}, *told]


def _paragraphs(statements: list[dict]) -> list[dict]:
    """The same sentences, a long statement in several ones. They are easier to read and to check."""
    parts: list[dict] = []
    for statement in statements:
        texts = [""]
        for sentence in _SENTENCE.split(statement["text"].strip()):
            if texts[-1] and len(texts[-1]) + len(sentence) > LONG_PART:
                texts.append("")
            texts[-1] = f"{texts[-1]} {sentence}".strip()
        parts += [statement | {"text": text} for text in texts]
    return parts


def _length(hadith: Hadith) -> int:
    return len((hadith.text_en or hadith.text_ur or hadith.text_ar or "").split())


def _joined(statements: list[dict], most: int = MOST_PARTS) -> list[dict]:
    """The same text in fewer statements.

    "He went to the Prophet" needs the statement before it, and that one may be left out later, so both become
    one. And every statement is checked, so many small ones of a long story take a long time, and NVIDIA refuses
    that many requests.
    """
    parts: list[dict] = []
    for statement in statements:
        alone = (
            not parts
            or parts[-1]["hadith_ids"] != statement["hadith_ids"]
            or len(parts[-1]["text"]) + len(statement["text"]) > LONG_PART
        )
        if alone or not _GOES_ON.match(statement["text"]):
            parts.append(statement)
        else:
            parts[-1] = _both(parts[-1], statement)
    while len(parts) > most:
        pairs = zip(parts, parts[1:], strict=False)
        lengths = {
            n: len(a["text"]) + len(b["text"]) for n, (a, b) in enumerate(pairs) if a["hadith_ids"] == b["hadith_ids"]
        }
        if not lengths:
            break
        n = min(lengths, key=lambda n: lengths[n])
        parts = [*parts[:n], _both(parts[n], parts[n + 1]), *parts[n + 2 :]]
    return parts


def _both(first: dict, second: dict) -> dict:
    return first | {"text": f"{first['text']} {second['text']}"}


async def _repair(state: ChatState, deps: GraphDeps) -> list[dict]:
    """Statements that passed stay as they are. One that cannot be corrected is left out."""
    draft = state["draft"]
    language = written_language(state["language"])
    failed = {n: s for n, s in enumerate(draft, start=1) if not s.get("checked")}
    # If the check does not like the meaning of a word, the statement is right without it.
    shorter = {n: text for n, s in failed.items() if (text := _without_meaning(s, language)) != s["text"]}
    once_more = _SHORTER if state["regeneration_count"] else ""
    supplied = state["evidence_ids"]
    cited = [i for s in failed.values() for i in s["hadith_ids"] if i in supplied]
    hadiths = await asyncio.to_thread(deps.store.get_many, cited or supplied)
    data = {
        "question": asked(state),
        "answer_language": LANGUAGE_NAMES[language],
        "statements": [
            {"statement": n, "text": s["text"], "hadith_ids": s["hadith_ids"], "problem": s["problem"] + once_more}
            for n, s in failed.items()
        ],
        "other_statements": [s["text"] for s in draft if s.get("checked")],
        "hadiths": for_prompt(hadiths, await asyncio.to_thread(deps.store.translated_elsewhere, hadiths)),
    }
    data["statements"] = [row for row in data["statements"] if row["statement"] not in shorter]
    try:
        result = await deps.llm.structured("repair", data, Repairs) if data["statements"] else Repairs(statements=[])
    except AppError:
        result = Repairs(statements=[])
    repaired = [s for s in result.statements if s.statement in failed and s.statement not in shorter]
    texts = await _tidy([s.text for s in repaired], language, state, deps)
    new = {
        s.statement: _extra(failed[s.statement]) | {"text": text, "hadith_ids": s.hadith_ids}
        for s, text in zip(repaired, texts, strict=True)
    }
    new |= {n: _extra(failed[n]) | {"text": text, "hadith_ids": failed[n]["hadith_ids"]} for n, text in shorter.items()}
    kept = {n: s for n, s in enumerate(draft, start=1) if s.get("checked")} | new
    return [kept[n] for n in sorted(kept)]


def _extra(statement: dict) -> dict:
    """What a statement that is written again keeps, see app.graph.nodes.verify and app.graph.compare."""
    return {key: statement[key] for key in ("extra", "pictures") if statement.get(key)}


def _without_references(text: str, hadiths: Sequence[Hadith]) -> str:
    """Without references at the end, if they are those of the supplied hadiths. Others are left for the check."""
    supplied = {number for h in hadiths for number in re.findall(r"\d+", f"{h.hadith_id} {h.citation_label}")}
    found = _REFERENCES.search(text)
    return text[: found.start()] if found and set(re.findall(r"\d+", found[1])) <= supplied else text


async def _tidy(texts: list[str], language: str, state: ChatState, deps: GraphDeps) -> list[str]:
    """The model's texts with the letters of their language, and Urdu words spelled as the hadiths spell them."""
    texts = [with_own_letters(_ended(text.strip(), language), language) for text in texts]
    texts = await _in_own_words(texts, language, state["question"], deps)
    if language != "ur":
        return texts
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    texts = [with_own_letters(words.corrected(text), language) for text in texts]
    return [_DAUGHTER.sub(r"\1 بنت", text) for text in texts]


def _ended(text: str, language: str) -> str:
    """Sometimes a statement ends with a comma, as if another one followed."""
    text = _TWICE.sub(r"\1", _BROKEN_JSON.sub("", text))
    whole = text.rstrip(" ،,؛;")
    return whole if whole == text else whole + _FULL_STOP.get(language, ".")


async def _in_own_words(texts: list[str], language: str, question: str, deps: GraphDeps) -> list[str]:
    """Now and then a Hindi, Korean or English word slips into an Urdu sentence, or an Arabic one that no Urdu
    reader knows (متحاب). The sentence is right apart from that, so only the word is replaced. The check of the
    whole statement comes afterwards."""
    strange = await asyncio.to_thread(_strange_words, texts, question, deps) if language == "ur" else [[] for _ in texts]
    found = {
        n: words for n, text in enumerate(texts)
        if (words := list(dict.fromkeys(foreign_words(text, language, question) + strange[n])))
    }  # fmt: skip
    # A text that is mostly in another language has to be written again.
    found = {n: words for n, words in found.items() if len(words) <= SLIPS}
    if not found:
        return texts
    own = await _spelled_in_hindi(found, deps) if language == "ur" else {}
    unknown = {n: rest for n, words in found.items() if (rest := [w for w in words if w not in own])}
    if unknown:
        data = {
            "language": LANGUAGE_NAMES[language],
            "statements": [{"text": texts[n], "words": words} for n, words in unknown.items()],
        }
        try:
            result = await deps.llm.structured("own_words", data, OwnWords)
        except AppError:
            result = OwnWords(words=[])  # the check will ask for the whole statement again
        given = {row.word: row.own.strip() for row in result.words if row.own.strip()}
        own |= {word: new for word, new in given.items() if not foreign_words(new, language)}
    return [_replaced(text, own, found[n]) if n in found else text for n, text in enumerate(texts)]


def _strange_words(texts: list[str], question: str, deps: GraphDeps) -> list[list[str]]:
    """Words that stand in no Urdu hadith translation and not in the list of Urdu words either.

    In 307 sentences of earlier answers these were 14 words, and all but one were slips such as "report".
    """
    known = deps.store.vocabulary
    return [
        [
            word for word in dict.fromkeys(_URDU_WORD.findall(text))
            if word not in question and not word.startswith("ال") and not known.count(word, "ur") and not is_listed(word)
        ]
        for text in texts
    ]  # fmt: skip


async def _spelled_in_hindi(found: dict[int, list[str]], deps: GraphDeps) -> dict[str, str]:
    """Urdu words with Hindi letters in them. They need no model if the hadiths have the word."""
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    spelled = {word: in_urdu_letters(word) for some in found.values() for word in some}
    return {w: new for w, new in spelled.items() if words.count(new, "ur") and not foreign_words(new, "ur")}


def _replaced(text: str, own: dict[str, str], words: list[str]) -> str:
    for word in sorted(words, key=len, reverse=True):
        text = text.replace(word, own.get(word, word))
    return text
