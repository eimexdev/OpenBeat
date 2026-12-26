from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from openbeat.analysis import AudioInputError, load_or_analyze, write_lua_analysis
from openbeat.artifacts import render_click_track


def _analyzer(args):
    if args.engine != "neural" and args.model:
        raise AudioInputError("--model requires --engine neural.")
    if args.engine == "classic" and args.device != "auto":
        raise AudioInputError("--device requires --engine pulse or neural.")
    if args.output:
        target = Path(args.output).expanduser()
        for value in [args.audio, *(getattr(args, "also", None) or []), args.model]:
            if value:
                source = Path(value).expanduser()
                if source.resolve() == target.resolve() or (
                    source.exists() and target.exists() and source.samefile(target)
                ):
                    raise AudioInputError(
                        "Output must be different from the source files and model."
                    )
    if args.engine == "classic":
        return load_or_analyze
    from openbeat.engines import Detector

    return Detector(args.engine, args.model, device=args.device).analyze


def analyze_command(args: argparse.Namespace) -> int:
    if args.also and args.format != "json":
        raise AudioInputError("Multiple files require JSON output.")
    if args.format == "lua" and not args.output:
        raise AudioInputError("--output is required for --format lua")
    analyze = _analyzer(args)
    analysis = analyze(args.audio)
    if args.format == "json":
        result = asdict(analysis)
        if args.also:
            result = [result, *(asdict(analyze(path)) for path in args.also)]
        payload = json.dumps(result, indent=2)
        if args.output:
            Path(args.output).expanduser().write_text(payload + "\n", encoding="utf-8")
        else:
            print(payload)
        return 0

    write_lua_analysis(analysis, str(Path(args.output).expanduser()))
    return 0


def click_track_command(args: argparse.Namespace) -> int:
    analysis = _analyzer(args)(args.audio)
    beats = analysis.raw_beats if args.mode == "raw" else analysis.quantized_beats
    output = render_click_track(args.output, beats, analysis.duration_seconds)
    print(
        json.dumps(
            {
                "output_path": output,
                "tempo_bpm": analysis.tempo_bpm,
                "mode": args.mode,
            }
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openbeat")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Analyze an audio file for beats.")
    analyze.add_argument("--audio", required=True, help="Audio file to analyze.")
    analyze.add_argument("--format", choices=["json", "lua"], default="json")
    analyze.add_argument("--output", help="Optional output path.")
    analyze.add_argument(
        "--also",
        action="append",
        metavar="FILE",
        help="Analyze another file in the same process. Repeatable. Returns a JSON array.",
    )
    analyze.set_defaults(func=analyze_command)

    click_track = subparsers.add_parser(
        "click-track", help="Render a click track wav file."
    )
    click_track.add_argument("--audio", required=True, help="Audio file to analyze.")
    click_track.add_argument(
        "--mode", choices=["quantized", "raw"], default="quantized"
    )
    click_track.add_argument(
        "--output", required=True, help="Where to write the wav file."
    )
    click_track.set_defaults(func=click_track_command)

    for command in (analyze, click_track):
        command.add_argument(
            "--engine",
            choices=["pulse", "classic", "neural"],
            default="pulse",
            help="Beat detector (default: pulse). Use classic for the previous Librosa behavior.",
        )
        command.add_argument(
            "--model", help="Trusted local OpenBeat ONNX export for neural analysis."
        )
        command.add_argument(
            "--device",
            choices=["auto", "cpu", "cuda", "metal"],
            default="auto",
            help="Pulse supports CPU, CUDA and Metal. Auto uses CPU for Pulse and tries CUDA for neural.",
        )
    return parser


def expand_args_file(argv: list[str]) -> list[str]:
    """Replace a leading ``--args-file PATH`` with the arguments listed in that UTF-8 JSON file.

    The Resolve scripts use it on Windows, where command lines pass through the ANSI code page.
    """
    if len(argv) < 2 or argv[0] != "--args-file":
        return argv
    listed = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    if not isinstance(listed, list) or not all(
        isinstance(item, str) for item in listed
    ):
        raise SystemExit(f"{argv[1]} must contain a JSON list of strings")
    return listed + argv[2:]


def main() -> int:
    parser = build_parser()
    args = parser.parse_args(expand_args_file(sys.argv[1:]))
    try:
        return args.func(args)
    except AudioInputError as exc:
        # Expected problems with the user's file: message only. Other errors keep their traceback.
        print(f"OpenBeat error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
