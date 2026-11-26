import xml.etree.ElementTree as ET

from .report import _scan_score


def rename_lyrics(xml_path, notes, renames, out_path):
    """Write a copy of `xml_path` to `out_path` with the lyrics of the notes
    in `renames` (note index -> new lyric) replaced.

    `notes` is the output of Sinsy.getNotes() for `xml_path`. The score's
    lyric-bearing notes (those sinsy keeps) are matched to them in order; if
    the two sequences differ in length or text, nothing is written.

    Returns:
        bool: True if the copy was written.
    """
    root, _, score_notes = _scan_score(xml_path)
    lyric_notes = [n for n in score_notes if n.lyric and not n.dropped]
    indices = [i for i, n in enumerate(notes) if not n.get("is_rest") and n.get("lyric")]

    if len(lyric_notes) != len(indices):
        return False
    for note, index in zip(lyric_notes, indices):
        if note.lyric.strip() != notes[index]["lyric"].strip():
            return False

    for note, index in zip(lyric_notes, indices):
        if index in renames:
            texts = [t for lyric in note.element.findall("lyric") for t in lyric.findall("text")]
            texts[-1].text = renames[index]

    ET.ElementTree(root).write(out_path, encoding="utf-8", xml_declaration=True)
    return True
