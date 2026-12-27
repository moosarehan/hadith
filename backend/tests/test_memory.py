"""Follow-ups: which hadith of the conversation a message means, and in which language to answer."""

import pytest

from app.errors import ProviderUnavailableError
from app.graph.intent import wants_explanation, wants_text_only
from app.graph.memory import find_target, named_places, recall
from app.language import LANGUAGE_NAMES, detect_language, requested_language
from app.llm.schemas import ContextualizedQuestion, Draft, RouteDecision
from app.ordinals import LAST, figure, fold, ordinal
from tests.test_graph import FakeLlm, FakeRetriever, Harness, draft, verdict

LYING = ["bukhari:2", "bukhari:3", "bukhari:7", "abudawud:2", "bukhari:1"]
CHARITY = ["muslim:6541", "muslim:6542", "muslim:6543"]


def cites(*ids):
    return Draft.model_validate(
        {"statements": [{"text": f"Point {n} is praised.", "hadith_ids": [i]} for n, i in enumerate(ids, 1)]}
    )


@pytest.fixture
def make(store):
    def build(*results, llm=None, **changes):
        return Harness(store, FakeRetriever(*results), llm or FakeLlm(), **changes)
    return build


@pytest.fixture
async def two_questions(make):
    """The screen shows the hadiths in the order in which the statements cite them, then the others."""
    charity = cites("muslim:6543", "muslim:6541", "muslim:6542")
    answers = [cites("bukhari:7", "bukhari:2", "bukhari:3"), charity, None]

    def write(data):
        return answers.pop(0) if answers[0] else FakeLlm.generate(h.llm, data)

    h = make(LYING, CHARITY, llm=FakeLlm(generate=write), max_evidence=3)
    await h.ask("What did the Prophet say about lying?")
    await h.ask("What did the Prophet say about charity?")
    return h


def shown(reply):
    return [hadith.hadith_id for hadith in reply.hadiths]


# --- words ---------------------------------------------------------------------------------


@pytest.mark.parametrize("words, number", [
    ("first pehli pehle پہلی पहली فرسٹ फर्स्ट الأولى", 1), ("second doosri dusri دوسری दूसरी الثانية", 2),
    ("chauthi chothi fourth چوتھی चौथी", 4), ("panchvi paanchween پانچویں पाँचवीं पांचवी", 5),
    ("chhati chhatti sixth چھٹی छठी", 6), ("saatvi satwin ساتویں सातवीं", 7), ("aathvi athwin آٹھویں आठवीं", 8),
    ("navi nawin نویں नौवीं", 9), ("daswi dasvin دسویں दसवीं", 10), ("last aakhri آخری आख़िरी", LAST),
])
def test_ordinals_in_every_language(words, number):
    assert [ordinal(fold(word)) for word in words.split()] == [number] * len(words.split())
    assert figure(fold("۴")) == figure("4th") == 4 and ordinal("saath") is ordinal("chahti") is None


@pytest.mark.parametrize("text, language", [
    ("is ko English mein karo", "en"), ("Roman Urdu mein samjhao", "roman_ur"), ("explain it in simple Urdu", "ur"),
    ("रोमन उर्दू में एक्सप्लेन करो", "roman_ur"), ("इंग्लिश में करो", "en"), ("اردو میں سمجھاؤ", "ur"),
    ("Hindi mein batao", "hi"), ("اشرح بالإنجليزية", "en"), ("Hadith about anger in English", "en"),
    ("What is patience called in Arabic?", None), ("Arabic zaban ki ahmiyat", None), ("pehli hadith samjhao", None),
])
def test_requested_language(text, language):
    assert requested_language(text) == language


def test_a_short_roman_urdu_message_is_recognised():
    for text in ("chauthi hadith", "aakhri hadith samjha do", "aur asaan alfaaz"):
        assert detect_language(text) == "roman_ur"
    assert detect_language("explain the second hadith") == "en"


# --- the numbers on the screen ---------------------------------------------------------------


@pytest.mark.parametrize("text, expected", [
    ("pehli hadith mujhe achi tarah samjha do, wo kya kehte hain", "muslim:6543"),
    ("doosri hadith samjhao", "muslim:6541"), ("explain the third one", "muslim:6542"), ("hadith number 3 samjhao", "muslim:6542"),
    ("जो पहली हदीस है वो मुझे अच्छी तरह समझा दो, वो क्या कहते हैं", "muslim:6543"), ("सेकंड हदीस एक्सप्लेन करो", "muslim:6541"),
    ("دوسری حدیث آسان الفاظ میں سمجھائیں", "muslim:6541"), ("اشرح الحديث الثاني", "muslim:6541"), ("aakhri hadith samjhao", "muslim:6542"),
    ("1 hadees 1 question ko easy explain krdo", "bukhari:7"), ("pehle sawal ki doosri hadith samjhao", "bukhari:2"),
    ("question 1 hadith 3 explain", "bukhari:3"), ("explain hadith 2 of the first question", "bukhari:2"),
    ("question 1 ki panchvi hadith samjhao", "bukhari:1"),  # stands behind "show more"
])  # fmt: skip
async def test_numbers_mean_what_the_screen_shows(two_questions, text, expected):
    h = two_questions
    h.llm.calls.clear()
    reply = await h.ask(text)
    assert shown(reply) == [expected] and reply.status == "answered" and reply.answer
    assert h.llm.tasks() == ["explain", "verify"] and len(h.retriever.calls) == 2  # no new search
    assert [row["id"] for row in h.llm.given("explain")[0]["hadiths"]] == [expected]


