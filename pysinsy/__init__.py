import pkg_resources

from .sinsy import Sinsy
from .version import __version__  # noqa

DEFAULT_DIC_DIR = pkg_resources.resource_filename(__name__, "_dic")

DEFAULT_HTS_VOICE = pkg_resources.resource_filename(
    __name__, "htsvoice/nitech_jp_song070_f001.htsvoice"
)

# Global instance of sinsy
_global_sinsy = None


def get_default_dic_dir():
    """Returns default dictionary directory

    Returns:
        str: dictionary path
    """
    return DEFAULT_DIC_DIR


def get_default_htsvoice():
    """Returns default hts voice

    Returns:
        str: hts voice path
    """
    return DEFAULT_HTS_VOICE


def _lazy_init():
    global _global_sinsy
    _global_sinsy = Sinsy()
    _global_sinsy.setLanguages("j", get_default_dic_dir())
    _global_sinsy.loadVoices(get_default_htsvoice())


def synthesize(musicxml_path: str):
    """Synthesize waveform given muxic XML file

    Args:
        str: music XML path

    Returns:
        tuple: tuple of wav array of type float64 and sampling frequency

    Raises:
        RuntimeError: if fail to synthesize
    """
    global _global_sinsy
    if _global_sinsy is None:
        _lazy_init()

    _global_sinsy.loadScoreFromMusicXML(musicxml_path)
    wav, sr = _global_sinsy.synthesize()
    _global_sinsy.clearScore()

    return wav, sr


def extract_fullcontext(xml: str) -> list:
    """Extract full-context labels from music XML file

    Args:
        xml (str): Path to musicxml file.

    Returns:
        list: list of full contexts
    """
    global _global_sinsy
    if _global_sinsy is None:
        _lazy_init()

    _global_sinsy.loadScoreFromMusicXML(xml)
    labels = _global_sinsy.createLabelData(False, 1, 1).getData()
    _global_sinsy.clearScore()
    return labels


def extract_fullcontext_english(
    xml_path: str, overrides_path: str = None, verbose: bool = False
) -> list:
    """Extract full-context labels from a music XML file with English lyrics

    This is a thin re-export of :func:`pysinsy.english.extract_fullcontext_english`,
    imported lazily so that the optional ``g2p_en`` dependency (see the
    ``english`` extra) is only required when this function is actually called.

    Args:
        xml_path (str): Path to musicxml file.
        overrides_path (str, optional): Path to a TSV file of manual
            word -> syllable-phoneme overrides.
        verbose (bool): print each word's phonemes and their source, and
            every problem found by measure, to stderr first.

    Returns:
        list: list of full contexts
    """
    from .english import extract_fullcontext_english as _impl

    return _impl(xml_path, overrides_path=overrides_path, verbose=verbose)


def extract_fullcontext_mixed(
    xml_path: str,
    overrides_path: str = None,
    japanese_dic_dir: str = None,
    verbose: bool = False,
) -> list:
    """Extract full-context labels from a music XML file whose lyrics mix
    Japanese and English note by note

    A thin re-export of :func:`pysinsy.english.extract_fullcontext_mixed`
    (lazy for the optional ``g2p_en`` dependency). Notes with Latin-letter
    lyrics are English, every other note is Japanese, and each syllable's
    label carries its own language.

    Args:
        xml_path (str): Path to musicxml file.
        overrides_path (str, optional): Path to a TSV file of manual
            word -> syllable-phoneme overrides.
        japanese_dic_dir (str, optional): sinsy's Japanese dictionary
            directory; defaults to the bundled one.
        verbose (bool): as in :func:`extract_fullcontext_english`.

    Returns:
        list: list of full contexts
    """
    from .english import extract_fullcontext_mixed as _impl

    return _impl(
        xml_path,
        overrides_path=overrides_path,
        japanese_dic_dir=japanese_dic_dir,
        verbose=verbose,
    )
