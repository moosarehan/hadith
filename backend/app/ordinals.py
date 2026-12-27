"""Numbers and places in a list, in the words that users write. Deterministic, no LLM."""

import re
import unicodedata

from app.corpus.citations import ascii_digits

LAST = -1
_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u093c]")  # vowel signs, hamza and nukta
_SAME = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ہ", "ه": "ہ", "ھ": "ہ", "ँ": "ं"})


def fold(text: str) -> str:
    """One spelling for letters that keyboards write in several ways. Only to compare words."""
    text = _MARKS.sub("", unicodedata.normalize("NFD", ascii_digits(text).casefold()))
    return unicodedata.normalize("NFC", text).translate(_SAME)


def words_of(text: str) -> list[str]:
    return re.findall(r"[^\s.,;:!?؟۔،؛।()\[\]\"'’‘“”#/&+-]+", fold(text))


def word_set(text: str) -> frozenset[str]:
    return frozenset(words_of(text))


_WRITTEN = {
    1: "first 1st pehli pehla pehle pehly pehlay pahli pahla pahle phli phla phle فرسٹ پہلی پہلا پہلے"
    " फर्स्ट पहली पहला पहले الأول الأولى اول اولی",
    2: "second 2nd doosri doosra doosre dusri dusra dusre dosri dosra dosre doosray dusray سیکنڈ دوسری"
    " دوسرا دوسرے सेकंड सेकेंड दूसरी दूसरा दूसरे दुसरी दुसरा दुसरे الثاني الثانية",
    3: "third 3rd teesri teesra teesre tisri tisra tisre tesri tesra tesre تھرڈ تیسری تیسرا تیسرے"
    " थर्ड तीसरी तीसरा तीसरे الثالث الثالثة",
    4: "fourth chauthi chautha chauthe chothi chotha chothe chouthi choutha chouthe chauti chouti فورتھ"
    " چوتھی چوتھا چوتھے फोर्थ चौथी चौथा चौथे الرابع الرابعة",
    5: "fifth پانچویں پانچواں پانچوی पांचवीं पांचवी पांचवां पांचवा पांचवें फिफ्थ الخامس الخامسة",
    6: "sixth چھٹی چھٹا چھٹے छठी छठा छठे छठवीं छठवी छटी सिक्स्थ السادس السادسة",
    7: "seventh ساتویں ساتواں सातवीं सातवी सातवां सातवा सातवें सेवंथ السابع السابعة",
    8: "eighth آٹھویں آٹھواں आठवीं आठवी आठवां आठवा आठवें एटथ الثامن الثامنة",
    9: "ninth نویں نواں नौवीं नौवी नवीं नवी नौवां नौवें التاسع التاسعة",
    10: "tenth دسویں دسواں दसवीं दसवी दसवां दसवें العاشر العاشرة",
    11: "eleventh گیارہویں گیارھویں ग्यारहवीं ग्यारहवी",
    12: "twelfth بارہویں بارھویں बारहवीं बारहवी",
    LAST: "last final aakhri akhri aakhiri akhiri آخری आखिरी आखरी अंतिम लास्ट الأخير الأخيرة",
}  # fmt: skip
_BY_WORD = {word: number for number, words in _WRITTEN.items() for word in words_of(words)}
# Roman Urdu has no fixed spelling: "panchvi", "paanchween" and "panchwin" are the same word.
_V = r"[vw]+(?:ee|ei|aa|i|e|a)n?"
_ROMAN = {
    5: rf"(?:pa+n?ch|punch){_V}",
    6: rf"chh?a?t+h?(?:i|a|e|ee|{_V})",
    7: rf"sa+t+{_V}",
    8: rf"a+t*h{_V}",
    9: rf"(?:nau|no|na){_V}",
    10: rf"das{_V}",
    11: rf"g[iy]a+ra+h?{_V}",
    12: rf"ba+ra+h?{_V}",
}
_FIGURE = re.compile(r"(\d{1,3})(?:st|nd|rd|th|vi|vin|wi|win|ween|veen|ویں|واں|वीं|वी|वां)?")
_COUNTED = {
    1: "one ek aik ایک एक वन", 2: "two do دو दो टू", 3: "three teen tin تین तीन थ्री", 4: "four char chaar چار चार फोर",
    5: "five panch paanch پانچ पांच फाइव", 6: "six che chay chhe chha چھ छह छः सिक्स", 7: "seven saat sat سات सात सेवन",
    8: "eight aath ath آٹھ आठ एट", 9: "nine nau no نو नौ नाइन", 10: "ten das دس दस टेन",
}  # fmt: skip
_COUNTS = {word: number for number, words in _COUNTED.items() for word in words_of(words)}


def ordinal(word: str) -> int | None:
    """The place that a folded word names, such as 4 for "chauthi" or LAST for "aakhri"."""
    if word in _BY_WORD:
        return _BY_WORD[word]
    return next((n for n, form in _ROMAN.items() if re.fullmatch(form, word)), None)


def figure(word: str) -> int | None:
    """4 for "4" and "4th"."""
    return int(match[1]) if (match := _FIGURE.fullmatch(word)) else None


def count_word(word: str) -> int | None:
    """4 for "four" and "chaar". Many of these mean something else too ("do" is also "give")."""
    return _COUNTS.get(word)
