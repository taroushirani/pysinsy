"""Inspect an English (or mixed Japanese/English) score before converting it:
each word's syllable phonemes and where they came from, and every problem
found, located by measure number."""
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Optional

from .errors import SyllableCountMismatchError, WordGroupingError
from .g2p import word_to_phonemes
from .overrides import _DEFAULT_OVERRIDES_PATH, _parse_tsv
from .syllabify import split_into_syllables
from .wordgrouping import group_notes_into_words

_FULLWIDTH_LETTERS = re.compile("[Ａ-Ｚａ-ｚ]")
_CURLY_QUOTES = re.compile("[‘’‛ʼ]")


@dataclass
class WordReport:
    """One English word of the score."""

    text: str
    fragments: List[str]  # the lyric of each note
    measures: List[str]  # the measure of each note ("?" if unknown)
    source: str  # "override" (overrides_path), "default" (bundled) or "g2p"
    syllables: Optional[List[List[str]]] = None  # one phoneme list per note
    g2p: Optional[List[str]] = None  # g2p_en's flat output, when source == "g2p"
    error: Optional[str] = None


@dataclass
class Issue:
    level: str  # "error" (conversion fails) or "warning" (labels go wrong silently)
    measures: List[str]  # where in the score; empty if it concerns the whole score
    message: str

    @property
    def where(self):
        if not self.measures:
            return ""
        return ("measure " if len(self.measures) == 1 else "measures ") + ", ".join(self.measures)


@dataclass
class ScoreReport:
    words: List[WordReport] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)

    @property
    def ok(self):
        return not any(i.level == "error" for i in self.issues)


@dataclass
class _ScoreNote:
    element: ET.Element
    part: str
    measure: str
    lyric: Optional[str]  # the lyric sinsy reads (last <text>), if any
    dropped: bool = False  # sinsy discards it: the measure is already full


_BASE_DIVISIONS = 960  # sinsy's ticks per quarter note


def _scan_score(xml_path):
    """Every <note> of every part, in document order (the order sinsy reads).

    sinsy knows nothing of voices, <backup> or <forward>: it lays the notes
    of a measure end to end and drops those that start once the time
    signature's length is used up (XmlReader MeasureScore::adjustDuration).
    Such notes are marked ``dropped``.
    """
    root = ET.parse(xml_path).getroot()
    notes = []
    parts = root.findall("part")
    divisions, beats, beat_type = 1, 4, 4
    for part in parts:
        for measure in part.findall("measure"):
            number = measure.get("number", "?")
            measure_notes = []
            for child in measure:
                if child.tag == "attributes":
                    divisions = int(child.findtext("divisions") or divisions)
                    beats = int(child.findtext("time/beats") or beats)
                    beat_type = int(child.findtext("time/beat-type") or beat_type)
                elif child.tag == "note":
                    texts = [t for lyric in child.findall("lyric") for t in lyric.findall("text")]
                    lyric = texts[-1].text if texts and texts[-1].text else None
                    ticks = int(child.findtext("duration") or 0) * _BASE_DIVISIONS // divisions
                    measure_notes.append((_ScoreNote(child, part.get("id", "?"), number, lyric), ticks))
            length = beats * 4 * _BASE_DIVISIONS // beat_type
            total = 0
            for note, ticks in measure_notes:
                note.dropped = ticks == 0 or total >= length
                if not note.dropped:
                    total += ticks
                notes.append(note)
    return root, parts, notes


class _Locator:
    """Maps Sinsy.getNotes() indices to measure numbers by matching the
    lyric-bearing notes of the score and of sinsy in order."""

    def __init__(self, score_notes, sinsy_notes, multi_part):
        self._measures = {}
        lyric_notes = [n for n in score_notes if n.lyric and not n.dropped]
        indices = [i for i, n in enumerate(sinsy_notes) if not n.get("is_rest") and n.get("lyric")]
        if len(lyric_notes) != len(indices):
            return
        for note, index in zip(lyric_notes, indices):
            if note.lyric.strip() != sinsy_notes[index]["lyric"].strip():
                self._measures = {}
                return
            self._measures[index] = (
                "{0}:{1}".format(note.part, note.measure) if multi_part else note.measure
            )

    def measure(self, note_index):
        return self._measures.get(note_index, "?")

    def measures(self, note_indices):
        """The distinct known measures of `note_indices`, in order."""
        measures = []
        for i in note_indices:
            m = self._measures.get(i)
            if m is not None and m not in measures:
                measures.append(m)
        return measures


