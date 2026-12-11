import os
import shutil

import pytest

pytest.importorskip("g2p_en")

import pysinsy
from pysinsy.cli import main

HERE = os.path.dirname(__file__)
MIXED = os.path.join(HERE, "song_mixed_lyrics.xml")
ENGLISH = os.path.join(HERE, "song_english_lyrics.xml")
JAPANESE = os.path.join(HERE, "song070_f00001_063.xml")


def _read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def test_single_file_matches_api(tmp_path):
    out = tmp_path / "out.lab"
    assert main([MIXED, "-o", str(out), "-q"]) == 0
    assert _read_lines(out) == pysinsy.extract_fullcontext_mixed(MIXED)


def test_default_output_is_next_to_input(tmp_path):
    src = tmp_path / "song.musicxml"
    shutil.copy(MIXED, src)
    assert main([str(src), "-q"]) == 0
    assert (tmp_path / "song.lab").exists()


def test_stdout(capsys):
    assert main([MIXED, "-o", "-"]) == 0
    assert capsys.readouterr().out.splitlines() == pysinsy.extract_fullcontext_mixed(MIXED)


def test_directory_to_directory(tmp_path):
    src = tmp_path / "scores"
    (src / "sub").mkdir(parents=True)
    shutil.copy(MIXED, src / "mixed.xml")
    shutil.copy(JAPANESE, src / "sub" / "ja.musicxml")
    (src / "notes.txt").write_text("not a score")
    out = tmp_path / "labels"

    assert main([str(src), "-o", str(out), "-q"]) == 0
    assert sorted(os.listdir(out)) == ["mixed.lab"]

    assert main([str(src), "-o", str(out), "-q", "-r", "-f"]) == 0
    assert _read_lines(out / "sub" / "ja.lab") == pysinsy.extract_fullcontext(JAPANESE)


def test_refuses_to_overwrite_without_force(tmp_path):
    out = tmp_path / "out.lab"
    out.write_text("keep")
    with pytest.raises(SystemExit):
        main([MIXED, "-o", str(out)])
    assert out.read_text() == "keep"
    assert main([MIXED, "-o", str(out), "-f", "-q"]) == 0
    assert out.read_text() != "keep"


def test_stdout_rejects_several_inputs():
    with pytest.raises(SystemExit):
        main([MIXED, ENGLISH, "-o", "-"])


def test_failed_score_is_reported_and_others_still_written(tmp_path, capsys):
    with open(ENGLISH, encoding="utf-8") as f:
        xml = f.read().replace("<text>ti</text>", "<text>ち</text>", 1)
    bad = tmp_path / "bad.xml"
    bad.write_text(xml, encoding="utf-8")
    out = tmp_path / "labels"

    assert main([str(bad), MIXED, "-o", str(out), "-q"]) == 1
    assert (out / "song_mixed_lyrics.lab").exists()
    assert not (out / "bad.lab").exists()
    err = capsys.readouterr().err
    assert "bad.xml" in err and "1 of 2 score(s) failed" in err
