import xml.etree.ElementTree as ET


def _lyric_text_elements(root):
    """The <text> element sinsy takes each note's lyric from, for every
    <note> that has a non-empty lyric, in document order.

    sinsy reads every <note> of every <part> in order and keeps the last
    <text> found under the note's <lyric> elements.
    """
    elements = []
    for note in root.iter("note"):
        texts = [t for lyric in note.findall("lyric") for t in lyric.findall("text")]
        if texts and texts[-1].text:
            elements.append(texts[-1])
    return elements


def rename_lyrics(xml_path, notes, renames, out_path):
    """Write a copy of `xml_path` to `out_path` with the lyrics of the notes
    in `renames` (note index -> new lyric) replaced.

    `notes` is the output of Sinsy.getNotes() for `xml_path`. The score's
    lyric-bearing notes are matched to them in order; if the two sequences
    differ in length or text, nothing is written.

    Returns:
        bool: True if the copy was written.
    """
    tree = ET.parse(xml_path)
    elements = _lyric_text_elements(tree.getroot())
    indices = [i for i, n in enumerate(notes) if not n.get("is_rest") and n.get("lyric")]

    if len(elements) != len(indices):
        return False
    for element, index in zip(elements, indices):
        if element.text.strip() != notes[index]["lyric"].strip():
            return False

    for element, index in zip(elements, indices):
        if index in renames:
            element.text = renames[index]

    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    return True
