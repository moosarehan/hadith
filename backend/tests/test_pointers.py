import pytest

from app.corpus.pointers import only_points


@pytest.mark.parametrize("text", [
    "A hadith like this has been narrated by A'mash with the same chain of transmitters",
    "The tradition mentioned above has also been transmitted by Hisham b. Sa'd with a different chain of narrators in a similar way",
    "This hadith been narrated through another chain, but with these words:\" He turned his face towards us",
    "(Another chain) with similar in meaning",
    "Narrated Anas bin Malik:The Prophet (ﷺ) said as above",
])
def test_an_entry_that_only_points_at_another_hadith(text):
    assert only_points(text)


@pytest.mark.parametrize("text", [
    None,
    "Do not be angry, he said, and repeated it several times.",
    "Do not buy the fruit until its good condition is clear. A hadith like this has been reported by Ibn 'Umar through another chain",
    "Hammam said:Of the ahadith narrated to us by Abu Huraira one is this: You should not wash in standing water that does not flow",
    "The believer's soul is suspended by his debt until it is settled for him. [Abu 'Eisa said:] This Hadith is Hasan Sahih",
])
def test_a_hadith_that_says_something_itself(text):
    assert not only_points(text)