async def test_the_list_is_kept_while_its_hadiths_are_explained(two_questions):
    h = two_questions
    for text, expected in [("pehli hadith samjhao", "muslim:6543"), ("doosri hadith samjhao", "muslim:6541"),
                           ("agli hadith samjhao", "muslim:6542"), ("Bukhari 1 dikhao", "bukhari:1"), ("teesri hadith samjhao", "muslim:6542")]:
        assert shown(await h.ask(text)) == [expected], text
    assert shown(await h.ask("pehli aur teesri hadith samjhao")) == ["muslim:6543", "muslim:6542"]
    assert shown(await h.ask("pehle sawal ki pehli hadith samjhao")) == ["bukhari:7"]
    assert shown(await h.ask("doosri hadith samjhao")) == ["muslim:6541"]


@pytest.mark.parametrize("text, places", [
    ("hadees 1  2 aur 3 teeno hadees buht he easy roman urdu mai smjhadu", [0, 1, 2]),
    ("hadith 1 aur 3 dono bht asan alfaaz me smjhaa dain", [0, 2]), ("explain hadith 1 and 2 both very simply", [0, 1]),
    ("پہلی اور تیسری دونوں حدیثیں بہت آسان سمجھاؤ", [0, 2]), ("पहली और दूसरी दोनों हदीस बहुत आसान समझाओ", [0, 1]),
])  # fmt: skip
async def test_several_hadiths_in_any_spelling_get_the_easy_explanation(two_questions, text, places):
    h = two_questions
    h.llm.calls.clear()
    assert shown(await h.ask(text)) == [["muslim:6543", "muslim:6541", "muslim:6542"][n] for n in places]
    assert h.llm.tasks() == ["explain", "verify"]


def test_words_of_another_meaning_are_not_taken_for_a_wish():
    for text in ("doosri hadith mein khana", "hadith 2 ka sawab", "hadith 2 shohar", "hadith 1 talaq"):
        assert not wants_explanation(text) and not wants_text_only(text), text


async def test_a_number_that_was_not_shown_is_said_so(two_questions):
    h = two_questions
    h.llm.calls.clear()
    for text, words in [("9th hadith explain", "3 hadiths"), ("question 7 ki pehli hadith samjhao", "2 sawal")]:
        reply = await h.ask(text)
        assert reply.status == "needs_clarification" and words in reply.answer[0].text and reply.hadiths == []
    assert h.llm.calls == [] and shown(await h.ask("hadith 2 samjhao")) == ["muslim:6541"]


@pytest.mark.parametrize("text", [
    "koi doosri hadith batao", "Bukhari ki pehli hadith samjhao", "What is the first hadith about prayer?",
    "doosri shaadi ke bare mein hadith", "teesri talaq ka hukm", "aur batao", "thanks",
])  # fmt: skip
async def test_other_meanings_are_left_to_the_model(two_questions, text):
    memory = recall((await two_questions.state())["messages"])
    assert find_target(text, memory) is None and named_places(text) == ()


async def test_answers_saved_before_this_existed_are_understood(two_questions):
    h = two_questions
    await h.ask("doosri hadith samjhao")
    messages = (await h.state())["messages"]
    for message in messages:
        for key in ("follow_up", "question_number", "notice_keys"):
            message.additional_kwargs.get("payload", {}).pop(key, None)
    memory = recall(messages)
    assert memory.questions == 2 and memory.numbered().ids == ("muslim:6543", "muslim:6541", "muslim:6542")
    assert memory.last.follow_up == "hadith"


async def test_a_question_about_a_numbered_hadith(two_questions):
    h = two_questions
    # The model has miscounted. The user's own number wins.
    h.llm.overrides["contextualize"] = ContextualizedQuestion(standalone_question="What is the reward?", hadith_positions=[1])
    assert shown(await h.ask("What is the reward in the second hadith?")) == ["muslim:6541"]
    given = h.llm.given("contextualize")[-1]
    assert [row["position"] for row in given["hadiths_shown"]] == [1, 2, 3]
    assert h.llm.given("generate")[-1]["particular_question"]
    h.llm.overrides["contextualize"] = ProviderUnavailableError()
    assert shown(await h.ask("doosri hadith mein sawab kya hai?")) == ["muslim:6541"]


