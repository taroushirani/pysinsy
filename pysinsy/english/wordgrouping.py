from dataclasses import dataclass
from typing import List, Optional

from .errors import WordGroupingError

SYLLABIC_SINGLE = 0
SYLLABIC_BEGIN = 1
SYLLABIC_MIDDLE = 2
SYLLABIC_END = 3


@dataclass
class NoteFragment:
    note_index: int
    lyric: str
    syllabic: int


@dataclass
class Word:
    text: str
    fragments: List[NoteFragment]


def _text(fragments):
    return "".join(f.lyric for f in fragments)


def group_notes_into_words(notes, skip=None, errors=None) -> List[Word]:
    """Group notes (as returned by Sinsy.getNotes()) into words, using each
    note's syllabic value (single/begin/middle/end) to find word boundaries.

    Rests and lyric-less notes (e.g. tied continuation notes) are skipped
    without breaking an open word.

    Args:
        notes: notes as returned by Sinsy.getNotes().
        skip (callable, optional): ``skip(lyric) -> bool``; notes whose lyric
            it accepts (e.g. Japanese lyrics in a mixed-language score) are
            left out of the words. Such a note inside an open word raises
            WordGroupingError, since an English word cannot span it.
        errors (list, optional): if given, each WordGroupingError is appended
            here instead of raised, and the notes of the broken word are
            dropped, so every problem in the score can be collected at once.
    """
    words: List[Word] = []
    current: Optional[List[NoteFragment]] = None

    def fail(message, note_indices):
        error = WordGroupingError(message, note_indices)
        if errors is None:
            raise error
        errors.append(error)

    for note_index, note in enumerate(notes):
        if note.get("is_rest"):
            continue
        lyric = note.get("lyric", "")
        if not lyric:
            continue
        if skip is not None and skip(lyric):
            if current is not None:
                fail(
                    "'{0}' is not English, but it comes inside the English word "
                    "'{1}...', which was never closed with syllabic='end'. An English "
                    "word cannot span a Japanese note.".format(lyric, _text(current)),
                    [f.note_index for f in current] + [note_index],
                )
                current = None
            continue

        syllabic = note.get("syllabic", SYLLABIC_SINGLE)
        fragment = NoteFragment(note_index=note_index, lyric=lyric, syllabic=syllabic)

        if syllabic in (SYLLABIC_SINGLE, SYLLABIC_BEGIN) and current is not None:
            fail(
                "The word '{0}...' is never closed: its last syllable needs "
                "syllabic='end', but the next lyric '{1}' starts a new word "
                "(syllabic='{2}').".format(
                    _text(current), lyric, "single" if syllabic == SYLLABIC_SINGLE else "begin"
                ),
                [f.note_index for f in current] + [note_index],
            )
            current = None

        if syllabic == SYLLABIC_SINGLE:
            words.append(Word(text=lyric, fragments=[fragment]))
        elif syllabic == SYLLABIC_BEGIN:
            current = [fragment]
        elif syllabic in (SYLLABIC_MIDDLE, SYLLABIC_END):
            name = "middle" if syllabic == SYLLABIC_MIDDLE else "end"
            if current is None:
                fail(
                    "'{0}' continues a word (syllabic='{1}'), but no word was "
                    "started with syllabic='begin' before it.".format(lyric, name),
                    [note_index],
                )
                continue
            current.append(fragment)
            if syllabic == SYLLABIC_END:
                words.append(Word(text="".join(f.lyric for f in current), fragments=current))
                current = None
        else:
            fail("'{0}' has an unknown syllabic value {1}.".format(lyric, syllabic), [note_index])

    if current is not None:
        fail(
            "The score ends inside the word '{0}...'; its last syllable needs "
            "syllabic='end'.".format(_text(current)),
            [f.note_index for f in current],
        )

    return words
