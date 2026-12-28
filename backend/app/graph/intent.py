"""Deterministic reading of what the user wants done with a named hadith."""

import re

from app.language import LANGUAGE_WORDS
from app.ordinals import figure, ordinal, word_set, words_of

_SHOW = word_set(
    "show me please hadith hadees hadis hadeeth ahadith the a give tell read text full of what is"
    " and aur number no se ko ki ka ke par kya hai mujhe dikhao dikha dikhaen dikhaiye do den dein"
    " batao bata bataen bataiye sunao suna sunaen sharif first second one wali wala doosri dusri pehli"
    " دکھاؤ دکھائیں دکھا دو دیں بتاؤ بتائیں سناؤ سنائیں حدیث حديث کیا ہے مجھے اور کی کا کے کو و"
    " اعرض هات अर हदीस दिखाओ दिखाइए बताओ सुनाओ और की का मुझे क्या है"
)
# Small and polite words. They say nothing about what is wanted.
_FILLER = word_set(
    "can could would will you u i we want need to for it its this that these those them they in into on at"
    " ok okay now just plz pls kindly again more also too then so ones which was were am be my us let from"
    " s ll d m re hey hi thanks thank with by hadiths hadeeths saying"
    " ye yeh wo woh jo is iss us isko isay ise usko use usay uski iski iska uska unki inki inko unko in un ab"
    " zara thora thoda thori bhi to toh mein main mai me may mn na naa han haan ji jee aap ap tum hum mjhe muje mujh"
    " humein hamein hai hain ho hun hoon hu tha thi the kar karo karen kijiye krdo kardo kr kro krna karna karein kren krden karden kru krun karu karun krdu krdo kardu krdy krde krwao krwa"
    " karke krke kay ky dena dijiye dijiyega dijye dain de kia chahiye chahta chahti sakte sakta sakti phir fir"
    " bohat bahut bohot buhat buht bahot bht boht very much bilkul bilkol sirf only he hee mjy mjhy"
    " بہت بالکل صرف ہی बहुत बिल्कुल सिर्फ ही"
    " dobara wapas wale waali walli nambar nmbr shareef bhai yaar acha accha aik hadeesein ahadees hadithein hadeesen"
    " یہ وہ جو اس اسے اسکو اسکی ان انہیں اب ذرا تھوڑا تھوڑی بھی تو میں سے پر نے ہیں ہو ہوں کر دے دیجیے دیجئے دینا"
    " کرو کریں کرنا کیجیے کیجئے کرکے پھر دوبارہ آپ تم ہم ہمیں چاہیے والی والا والے نمبر شریف احادیث حدیثیں جی براہ کرم بھائی مہربانی"
    " यह ये वह वो जो इस इसे इसको इसकी इसका उस उसे उसको उसकी इन इनको अब ज़रा जरा थोड़ा थोड़ी भी तो में से पर ने हैं हो हूं"
    " कर दो दे दें दीजिए दीजिये देना करो करें करना कीजिए करके फिर दोबारा आप तुम हम हमें चाहिए वाली वाला वाले नंबर नम्बर"
    " शरीफ हदीसें हदीसों के को जी प्लीज कृपया भाई एक ओके मेरे मेरी सकते सकता"
    " هذا هذه الحديث الأحاديث لي من فضلك في رقم ما هو هي لنا"
)
_EXPLAIN = word_set(
    "explain explanation meaning mean means does it in detail simple words describe wazahat samjhao"
    " samjha samjhaen samjhaiye matlab tashreeh sharah mafhoom"
    " وضاحت تشریح مطلب مفہوم سمجھاؤ سمجھائیں اشرح شرح معنى"
    " समझाओ समझाइए मतलब व्याख्या वज़ाहत"
)
# How something is to be explained. A message with one of these words also wants an explanation.
_MANNER = word_set(
    "explained explaining elaborate clarify clarified simplify simplified simpler simply easy easily easier"
    " understand understandable detailed details briefly brief short clearly clear properly well nicely better"
    " way language say says about translate translation summarize summarise summary"
    " smjhao smjha smjao samjao samjhado samjhaado samjhain samjhayen samjhana samjhna samajh samjh smjh aye aaye"
    " aa jaye jae jaaye aasani aasaan asaan asan aasan easy alfaaz alfaz lafzon lafzo lafz zaban zubaan zuban"
    " achi achhi acchi ache achay acha tarah tarha trah tafseel tafseelan mukhtasar mukhtasir khulasa saada sada"
    " seedhi seedhe wazeh wazahat wazahaten tarjuma tarjama kehta kehti kehte kehna kehrahi bare baray baare mutaliq bara"
    " سمجھا سمجھائیے سمجھادو سمجھنا سمجھ آجائے آئے جائے آسان آسانی الفاظ لفظوں زبان اچھی اچھے طرح تفصیل مختصر خلاصہ سادہ واضح"
    " ترجمہ کہتی کہتا کہتے کہنا بارے متعلق ایکسپلین سمپل"
    " समझा समझाएं समझाइये समझना समझ आए आ जाए जाये आसान आसानी अल्फाज अल्फ़ाज़ लफ्जों लफ़्ज़ों शब्दों भाषा ज़बान जबान अच्छी अच्छे"
    " अच्छा तरह तफसील विस्तार संक्षेप सादा सरल साफ तर्जुमा अनुवाद कहती कहता कहते कहना बारे एक्सप्लेन एक्सप्लेन एक्स्प्लेन सिंपल सिम्पल"
    " ईजी इजी ईज़ी वर्ड्स लैंग्वेज डिटेल मीनिंग"
    " وضح فسر بسيطة سهلة بكلمات بلغة معنى بالتفصيل ببساطة"
)
_FURTHER = _SHOW | _FILLER
_WISHES = _EXPLAIN | _MANNER