def _lint(root, parts, score_notes, multi_part):
    """Problems that do not raise but make the labels silently wrong."""
    from . import is_english_lyric

    issues = []

    def at(note):
        return "{0}:{1}".format(note.part, note.measure) if multi_part else note.measure

    if len(parts) > 1:
        issues.append(Issue(
            "warning", [],
            "The score has {0} parts; sinsy joins the notes of every part in order. "
            "Export the vocal part only.".format(len(parts)),
        ))
    if root.find(".//sound[@tempo]") is None:
        issues.append(Issue("warning", [], "No tempo (<sound tempo>); the score is read as 100 bpm."))

    # sinsy's tie state (LabelMaker::addNote): a note continues the previous
    # one while a tie is open and the pitch is the same. <tie type="stop">
    # closes the tie, "start" opens it, and a note with neither leaves it as is.
    in_tie, previous_pitch = False, None
    for note in score_notes:
        e = note.element
        if e.find("grace") is not None:
            issues.append(Issue("warning", [at(note)], "Grace note; sinsy ignores it."))
            continue
        voice = (e.findtext("voice") or "1").strip()
        if note.dropped:
            if voice == "1" and e.find("rest") is None:
                issues.append(Issue(
                    "warning", [at(note)],
                    "Note{0} does not fit in the measure (the notes are longer than the time "
                    "signature); sinsy drops it.".format(" '{0}'".format(note.lyric) if note.lyric else ""),
                ))
            continue
        if e.find("rest") is not None:
            in_tie, previous_pitch = False, None
            continue
        if voice != "1":
            issues.append(Issue(
                "warning", [at(note)],
                "Note in voice {0}; sinsy ignores voices and sings it after voice 1, since "
                "voice 1 does not fill the measure. Delete it before exporting.".format(voice),
            ))
            continue
        if e.find("chord") is not None:
            issues.append(Issue(
                "warning", [at(note)],
                "Chord note; sinsy sings it as an extra note 'xx' after the chord. Write one note at a time.",
            ))
            continue
        tie_types = {t.get("type") for t in e.findall("tie")}
        pitch = tuple(e.findtext("pitch/" + tag, "").strip() for tag in ("step", "alter", "octave"))
        continues_tie = in_tie and pitch == previous_pitch
        in_tie = continues_tie
        if "stop" in tie_types:
            in_tie = False
        if "start" in tie_types:
            in_tie = True
        previous_pitch = pitch
        if note.lyric is None:
            if not continues_tie:
                issues.append(Issue(
                    "warning", [at(note)],
                    "Note without a lyric; it becomes the phoneme 'xx'. For a melisma, tie it "
                    "(same pitch) or split the word and repeat the vowel with an override.",
                ))
            continue
        numbers = [l.get("number", "1") for l in e.findall("lyric") if l.find("text") is not None]
        if len(numbers) > 1 or numbers[0] != "1":
            issues.append(Issue(
                "warning", [at(note)],
                "Lyric '{0}' is verse {1}; sinsy uses a note's last lyric, not verse 1. "
                "Keep verse 1 only.".format(note.lyric, numbers[-1]),
            ))
        if _CURLY_QUOTES.search(note.lyric) and is_english_lyric(note.lyric):
            issues.append(Issue(
                "warning", [at(note)],
                "Lyric '{0}' has a curly apostrophe; g2p may misread it. Use a straight ' .".format(note.lyric),
            ))
        if _FULLWIDTH_LETTERS.search(note.lyric):
            issues.append(Issue(
                "warning", [at(note)],
                "Lyric '{0}' has full-width letters; type half-width letters.".format(note.lyric),
            ))
        if len(note.lyric.split()) != 1:
            issues.append(Issue(
                "error", [at(note)],
                "Lyric '{0}' contains a space; write one syllable per note.".format(note.lyric),
            ))
    return issues


def locate(xml_path, sinsy_notes, note_indices):
    """Where `note_indices` (Sinsy.getNotes() indices) are in the score, as
    ``"measure 3"`` / ``"measures 3, 4"``, or "" if they can't be matched."""
    _, parts, score_notes = _scan_score(xml_path)
    measures = _Locator(score_notes, sinsy_notes, len(parts) > 1).measures(note_indices)
    return Issue("error", measures, "").where


