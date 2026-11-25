import os
import re
import tempfile

import pytest

pytest.importorskip("g2p_en")

import pysinsy
from pysinsy.english.dictionary import compute_fragment_table
from pysinsy.english.errors import (
    DictionaryConflictError,
    SyllableCountMismatchError,
    WordGroupingError,
)
from pysinsy.english.overrides import load_overrides
from pysinsy.english.wordgrouping import (
    SYLLABIC_BEGIN,
    SYLLABIC_END,
    SYLLABIC_MIDDLE,
    SYLLABIC_SINGLE,
    NoteFragment,
    Word,
    group_notes_into_words,
)

FIXTURE = os.path.join(os.path.dirname(__file__), "song_english_lyrics.xml")

# HTS full-context labels reserve these as delimiters between fields.
_HTS_DELIMITERS = set("@^-+=_%~![$]|&#;")


def test_extract_fullcontext_english_uses_eng_tag_and_safe_phonemes():
    labels = pysinsy.extract_fullcontext_english(FIXTURE)
    assert len(labels) > 0

    joined = "\n".join(labels)
    assert "@ENG" in joined  # language tag propagated instead of JPN
    assert "@JPN" not in joined

    for label in labels:
        current_phoneme = label.split("-", 1)[1].split("+", 1)[0]
        if current_phoneme in ("xx", "pau", "sil"):
            continue
        assert re.match(r"^[A-Z0-9]+$", current_phoneme), current_phoneme
        assert not (_HTS_DELIMITERS & set(current_phoneme))


def test_overrides_path_takes_priority_over_g2p():
    with tempfile.TemporaryDirectory() as d:
        overrides_path = os.path.join(d, "overrides.tsv")
        with open(overrides_path, "w") as f:
            f.write("song\tS AH1 NG\n")  # deliberately different from g2p_en's own output

        labels = pysinsy.extract_fullcontext_english(FIXTURE, overrides_path=overrides_path)
        joined = "\n".join(labels)
        assert "AH1" in joined


def test_word_grouping_error_on_orphan_middle():
    notes = [{"lyric": "ti", "syllabic": SYLLABIC_MIDDLE, "is_rest": False, "duration": 4}]
    with pytest.raises(WordGroupingError):
        group_notes_into_words(notes)


def test_word_grouping_error_on_unterminated_word():
    notes = [{"lyric": "beau", "syllabic": SYLLABIC_BEGIN, "is_rest": False, "duration": 4}]
    with pytest.raises(WordGroupingError):
        group_notes_into_words(notes)


def test_word_grouping_skips_rests_and_empty_lyrics():
    notes = [
        {"lyric": "beau", "syllabic": SYLLABIC_BEGIN, "is_rest": False, "duration": 4},
        {"lyric": "", "syllabic": SYLLABIC_SINGLE, "is_rest": True, "duration": 4},
        {"lyric": "ful", "syllabic": SYLLABIC_END, "is_rest": False, "duration": 4},
    ]
    words = group_notes_into_words(notes)
    assert len(words) == 1
    assert words[0].text == "beauful"


def test_syllable_count_mismatch_error():
    # "wonderful" has 3 vowel nuclei per g2p_en, but only 2 notes are supplied.
    word = Word(
        text="wonderful",
        fragments=[
            NoteFragment(0, "won", SYLLABIC_BEGIN),
            NoteFragment(1, "derful", SYLLABIC_END),
        ],
    )
    with pytest.raises(SyllableCountMismatchError) as excinfo:
        compute_fragment_table([word], overrides={})
    assert excinfo.value.expected == 2
    assert excinfo.value.nucleus_count == 3


def test_dictionary_conflict_error_on_ambiguous_fragment():
    # The fragment "foo" is required to mean two different things depending on
    # whether it's the whole word "foo" or the first syllable of "foobar".
    word_a = Word(text="foo", fragments=[NoteFragment(0, "foo", SYLLABIC_SINGLE)])
    word_b = Word(
        text="foobar",
        fragments=[
            NoteFragment(1, "foo", SYLLABIC_BEGIN),
            NoteFragment(2, "bar", SYLLABIC_END),
        ],
    )
    overrides = {
        "foo": [["F", "UW1"]],
        "foobar": [["F", "UW1", "B"], ["AA1", "R"]],
    }
    with pytest.raises(DictionaryConflictError):
        compute_fragment_table([word_a, word_b], overrides=overrides)


