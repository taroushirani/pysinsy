class WordGroupingError(ValueError):
    """Raised when a MusicXML syllabic (begin/middle/end) sequence is malformed."""

    def __init__(self, message, note_indices=None):
        self.note_indices = list(note_indices or [])
        super().__init__(message)


class SyllableCountMismatchError(ValueError):
    """Raised when the number of syllables a word spans in the score doesn't
    match the number of vowel nuclei found in its G2P phoneme sequence."""

    def __init__(self, word, expected, phonemes, nucleus_count, note_indices, source="g2p"):
        self.word = word
        self.expected = expected
        self.phonemes = phonemes
        self.nucleus_count = nucleus_count
        self.note_indices = note_indices
        self.source = source
        if source == "override":
            reading = "its override entry has {0} syllable(s) ({1})".format(
                nucleus_count, " ".join(phonemes)
            )
        elif phonemes:
            reading = "g2p reads it as {0}, with {1} vowel(s)".format(" ".join(phonemes), nucleus_count)
        else:
            reading = "g2p gives no phonemes for it"
        super().__init__(
            "The word '{word}' is sung on {expected} note(s), but {reading}. Add an "
            "override line that splits it into {expected} syllable(s) (separated by "
            "' . '), or fix the score's notes / syllabic.".format(
                word=word, expected=expected, reading=reading
            )
        )


class DictionaryConflictError(ValueError):
    """Raised when the same literal lyric fragment text requires different
    phonemes in different words within the same song (PhonemeTable lookup has
    no per-note context and cannot disambiguate this)."""

    def __init__(self, fragment, phonemes_a, phonemes_b, word_a, word_b):
        self.fragment = fragment
        self.phonemes_a = phonemes_a
        self.phonemes_b = phonemes_b
        self.word_a = word_a
        self.word_b = word_b
        super().__init__(
            "Fragment '{fragment}' requires different phonemes in different words: "
            "{phonemes_a} (from '{word_a}') vs {phonemes_b} (from '{word_b}'). "
            "The score's notes could not be matched to rename these fragments "
            "apart automatically; change one of the spellings (e.g. its case).".format(
                fragment=fragment,
                phonemes_a=phonemes_a,
                word_a=word_a,
                phonemes_b=phonemes_b,
                word_b=word_b,
            )
        )
