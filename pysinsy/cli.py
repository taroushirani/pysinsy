"""Convert MusicXML files whose lyrics mix Japanese and English into HTS
full-context label files.

    musicxml2lab song.musicxml                  # writes song.lab
    musicxml2lab song.musicxml -o out.lab
    musicxml2lab song.musicxml -o -             # stdout
    musicxml2lab a.musicxml b.xml -o labels/    # one .lab per score
    musicxml2lab scores/ -o labels/             # every score in a directory

``python -m pysinsy`` runs the same command. Notes with Latin-letter lyrics
are English (word grouping + g2p_en, or the overrides file), every other note
is Japanese (sinsy's dictionary); see :func:`pysinsy.extract_fullcontext_mixed`.
"""
import argparse
import os
import sys

MUSICXML_EXTENSIONS = (".xml", ".musicxml")


def _collect_inputs(paths, recursive):
    """Expand directories into the MusicXML files they hold, keeping order."""
    inputs = []
    for path in paths:
        if os.path.isdir(path):
            found = []
            if recursive:
                for root, dirs, files in os.walk(path):
                    dirs.sort()
                    found += [os.path.join(root, f) for f in sorted(files)]
            else:
                found = [os.path.join(path, f) for f in sorted(os.listdir(path))]
            found = [
                f for f in found if os.path.isfile(f) and f.lower().endswith(MUSICXML_EXTENSIONS)
            ]
            if not found:
                raise FileNotFoundError("No MusicXML file (*.xml, *.musicxml) in {0}".format(path))
            inputs += [(f, os.path.relpath(f, path)) for f in found]
        elif os.path.isfile(path):
            inputs.append((path, os.path.basename(path)))
        else:
            raise FileNotFoundError("No such file or directory: {0}".format(path))
    return inputs


def _lab_name(name):
    return os.path.splitext(name)[0] + ".lab"


def _plan_outputs(inputs, output, many):
    """Pair each input with its output path (None means stdout)."""
    if output == "-":
        if many:
            raise ValueError("-o - (stdout) takes a single input score")
        return [(src, None) for src, _ in inputs]
    if output is None:
        return [(src, _lab_name(src)) for src, _ in inputs]
    if many or os.path.isdir(output) or output.endswith(os.sep):
        return [(src, os.path.join(output, _lab_name(rel))) for src, rel in inputs]
    return [(inputs[0][0], output)]


def _write_labels(labels, dst):
    text = "".join(line + "\n" for line in labels)
    if dst is None:
        sys.stdout.write(text)
        return
    parent = os.path.dirname(dst)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="musicxml2lab",
        description="Convert MusicXML files with Japanese, English or mixed Japanese/English "
        "lyrics into HTS full-context label files.",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        metavar="INPUT",
        help="MusicXML file(s), or directories holding *.xml / *.musicxml files",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        help="output .lab file, or directory when several scores are given (also when PATH "
        "is an existing directory or ends with '/'); '-' for stdout. "
        "Default: next to each input, with the extension .lab",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="search input directories recursively (the subdirectory layout is kept under -o)",
    )
    parser.add_argument(
        "--overrides",
        metavar="TSV",
        help="overrides file for English words (word<TAB>syl . syl ...), checked before g2p",
    )
    parser.add_argument(
        "--dic-dir",
        metavar="DIR",
        help="sinsy's Japanese dictionary directory (default: the bundled one)",
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="overwrite existing output files",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="print each English word's phonemes and every problem found, by measure, to stderr",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="print only errors"
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    for path, what in ((args.overrides, "overrides file"), (args.dic_dir, "dictionary directory")):
        if path is not None and not os.path.exists(path):
            parser.error("{0} not found: {1}".format(what, path))

    try:
        inputs = _collect_inputs(args.inputs, args.recursive)
        many = len(inputs) > 1 or any(os.path.isdir(p) for p in args.inputs)
        plan = _plan_outputs(inputs, args.output, many)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))

    if not args.force:
        existing = [dst for _, dst in plan if dst is not None and os.path.exists(dst)]
        if existing:
            parser.error(
                "output file(s) already exist, use --force to overwrite: " + ", ".join(existing)
            )

    from . import extract_fullcontext_mixed
    from .english import DictionaryConflictError, SyllableCountMismatchError, WordGroupingError

    score_errors = (WordGroupingError, SyllableCountMismatchError, DictionaryConflictError)
    failed = 0
    for src, dst in plan:
        try:
            labels = extract_fullcontext_mixed(
                src,
                overrides_path=args.overrides,
                japanese_dic_dir=args.dic_dir,
                verbose=args.verbose,
            )
            if not labels:
                raise RuntimeError("sinsy produced no labels (is it a valid MusicXML score?)")
            _write_labels(labels, dst)
        except ImportError as e:  # g2p_en missing: the same for every file
            print("error: {0}".format(e), file=sys.stderr)
            return 2
        except score_errors + (RuntimeError, OSError) as e:
            failed += 1
            print("error: {0}: {1}".format(src, e), file=sys.stderr)
            continue
        if not args.quiet and dst is not None:
            print("{0} -> {1} ({2} labels)".format(src, dst, len(labels)), file=sys.stderr)

    if failed and len(plan) > 1:
        print("{0} of {1} score(s) failed".format(failed, len(plan)), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