SOUNDS = 4  # with fewer consonants, words of different meaning look the same ("kehna" and "khana")


def _sound(word: str) -> str:
    """The consonants of a word in Latin letters, or nothing if there are too few of them.

    Roman Urdu has no fixed spelling: "samjhado", "smjhadu" and "samjha doo" are all smjhd.
    """
    sound = re.sub(r"(.)\1+", r"\1", re.sub("[aeiouy]", "", word)) if word.isascii() else ""
    return sound if len(sound) >= SOUNDS else ""


_FURTHER_SOUNDS = frozenset(filter(None, map(_sound, _FURTHER)))
_WISH_SOUNDS = frozenset(filter(None, map(_sound, _WISHES)))
LONG_WORD = 6  # letters; of shorter words, one letter more or less makes another word
_LONG_WISHES = tuple(word for word in _WISHES if len(word) >= LONG_WORD)

# A yes-or-no question about one of these asks for a ruling.
_REASON_OR_FACT = word_set(
    "why kyun kyon kyu kiyun kiyu kiun kion kaun kon kab kahan kitna kitni kitne"
    " کیوں کون کب کہاں کتنا کتنی کتنے لماذا متى أين क्यों क्यूं क्यूँ कौन कब कहाँ कहां कितना कितनी कितने"
)
_WHY = word_set("why kyun kyon kyu kiyun kiyu kiun kion کیوں لماذا क्यों क्यूं क्यूँ")
_FIRST = word_set("who whom whose when where")  # further on they only join: "the man who ..."
_YES_NO = word_set("is are am can may does do should must will kya kia کیا क्या هل")
_RULING = word_set(
    "haram halal haraam halaal jaiz jayez najaiz allowed permissible permitted forbidden prohibited"
    " lawful unlawful obligatory compulsory farz fard wajib valid invalid break breaks broken makruh"
    " toot tut tootta tutta tootega sakta sakti sakte"
    " حرام حلال جائز ناجائز فرض واجب مکروہ ٹوٹ ٹوٹتا ٹوٹے سکتا سکتی سکتے يجوز واجب مكروه"
    " हराम हलाल जायज़ जायज नाजायज़ फ़र्ज़ फर्ज वाजिब टूट टूटता सकता सकती सकते"
)

_AUTHENTICITY = word_set(
    "authentic authenticity weak sahih saheeh sahi zaeef daif mustanad grade grading darja fabricated"
    " صحیح ضعیف مستند موضوع درجہ صحيح ضعيف सहीह सही ज़ईफ़ जईफ प्रामाणिक"
)

_CHAPTER = word_set(
    "chapter chapters book section baab bab abwab kitab kitaab باب ابواب کتاب كتاب अध्याय किताब बाब"
)


def _words(text: str) -> set[str]:
    return set(words_of(text))


def _without_places(text: str) -> set[str]:
    return {word for word in _words(text) if ordinal(word) is None and figure(word) is None}


def _beyond_showing(text: str) -> set[str]:
    return {
        word for word in _without_places(text)
        if word not in _FURTHER and (word in _WISHES or _sound(word) not in _FURTHER_SOUNDS)
    }  # fmt: skip


def wants_text_only(text: str) -> bool:
    return not _beyond_showing(text)


def wants_explanation(text: str) -> bool:
    """An explanation and nothing else, in whatever manner, language or spelling."""
    words = _beyond_showing(text)
    known = _WISHES | LANGUAGE_WORDS
    return bool(words) and all(
        word in known or _sound(word) in _WISH_SOUNDS or _mistyped(word) for word in words
    )


def _mistyped(word: str) -> bool:
    """A long wish with one letter missing, added, changed or swapped: "expain", "explian"."""
    return len(word) >= LONG_WORD and any(_one_slip(word, wish) for wish in _LONG_WISHES)


def _one_slip(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    start = next((n for n, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
    a, b = a[start:], b[start:]
    return a[1:] == b[1:] or a[1:] == b or a == b[1:] or (a[:2] == b[1::-1] and a[2:] == b[2:])


def asks_for_ruling(text: str) -> bool:
    words = _words(text)
    return bool(words & _YES_NO) and bool(words & _RULING)


def asks_authenticity(text: str) -> bool:
    return bool(_words(text.replace("da'if", "daif")) & _AUTHENTICITY)


def names_chapter(text: str) -> bool:
    return bool(_words(text) & _CHAPTER)


def asks_for_one_thing(text: str) -> bool:
    """Why, who, when, where or how many: that wants an answer, also with "explain it in easy words" behind it."""
    words = words_of(text)
    return not _REASON_OR_FACT.isdisjoint(words) or bool(words) and words[0] in _FIRST


def asks_why(text: str) -> bool:
    return bool(_words(text) & _WHY)


def asks_something_particular(text: str) -> bool:
    """About a shown hadith, but more than "show it" or "explain it", such as "what is the reward?"."""
    return not wants_text_only(text) and not wants_explanation(text)
