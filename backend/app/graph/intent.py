"""Deterministic reading of what the user wants done with a named hadith."""

import re

_SHOW = frozenset(
    "show me please hadith hadees hadis hadeeth ahadith the a give tell read text full of what is"
    " and aur number no se ko ki ka ke par kya hai mujhe dikhao dikha dikhaen dikhaiye do den dein"
    " batao bata bataen bataiye sunao suna sunaen sharif first second one wali wala doosri dusri pehli"
    " دکھاؤ دکھائیں دکھا دو دیں بتاؤ بتائیں سناؤ سنائیں حدیث حديث کیا ہے مجھے اور کی کا کے کو و"
    " اعرض هات अर हदीस दिखाओ दिखाइए बताओ सुनाओ और की का मुझे क्या है".split()
)
_EXPLAIN = frozenset(
    "explain explanation meaning mean means does it in detail simple words describe wazahat samjhao"
    " samjha samjhaen samjhaiye matlab tashreeh sharah mafhoom karo kar kardo karen karein kijiye"
    " وضاحت تشریح مطلب مفہوم سمجھاؤ سمجھائیں کرو کریں کیجیے اشرح شرح معنى"
    " समझाओ समझाइए मतलब व्याख्या करो करें वज़ाहत".split()
)

# A yes-or-no question about one of these asks for a ruling.
_YES_NO = frozenset("is are am can may does do should must will kya kia کیا क्या هل".split())
_RULING = frozenset(
    "haram halal haraam halaal jaiz jayez najaiz allowed permissible permitted forbidden prohibited"
    " lawful unlawful obligatory compulsory farz fard wajib valid invalid break breaks broken makruh"
    " toot tut tootta tutta tootega sakta sakti sakte"
    " حرام حلال جائز ناجائز فرض واجب مکروہ ٹوٹ ٹوٹتا ٹوٹے سکتا سکتی سکتے يجوز واجب مكروه"
    " हराम हलाल जायज़ जायज नाजायज़ फ़र्ज़ फर्ज वाजिब टूट टूटता सकता सकती सकते".split()
)

_AUTHENTICITY = frozenset(
    "authentic authenticity weak sahih saheeh sahi zaeef daif da'if mustanad grade grading darja fabricated"
    " صحیح ضعیف مستند موضوع درجہ صحيح ضعيف सहीह सही ज़ईफ़ जईफ प्रामाणिक".split()
)

_CHAPTER = frozenset(
    "chapter chapters book section baab bab abwab kitab kitaab باب ابواب کتاب كتاب अध्याय किताब बाब".split()
)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\s.,;:!?؟۔،()\"'#-]+", text.casefold()))


def wants_text_only(text: str) -> bool:
    return _words(text) <= _SHOW


def wants_explanation(text: str) -> bool:
    words = _words(text)
    return bool(words & _EXPLAIN) and words <= _SHOW | _EXPLAIN


def asks_for_ruling(text: str) -> bool:
    words = _words(text)
    return bool(words & _YES_NO) and bool(words & _RULING)


def asks_authenticity(text: str) -> bool:
    return bool(_words(text) & _AUTHENTICITY)


def names_chapter(text: str) -> bool:
    return bool(_words(text) & _CHAPTER)


def asks_something_particular(text: str) -> bool:
    """About a shown hadith, but more than "show it" or "explain it", such as "what is the reward?"."""
    return not wants_text_only(text) and not wants_explanation(text)
