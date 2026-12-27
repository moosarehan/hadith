"""Notices and fixed replies, always produced by code and never by an LLM."""

from collections.abc import Sequence

from app.db.hadith_store import Hadith

FABRICATED = "WARNING: at least one scholar grades this report mawdu (fabricated)."
NOT_PROPHETIC = (
    "Graded maqtu or mauquf: attributed to a Successor or Companion,"
    " not directly to the Prophet ﷺ."
)
CUT_TRANSLATION = "The English translation breaks off early in our source. The Arabic text is complete."
POINTER = "This entry only says that the hadith before it was also narrated through another chain or in other words."
INTRODUCTION = "This is from Imam Muslim's introduction, not a graded hadith of the main collection."
_BY_AUTHENTICITY = {
    "mawdu": FABRICATED,
    "daif": "Graded daif (weak).",
    "disputed": "Scholars disagree about the authenticity of this report.",
    "ungraded": "No usable grade is available for this report.",
}
_STRONG = {"sahih_by_collection", "sahih", "hasan"}

# Keyed by message, then by the user's language (see app/language.py).
MESSAGES: dict[str, dict[str, str]] = {
    "not_found": {
        "en": "No authentic hadith was found on this. Please try rephrasing your question.",
        "ur": "مستند حدیث نہیں ملی۔ براہِ کرم سوال دوسرے الفاظ میں پوچھیں۔",
        "roman_ur": "Mustanad hadith nahi mili. Barah-e-karam sawal doosre alfaz mein poochein.",
        "hi": "प्रामाणिक हदीस नहीं मिली। कृपया सवाल दूसरे शब्दों में पूछें।",
        "ar": "لم يتم العثور على حديث موثوق. يرجى إعادة صياغة السؤال.",
    },
    "reference_not_found": {
        "en": "This reference was not found in the stored collections. Please check the number.",
        "ur": "یہ حوالہ محفوظ مجموعوں میں نہیں ملا۔ براہِ کرم نمبر دوبارہ دیکھ لیں۔",
        "roman_ur": "Yeh hawala mehfooz majmuon mein nahi mila. Barah-e-karam number dobara dekh lein.",
        "hi": "यह हवाला संग्रह में नहीं मिला। कृपया नंबर दोबारा देखें।",
        "ar": "لم يتم العثور على هذا المرجع في المجموعات المخزنة. يرجى التحقق من الرقم.",
    },
    "clarify": {
        "en": "Which hadith do you mean? Please give its reference or its topic.",
        "ur": "آپ کی مراد کون سی حدیث ہے؟ براہِ کرم حوالہ یا موضوع بتائیں۔",
        "roman_ur": "Aap ki murad kaunsi hadith hai? Barah-e-karam hawala ya mauzu batayein.",
        "hi": "आपका मतलब कौन सी हदीस से है? कृपया हवाला या विषय बताएं।",
        "ar": "أي حديث تقصد؟ يرجى ذكر مرجعه أو موضوعه.",
    },
    "no_such_hadith": {
        "en": "That answer showed {count} hadiths. Please choose a number from 1 to {count}.",
        "ur": "اس جواب میں {count} احادیث دکھائی گئی تھیں۔ براہِ کرم 1 سے {count} تک کوئی نمبر بتائیں۔",
        "roman_ur": "Us jawab mein {count} ahadith dikhayi gayi thin. Barah-e-karam 1 se {count} tak koi number batayein.",
        "hi": "उस जवाब में {count} हदीसें दिखाई गई थीं। कृपया 1 से {count} तक कोई नंबर बताएं।",
        "ar": "عُرض في ذلك الجواب {count} من الأحاديث. يرجى اختيار رقم من 1 إلى {count}.",
    },
    "no_such_question": {
        "en": "You have asked {count} questions in this conversation so far. Which one do you mean?",
        "ur": "آپ نے اس گفتگو میں اب تک {count} سوال پوچھے ہیں۔ آپ کی مراد کون سا سوال ہے؟",
        "roman_ur": "Aap ne is guftagu mein ab tak {count} sawal pooche hain. Aap ki murad kaunsa sawal hai?",
        "hi": "आपने इस बातचीत में अब तक {count} सवाल पूछे हैं। आपका मतलब कौन सा सवाल है?",
        "ar": "عدد أسئلتك في هذه المحادثة حتى الآن {count}. أي سؤال تقصد؟",
    },
    "no_hadiths_there": {
        "en": "No hadiths were shown for that question.",
        "ur": "اس سوال کے جواب میں کوئی حدیث نہیں دکھائی گئی تھی۔",
        "roman_ur": "Us sawal ke jawab mein koi hadith nahi dikhayi gayi thi.",
        "hi": "उस सवाल के जवाब में कोई हदीस नहीं दिखाई गई थी।",
        "ar": "لم تُعرض أحاديث في جواب ذلك السؤال.",
    },
    "only_weak": {
        "en": "Note: this answer rests only on weak, disputed or ungraded reports.",
        "ur": "نوٹ: یہ جواب صرف ضعیف، اختلافی یا بغیر درجہ والی روایات پر مبنی ہے۔",
        "roman_ur": "Note: yeh jawab sirf zaeef, ikhtilafi ya baghair darja wali riwayat par mabni hai.",
        "hi": "नोट: यह जवाब केवल ज़ईफ़, विवादित या बिना दर्जे वाली रिवायतों पर आधारित है।",
        "ar": "ملاحظة: هذا الجواب مبني فقط على روايات ضعيفة أو مختلف فيها أو غير محكوم عليها.",
    },
    "keyword_only": {
        "en": "Semantic search is unavailable right now, so only keyword search was used.",
        "ur": "معنوی تلاش اس وقت دستیاب نہیں، اس لیے صرف الفاظ کی تلاش استعمال ہوئی۔",
        "roman_ur": "Semantic search is waqt dastiyab nahi, is liye sirf alfaz ki talash istemal hui.",
        "hi": "अर्थ-आधारित खोज अभी उपलब्ध नहीं है, इसलिए केवल शब्द खोज का उपयोग हुआ।",
        "ar": "البحث الدلالي غير متاح الآن، لذلك استُخدم البحث بالكلمات فقط.",
    },
    "partial_evidence": {
        "en": "Only partly relevant hadiths were found, so this answer may be incomplete.",
        "ur": "صرف جزوی طور پر متعلقہ احادیث ملیں، اس لیے جواب نامکمل ہو سکتا ہے۔",
        "roman_ur": "Sirf juzvi taur par mutaliqa ahadith milin, is liye jawab namukammal ho sakta hai.",
        "hi": "केवल आंशिक रूप से संबंधित हदीसें मिलीं, इसलिए जवाब अधूरा हो सकता है।",
        "ar": "لم يُعثر إلا على أحاديث ذات صلة جزئية، لذا قد يكون الجواب غير مكتمل.",
    },
    "related_only": {
        "en": "The hadiths found do not mention this topic itself. These are only related hadiths.",
        "ur": "ملنے والی احادیث میں خود اس موضوع کا ذکر نہیں ہے۔ یہ صرف اس سے ملتی جلتی احادیث ہیں۔",
        "roman_ur": "Milne wali ahadith mein khud is mauzu ka zikr nahi hai. Yeh sirf is se milti julti ahadith hain.",
        "hi": "मिली हुई हदीसों में ख़ुद इस विषय का ज़िक्र नहीं है। ये केवल इससे मिलती-जुलती हदीसें हैं।",
        "ar": "الأحاديث التي عُثر عليها لا تذكر هذا الموضوع نفسه، وإنما هي أحاديث قريبة منه.",
    },
    "evidence_only": {
        "en": "A verified explanation could not be produced, so only the relevant hadiths are shown.",
        "ur": "تصدیق شدہ وضاحت تیار نہ ہو سکی، اس لیے صرف متعلقہ احادیث دکھائی جا رہی ہیں۔",
        "roman_ur": "Tasdeeq shuda wazahat tayyar na ho saki, is liye sirf mutaliqa ahadith dikhayi ja rahi hain.",
        "hi": "सत्यापित व्याख्या तैयार नहीं हो सकी, इसलिए केवल संबंधित हदीसें दिखाई जा रही हैं।",
        "ar": "تعذر إعداد شرح موثق، لذلك تُعرض الأحاديث ذات الصلة فقط.",
    },
    "busy": {
        "en": "The AI service is busy right now, so only the hadiths are shown. For an explanation, please ask again in a few minutes.",
        "ur": "اے آئی سروس اس وقت مصروف ہے، اس لیے صرف احادیث دکھائی جا رہی ہیں۔ وضاحت کے لیے براہِ کرم چند منٹ بعد دوبارہ پوچھیں۔",
        "roman_ur": "AI service is waqt masroof hai, is liye sirf ahadith dikhayi ja rahi hain. Wazahat ke liye barah-e-karam chand minute baad dobara poochein.",
        "hi": "एआई सेवा अभी व्यस्त है, इसलिए केवल हदीसें दिखाई जा रही हैं। व्याख्या के लिए कृपया कुछ मिनट बाद फिर पूछें।",
        "ar": "خدمة الذكاء الاصطناعي مشغولة الآن، لذلك تُعرض الأحاديث فقط. للحصول على الشرح يرجى إعادة السؤال بعد بضع دقائق.",
    },
    "partly_verified": {
        "en": "Parts of the explanation could not be verified and were left out. Please read the hadiths too.",
        "ur": "وضاحت کے کچھ حصوں کی تصدیق نہ ہو سکی، اس لیے انہیں ہٹا دیا گیا۔ براہِ کرم احادیث بھی پڑھیں۔",
        "roman_ur": "Wazahat ke kuch hisson ki tasdeeq na ho saki, is liye unhein hata diya gaya. Barah-e-karam ahadith bhi parhein.",
        "hi": "व्याख्या के कुछ हिस्सों की पुष्टि नहीं हो सकी, इसलिए उन्हें हटा दिया गया। कृपया हदीसें भी पढ़ें।",
        "ar": "تعذر التحقق من بعض أجزاء الشرح فحُذفت. يرجى قراءة الأحاديث أيضًا.",
    },
    "not_a_ruling": {
        "en": "This is not a religious ruling (fatwa). Please consult a qualified scholar.",
        "ur": "یہ فتویٰ نہیں ہے۔ براہِ کرم کسی مستند عالم سے رجوع کریں۔",
        "roman_ur": "Yeh fatwa nahi hai. Barah-e-karam kisi mustanad aalim se ruju karein.",
        "hi": "यह फ़तवा नहीं है। कृपया किसी योग्य आलिम से संपर्क करें।",
        "ar": "هذا ليس فتوى. يرجى الرجوع إلى عالم مؤهل.",
    },
    "collection_unavailable": {
        "en": "The requested collection is not available here.",
        "ur": "مطلوبہ مجموعہ یہاں دستیاب نہیں ہے۔",
        "roman_ur": "Matlooba majmua yahan dastiyab nahi hai.",
        "hi": "मांगा गया संग्रह यहां उपलब्ध नहीं है।",
        "ar": "المجموعة المطلوبة غير متوفرة هنا.",
    },
    "chapter_unknown": {
        "en": "The requested chapter was not recognised, so all chapters were searched.",
        "ur": "مطلوبہ باب پہچانا نہیں گیا، اس لیے تمام ابواب میں تلاش کی گئی۔",
        "roman_ur": "Matlooba baab pehchana nahi gaya, is liye tamam abwab mein talash ki gayi.",
        "hi": "मांगा गया अध्याय पहचाना नहीं गया, इसलिए सभी अध्यायों में खोज की गई।",
        "ar": "لم يُتعرف على الباب المطلوب، لذلك شمل البحث جميع الأبواب.",
    },
}


def message(key: str, language: str) -> str:
    return MESSAGES[key][language]


def hadith_notices(hadith: Hadith) -> list[str]:
    notices = []
    if hadith.is_introduction:
        notices.append(INTRODUCTION)
    elif hadith.authenticity in _BY_AUTHENTICITY:
        notices.append(_BY_AUTHENTICITY[hadith.authenticity])
    if any(grade.not_prophetic for grade in hadith.grades):
        notices.append(NOT_PROPHETIC)
    if hadith.cut_translation and hadith.text_ar:
        notices.append(CUT_TRANSLATION)
    if hadith.points_to is not None:
        notices.append(POINTER)
    return notices


def source_rank(hadith: Hadith) -> int:
    """0 for Bukhari and Muslim, 1 for a sound report of another book, 2 for all others."""
    if hadith.authenticity == "sahih_by_collection":
        return 0
    return 1 if hadith.authenticity in _STRONG else 2


def rests_only_on_weak(hadiths: Sequence[Hadith]) -> bool:
    return bool(hadiths) and all(hadith.authenticity not in _STRONG for hadith in hadiths)


def has_fabricated(hadiths: Sequence[Hadith]) -> bool:
    return any(hadith.authenticity == "mawdu" for hadith in hadiths)