async def test_the_model_is_told_which_hadith_was_explained_last(two_questions):
    h = two_questions
    await h.ask("doosri hadith samjhao")
    h.llm.overrides["contextualize"] = ContextualizedQuestion(standalone_question="x", hadith_positions=[2])
    assert shown(await h.ask("is mein sawab kya hai?")) == ["muslim:6541"]
    rows = h.llm.given("contextualize")[-1]["hadiths_shown"]
    assert [row.get("explained_last") for row in rows] == [None, True, None]


# --- the language of the explanation -----------------------------------------------------------


async def test_the_same_explanation_in_another_language(two_questions):
    h = two_questions
    await h.ask("doosri hadith samjhao")
    first = await h.ask("is ko English mein karo")
    assert shown(first) == ["muslim:6541"] and first.answer[0].text == "Being steadfast is praised."
    given = h.llm.given("translate")[-1]
    assert given["answer_language"] == "English" and given["translate"][0]["hadith_ids"] == ["muslim:6541"]
    assert "صبر" in (await h.ask("Urdu mein karo")).answer[0].text
    roman = (await h.ask("ab Roman Urdu mein samjhao")).answer[0].text
    assert roman.isascii() and "sabr" in roman.lower()
    assert shown(await h.ask("teesri hadith Hindi mein samjhao")) == ["muslim:6542"]
    assert h.llm.given("explain")[-1]["answer_language"] == LANGUAGE_NAMES["hi"]
    assert len(h.retriever.calls) == 2


async def test_a_whole_answer_in_another_language_is_still_that_answer(two_questions):
    h = two_questions
    h.llm.overrides["generate"] = cites("muslim:6543")
    reply = await h.ask("is ko English mein karo")
    assert shown(reply) == CHARITY and len(h.retriever.calls) == 2
    given = h.llm.given("translate")[-1]
    assert given["question"] == "What did the Prophet say about charity?"
    assert [s["hadith_ids"] for s in given["translate"]] == [["muslim:6543"], ["muslim:6541"], ["muslim:6542"]]
    assert shown(await h.ask("doosri hadith samjhao")) == ["muslim:6541"]
    reply = await h.ask("pehle sawal ka jawab English mein do")
    assert set(shown(reply)) == {"bukhari:2", "bukhari:3", "bukhari:7"} and len(reply.more_hadiths) == 2


async def test_asked_once_more_it_becomes_simpler(two_questions):
    h = two_questions
    await h.ask("doosri hadith samjhao")
    await h.ask("aur asaan alfaaz mein samjhao")
    assert h.llm.given("explain")[-1]["simpler"][0]["hadith_ids"] == ["muslim:6541"]
    assert h.llm.given("translate") == []


async def test_a_bare_number_goes_on_in_the_language_of_the_conversation(two_questions):
    h = two_questions
    await h.ask("doosri hadith samjhao")
    await h.ask("explain hadith 3")
    assert (await h.state())["language"] == "roman_ur"


# --- nothing is made up -------------------------------------------------------------------------


async def test_the_hadith_itself_stays_exactly_as_it_is_stored(two_questions, store):
    h = two_questions
    for text in ("doosri hadith samjhao", "is ko English mein karo", "doosri hadith Urdu mein asaan karke samjhao"):
        reply = await h.ask(text)
        [saved] = store.get_many(["muslim:6541"])
        [hadith] = reply.hadiths
        assert (hadith.text_ar, hadith.text_en, hadith.text_ur) == (saved.text_ar, saved.text_en, saved.text_ur)
        assert hadith.citation == saved.citation_label


async def test_an_explanation_that_fails_the_check_is_not_shown(two_questions):
    h = two_questions
    h.llm.overrides |= {"generate": draft("UNVERIFIED claim", "muslim:6541"), "verify": verdict("not_stated")}
    reply = await h.ask("explain the second hadith")
    assert reply.status == "evidence_only" and reply.answer == [] and shown(reply) == ["muslim:6541"]


async def test_a_ruling_is_never_given_in_a_follow_up_either(make):
    llm = FakeLlm(route=RouteDecision(route="fatwa"))
    h = make(["bukhari:2", "bukhari:3"], llm=llm)
    await h.ask("Is my divorce valid?")
    assert any("fatwa" in notice for notice in (await h.ask("explain the second hadith")).notices)
    assert h.llm.given("verify")[-1]["is_fatwa_question"]


async def test_a_named_hadith_is_explained_even_when_the_router_fails(make):
    h = make(llm=FakeLlm(route=ProviderUnavailableError()))
    for text in ("Bukhari 1 ki wazahat asaan alfaaz mein karo", "Bukhari 1 mein niyyat ka zikr kaise hai"):
        reply = await h.ask(text, text)
        assert shown(reply) == ["bukhari:1"] and reply.answer
    assert h.llm.tasks().count("route") == 1 and h.retriever.calls == []
