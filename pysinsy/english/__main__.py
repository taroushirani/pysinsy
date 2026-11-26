"""Check an English-lyric MusicXML file before converting it.

    python -m pysinsy.english song.musicxml [--overrides my.tsv] [--mixed]

Prints each English word's syllable phonemes and where they came from
(override / default / g2p), then every problem found, by measure. Exits with
status 1 if the conversion would fail.
"""
import argparse
import sys

from .report import check_score, format_report, to_overrides_tsv


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m pysinsy.english",
        description="Check an English-lyric MusicXML file before converting it.",
    )
    parser.add_argument("xml_path", help="MusicXML file")
    parser.add_argument("--overrides", help="overrides TSV file (word<TAB>syl . syl ...)")
    parser.add_argument("--mixed", action="store_true", help="mixed Japanese/English score")
    parser.add_argument("--problems-only", action="store_true", help="print the problems only")
    parser.add_argument(
        "--overrides-template",
        metavar="PATH",
        help="write the g2p reading of every word as override lines to PATH ('-' for stdout), "
        "to copy into an overrides file and edit",
    )
    args = parser.parse_args(argv)

    report = check_score(args.xml_path, overrides_path=args.overrides, mixed=args.mixed)
    print(format_report(report, words=not args.problems_only))
    if args.overrides_template:
        tsv = to_overrides_tsv(report)
        if args.overrides_template == "-":
            sys.stdout.write(tsv)
        else:
            with open(args.overrides_template, "w", encoding="utf-8") as f:
                f.write(tsv)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
