import os
import re
import sys
import tempfile
from contextlib import contextmanager

from .dictionary import assign_fragment_keys, build_temp_dic_dir, compute_fragment_table
from .errors import DictionaryConflictError, SyllableCountMismatchError, WordGroupingError
from .overrides import load_overrides
from .report import ScoreReport, check_score, format_report, locate, to_overrides_tsv
from .score_rewrite import rename_lyrics
from .wordgrouping import group_notes_into_words

__all__ = [
    "extract_fullcontext_english",
    "extract_fullcontext_mixed",
    "is_english_lyric",
    "check_score",
    "format_report",
    "to_overrides_tsv",
    "ScoreReport",
    "DictionaryConflictError",
    "SyllableCountMismatchError",
    "WordGroupingError",
]


# Kana, CJK ideographs and full-width forms: any of these makes a lyric
# Japanese, whatever else it contains.
_JAPANESE_CHARS = re.compile("[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]")
_LATIN_LETTERS = re.compile("[A-Za-z]")


def is_english_lyric(lyric):
    """True if a note lyric is English: it has a Latin letter and no Japanese
    (kana / kanji / full-width) character."""
    return bool(_LATIN_LETTERS.search(lyric)) and not _JAPANESE_CHARS.search(lyric)


@contextmanager
def _located_errors(xml_path, notes):
    """Add the measure numbers of the offending notes to conversion errors."""
    try:
        yield
    except (WordGroupingError, SyllableCountMismatchError) as e:
        where = locate(xml_path, notes, e.note_indices or [])
        if where:
            e.args = ("{0}: {1}".format(where, e.args[0]),) + e.args[1:]
        raise


def _print_report(xml_path, overrides_path, mixed):
    report = check_score(xml_path, overrides_path=overrides_path, mixed=mixed)
    print(format_report(report), file=sys.stderr)


def _resolve_fragments(sinsy, xml_path, notes, words, overrides, tmp_dir):
    """Build the fragment table. A fragment text that needs two readings in
    this song gets one key per reading: the score is copied with the
    affected notes' lyrics renamed, and sinsy reloads the copy.

    Raises:
        DictionaryConflictError: a fragment needs two readings, but the
            score's notes could not be matched to rename them.
    """
    table, renames = assign_fragment_keys(words, overrides)
    if renames:
        renamed_path = os.path.join(tmp_dir, "renamed.xml")
        if not rename_lyrics(xml_path, notes, renames, renamed_path):
            compute_fragment_table(words, overrides)  # raises DictionaryConflictError
        sinsy.clearScore()
        if not sinsy.loadScoreFromMusicXML(renamed_path):
            raise RuntimeError("Failed to reload the score with renamed lyrics")
    return table


def extract_fullcontext_english(xml_path, overrides_path=None, verbose=False):
    """Extract HTS full-context labels for a MusicXML file with English
    lyrics (words split across notes via <lyric>/<syllabic>).

    Args:
        xml_path (str): Path to a MusicXML file with English lyrics.
        overrides_path (str, optional): Path to a TSV file of manual
            word -> syllable-phoneme overrides, checked before g2p_en.
        verbose (bool): print a report of the score to stderr first: each
            word's syllable phonemes and their source, and every problem
            found by measure (see :func:`check_score`).

    Returns:
        list of str: HTS full-context label lines.

    Raises:
        WordGroupingError: malformed syllabic begin/middle/end sequence.
        SyllableCountMismatchError: a word's G2P syllable count doesn't
            match how many notes it spans in the score.
        DictionaryConflictError: the same lyric fragment text requires
            different phonemes in two different words in this song, and the
            score's notes could not be matched to rename them apart (a
            fragment with two readings is otherwise handled automatically).
    """
    from ..sinsy import Sinsy  # local import: avoid a cycle with pysinsy/__init__.py

    if verbose:
        _print_report(xml_path, overrides_path, mixed=False)

    sinsy = Sinsy()  # a fresh instance; the shared _global_sinsy dictionary differs per song
    sinsy.loadScoreFromMusicXML(xml_path)
    notes = sinsy.getNotes()
    overrides = load_overrides(overrides_path)

    with tempfile.TemporaryDirectory(prefix="pysinsy_score_") as tmp_dir:
        with _located_errors(xml_path, notes):
            words = group_notes_into_words(notes)
            fragment_table = _resolve_fragments(sinsy, xml_path, notes, words, overrides, tmp_dir)
        with build_temp_dic_dir(fragment_table) as dic_dir:
            if not sinsy.setLanguages("e", dic_dir):
                raise RuntimeError("Failed to configure English dictionary/config for sinsy")
            labels = sinsy.createLabelData(False, 1, 1).getData()

    sinsy.clearScore()
    return labels


def extract_fullcontext_mixed(xml_path, overrides_path=None, japanese_dic_dir=None, verbose=False):
    """Extract HTS full-context labels for a MusicXML file whose lyrics mix
    Japanese and English, note by note.

    A note is English if its lyric passes :func:`is_english_lyric`; those
    notes go through the same word grouping / G2P as
    :func:`extract_fullcontext_english`, and every other note is left to
    sinsy's Japanese dictionary. Each syllable's label carries its own
    language (b4: JPN or ENG). A score with no English lyric gives the same
    labels as :func:`pysinsy.extract_fullcontext`.

    Args:
        xml_path (str): Path to a MusicXML file.
        overrides_path (str, optional): Path to a TSV file of manual
            word -> syllable-phoneme overrides, checked before g2p_en.
        japanese_dic_dir (str, optional): Directory holding sinsy's Japanese
            dictionary; defaults to the bundled one.
        verbose (bool): as in :func:`extract_fullcontext_english`.

    Returns:
        list of str: HTS full-context label lines.

    Raises:
        WordGroupingError: malformed syllabic sequence among the English
            notes, or a Japanese note inside an open English word.
        SyllableCountMismatchError, DictionaryConflictError: as in
            :func:`extract_fullcontext_english`.
    """
    from .. import get_default_dic_dir
    from ..sinsy import Sinsy

    if japanese_dic_dir is None:
        japanese_dic_dir = get_default_dic_dir()

    if verbose:
        _print_report(xml_path, overrides_path, mixed=True)

    sinsy = Sinsy()
    sinsy.loadScoreFromMusicXML(xml_path)
    notes = sinsy.getNotes()
    with _located_errors(xml_path, notes):
        words = group_notes_into_words(notes, skip=lambda lyric: not is_english_lyric(lyric))
    overrides = load_overrides(overrides_path)

    # "je": sinsy tries the Japanese dictionary first and gives the English
    # one only the notes it could not convert. The Japanese table has no
    # Latin-letter entries, so English lyrics always fall through to it.
    with tempfile.TemporaryDirectory(prefix="pysinsy_score_") as tmp_dir:
        with _located_errors(xml_path, notes):
            fragment_table = _resolve_fragments(sinsy, xml_path, notes, words, overrides, tmp_dir)
        with build_temp_dic_dir(fragment_table, japanese_dic_dir=japanese_dic_dir) as dic_dir:
            if not sinsy.setLanguages("je", dic_dir):
                raise RuntimeError("Failed to configure Japanese+English dictionaries for sinsy")
            labels = sinsy.createLabelData(False, 1, 1).getData()

    sinsy.clearScore()
    return labels