def test_overrides_are_used_instead_of_g2p():
    with tempfile.TemporaryDirectory() as d:
        overrides_path = os.path.join(d, "overrides.tsv")
        with open(overrides_path, "w") as f:
            f.write("gizmo\tG IH1 Z . M OW1\n")

        overrides = load_overrides(overrides_path)
        word = Word(
            text="gizmo",
            fragments=[
                NoteFragment(0, "giz", SYLLABIC_BEGIN),
                NoteFragment(1, "mo", SYLLABIC_END),
            ],
        )
        table = compute_fragment_table([word], overrides)
        assert table["giz"] == ["G", "IH1", "Z"]
        assert table["mo"] == ["M", "OW1"]


MIXED_FIXTURE = os.path.join(os.path.dirname(__file__), "song_mixed_lyrics.xml")
JAPANESE_FIXTURE = os.path.join(os.path.dirname(__file__), "song070_f00001_063.xml")


def _lang_of(label):
    # b4 field: "...B:3_1_1@ENG|0/C:..."
    return label.split("/B:", 1)[1].split("@", 1)[1].split("|", 1)[0]


def _phoneme_of(label):
    return label.split("-", 1)[1].split("+", 1)[0]


def test_is_english_lyric():
    from pysinsy.english import is_english_lyric

    assert is_english_lyric("Sing")
    assert is_english_lyric("don't")
    assert not is_english_lyric("う")
    assert not is_english_lyric("たー")
    assert not is_english_lyric("す’")
    assert not is_english_lyric("ａ")  # full-width Latin counts as Japanese
    assert not is_english_lyric("")


def test_extract_fullcontext_mixed_tags_each_syllable():
    # "Sing beau-ti-ful <rest> う たー"
    labels = pysinsy.extract_fullcontext_mixed(MIXED_FIXTURE)
    voiced = [(_phoneme_of(l), _lang_of(l)) for l in labels if _phoneme_of(l) != "pau"]
    eng = [p for p, lang in voiced if lang == "ENG"]
    jpn = [p for p, lang in voiced if lang == "JPN"]
    assert eng == ["S", "IH1", "NG", "B", "Y", "UW1", "T", "AH0", "F", "AH0", "L"]
    assert jpn == ["u", "t", "a"]
    assert {lang for _, lang in voiced} == {"ENG", "JPN"}


def test_extract_fullcontext_mixed_matches_single_language_paths():
    assert pysinsy.extract_fullcontext_mixed(JAPANESE_FIXTURE) == pysinsy.extract_fullcontext(
        JAPANESE_FIXTURE
    )
    assert pysinsy.extract_fullcontext_mixed(FIXTURE) == pysinsy.extract_fullcontext_english(
        FIXTURE
    )


def _write_variant(tmp_dir, replacements):
    with open(FIXTURE, encoding="utf-8") as f:
        xml = f.read()
    for old, new in replacements:
        assert old in xml
        xml = xml.replace(old, new, 1)
    path = os.path.join(tmp_dir, "variant.xml")
    with open(path, "w", encoding="utf-8") as f:
        f.write(xml)
    return path


def test_extract_fullcontext_mixed_adjacent_languages():
    # Japanese directly followed by an English word, no rest in between.
    with tempfile.TemporaryDirectory() as d:
        path = _write_variant(d, [("<text>Sing</text>", "<text>さ</text>")])
        labels = pysinsy.extract_fullcontext_mixed(path)
    voiced = [(_phoneme_of(l), _lang_of(l)) for l in labels if _phoneme_of(l) != "pau"]
    assert voiced[:3] == [("s", "JPN"), ("a", "JPN"), ("B", "ENG")]


def test_extract_fullcontext_mixed_rejects_japanese_inside_english_word():
    with tempfile.TemporaryDirectory() as d:
        path = _write_variant(d, [("<text>ti</text>", "<text>ち</text>")])
        with pytest.raises(WordGroupingError):
            pysinsy.extract_fullcontext_mixed(path)
