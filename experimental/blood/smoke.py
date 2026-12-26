"""Black-box CLI and Resolve contract checks. Only the test driver needs Python."""

import json
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

BINARY = Path(__file__).with_name("openbeat-blood").resolve()


def invoke(*args, ok=True, native=True):
    # Native WAV tests also prove we cannot fall back to FFmpeg or Python on PATH.
    env = dict(os.environ, PATH="/nonexistent") if native else None
    result = subprocess.run(
        [BINARY, *args], check=False, env=env, capture_output=True, text=True
    )
    if ok:
        assert result.returncode == 0, (args, result.stderr)
    else:
        assert result.returncode == 1 and "OpenBeat error" in result.stderr, result
        assert not result.stdout
    return result.stdout


def pulses(path, rate, seconds, silent=False):
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, rate, 0, "NONE", ""))
        block = bytearray(4 * rate)
        if not silent:
            for i in (rate // 4, rate * 3 // 4):
                block[i * 4 : i * 4 + 4] = b"\0\x40\0\x40"
        for _ in range(seconds):
            out.writeframesraw(block)


def verify(tmp):
    song = tmp / 'a"é\\\n1 $(false).wav'
    for rate in (22050, 44100, 48000):
        pulses(song, rate, 46)
        data = json.loads(invoke("analyze", "--audio", song, "--device", "cpu"))
        assert data["audio_path"] == str(song)
        assert data["duration_seconds"] == 46
        assert data["sample_rate"] == 22050
        assert abs(data["tempo_bpm"] - 120) < 0.01
        for key in ("raw_beats", "quantized_beats"):
            assert len(data[key]) == 92
            for i, t in enumerate(data[key]):
                assert abs(t - 0.25 - i / 2) < 0.002, (rate, i, t)

    args = tmp / "args.json"
    args.write_text(json.dumps(["analyze", "--audio", str(song)]))
    result = tmp / "out.lua"
    invoke("--args-file", args, "--format", "lua", "--output", result)
    lua = shutil.which("lua5.1") or shutil.which("lua")
    if lua:
        source = BINARY.parents[2] / "resolve/Fusion/Modules/OpenBeat"
        modules = tmp / "OpenBeat"
        shutil.copytree(source, modules, ignore=shutil.ignore_patterns("*.local.lua"))
        (modules / "OpenBeatConfig.local.lua").write_text(
            'return {python_bin=os.getenv("BINARY")}\n'
        )
        media = tmp / "Réel 'cut'.wav"
        os.link(song, media)
        subprocess.run(
            [
                lua,
                BINARY.with_name("resolve.lua"),
                modules / "OpenBeatCommon.lua",
                media,
            ],
            check=True,
            env=dict(os.environ, HOME=str(tmp), BINARY=str(BINARY)),
        )
        subprocess.run(
            [
                lua,
                "-e",
                """
            local a = dofile(os.getenv("RESULT"))
            assert(a.audio_path == os.getenv("SONG"))
            assert(#a.raw_beats == 92 and #a.quantized_beats == 92)
            assert(math.abs(a.tempo_bpm - 120) < 0.01)
        """,
            ],
            check=True,
            env=dict(os.environ, RESULT=str(result), SONG=str(song)),
        )
    else:
        assert result.read_text().startswith("return {")
    batch = json.loads(invoke("analyze", "--audio", song, "--also", song))
    assert batch == [data, data]
    for mode in ("raw", "quantized"):
        path = tmp / "clicks" / (mode + ".wav")
        summary = json.loads(
            invoke("click-track", "--audio", song, "--mode", mode, "--output", path)
        )
        assert summary["mode"] == mode and summary["output_path"] == str(path)
        with wave.open(str(path)) as wav:
            assert wav.getparams()[:4] == (2, 2, 48000, 47 * 48000)
            assert not any(wav.readframes(10000))
            assert any(wav.readframes(4000))

    original = song.read_bytes()
    alias = tmp / "alias"
    os.link(song, alias)
    symlink = tmp / "symlink"
    symlink.symlink_to(song)
    for output in (song, symlink, alias):
        invoke("analyze", "--audio", song, "--output", output, ok=False)
        invoke("click-track", "--audio", song, "--output", output, ok=False)
    assert song.read_bytes() == original
    for option in (
        ("--engine", "classic"),
        ("--engine", "neural"),
        ("--device", "cuda"),
        ("--device", "metal"),
        ("--format", "lua"),
        ("--also",),
    ):
        invoke("analyze", "--audio", song, *option, ok=False)
    for malformed in ('["analyze", 2]', '["analyze","--audio","a\\u0000b"]', "{}"):
        args.write_text(malformed)
        invoke("--args-file", args, ok=False)
    quiet = tmp / "quiet.wav"
    pulses(quiet, 22050, 3, silent=True)
    result.write_text("preserve")
    invoke("analyze", "--audio", song, "--also", quiet, "--output", result, ok=False)
    assert result.read_text() == "preserve"
    if shutil.which("ffmpeg"):
        flac = tmp / "café & test.flac"
        subprocess.run(["ffmpeg", "-v", "error", "-i", song, flac], check=True)
        assert (
            len(
                json.loads(invoke("analyze", "--audio", flac, native=False))[
                    "raw_beats"
                ]
            )
            == 92
        )
        invoke("analyze", "--audio", flac, ok=False)
        invoke("analyze", "--audio", args, native=False, ok=False)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(folder).resolve())
    print("OpenBeat CLI smoke tests passed")