def check_score(xml_path, overrides_path=None, mixed=False):
    """Inspect a score without converting it.

    Args:
        xml_path (str): Path to a MusicXML file.
        overrides_path (str, optional): as in
            :func:`pysinsy.extract_fullcontext_english`.
        mixed (bool): treat the score as mixed Japanese/English
            (:func:`pysinsy.extract_fullcontext_mixed`).

    Returns:
        ScoreReport: every English word with its syllable phonemes and their
        source, and every problem found. ``report.ok`` is False if the
        conversion would raise.
    """
    from ..sinsy import Sinsy

    sinsy = Sinsy()
    if not sinsy.loadScoreFromMusicXML(xml_path):
        raise RuntimeError("Failed to load {0}".format(xml_path))
    sinsy_notes = sinsy.getNotes()
    sinsy.clearScore()

    root, parts, score_notes = _scan_score(xml_path)
    multi_part = len(parts) > 1
    locator = _Locator(score_notes, sinsy_notes, multi_part)
    report = ScoreReport(issues=_lint(root, parts, score_notes, multi_part))

    skip = None
    if mixed:
        from . import is_english_lyric

        skip = lambda lyric: not is_english_lyric(lyric)  # noqa: E731
    grouping_errors = []
    words = group_notes_into_words(sinsy_notes, skip=skip, errors=grouping_errors)
    for e in grouping_errors:
        report.issues.append(Issue("error", locator.measures(e.note_indices), str(e)))

    defaults = _parse_tsv(_DEFAULT_OVERRIDES_PATH)
    user = _parse_tsv(overrides_path) if overrides_path else {}

    for word in words:
        k = len(word.fragments)
        note_indices = [f.note_index for f in word.fragments]
        key = word.text.lower()
        error = None
        info = WordReport(
            text=word.text,
            fragments=[f.lyric for f in word.fragments],
            measures=[locator.measure(i) for i in note_indices],
            source="override" if key in user else "default" if key in defaults else "g2p",
        )
        if info.source == "g2p":
            info.g2p = word_to_phonemes(word.text)
            phonemes = info.g2p
            try:
                info.syllables = split_into_syllables(phonemes, k, word.text, note_indices)
            except SyllableCountMismatchError as e:
                error = e
        else:
            syllables = (user if info.source == "override" else defaults)[key]
            if len(syllables) == k:
                info.syllables = syllables
            else:
                error = SyllableCountMismatchError(
                    word.text, k, [p for syl in syllables for p in syl], len(syllables),
                    note_indices, source="override",
                )
        if info.syllables is None:
            info.error = str(error)
            report.issues.append(Issue("error", locator.measures(note_indices), info.error))
        report.words.append(info)

    def order(issue):  # whole-score issues first, then by measure
        if not issue.measures:
            return (0, 0)
        number = re.match(r"\d*", issue.measures[0].split(":")[-1]).group()
        return (1, int(number)) if number else (2, 0)

    report.issues.sort(key=order)
    return report


def _width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def format_report(report, words=True):
    """Human-readable report: a table of words (optional), then the issues."""
    lines = []
    if words:
        rows = []
        for w in report.words:
            measures = []
            for m in w.measures:
                if m not in measures:
                    measures.append(m)
            reading = " . ".join(" ".join(s) for s in w.syllables) if w.syllables else "ERROR (see below)"
            rows.append(("-".join(measures), "-".join(w.fragments), w.source, reading))
        if rows:
            header = ("measure", "word", "source", "syllables")
            widths = [max(_width(r[i]) for r in rows + [header]) for i in range(3)]
            for r in [header] + rows:
                cells = [c + " " * (w - _width(c)) for c, w in zip(r, widths)]
                lines.append("  ".join(cells + [r[3]]))
            lines.append("")
    n_err = sum(i.level == "error" for i in report.issues)
    n_warn = len(report.issues) - n_err
    for i in report.issues:
        lines.append("{0:<7} {1}{2}".format(i.level.upper(), i.where + ": " if i.where else "", i.message))
    lines.append("{0} error(s), {1} warning(s)".format(n_err, n_warn))
    return "\n".join(lines)


def to_overrides_tsv(report, only_g2p=True):
    """Override-file lines for the score's words, to copy into an overrides
    file and edit. A word whose reading fails is written commented out with
    its g2p phonemes."""
    lines, seen = [], set()
    for w in report.words:
        key = w.text.lower()
        if key in seen or (only_g2p and w.source != "g2p"):
            continue
        seen.add(key)
        if w.syllables:
            lines.append("{0}\t{1}".format(key, " . ".join(" ".join(s) for s in w.syllables)))
        else:
            lines.append("# {0}\t{1}\t# needs {2} syllable(s)".format(key, " ".join(w.g2p or []), len(w.fragments)))
    return "\n".join(lines) + ("\n" if lines else "")
