from pathlib import Path
import json
import subprocess
from typing import List


def _run(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _tail(text: str, n: int) -> str:
    return text[-n:] if len(text) > n else text


def _ffprobe(path: Path) -> dict:
    p = _run(["ffprobe", "-hide_banner", "-i", str(path), "-show_format", "-show_streams", "-of", "json"])
    if p.returncode != 0:
        err = (p.stderr or b"").decode(errors="replace").strip()
        raise RuntimeError(f"ffprobe 校验失败：{_tail(err, 2000)}")
    out = (p.stdout or b"").decode(errors="replace").strip()
    try:
        return json.loads(out) if out else {}
    except Exception:
        return {}


def _assert_audio_ok(path: Path, *, min_duration: float, min_size: int, label: str) -> None:
    size = path.stat().st_size if path.exists() else 0
    if size < min_size:
        raise RuntimeError(f"{label}异常（文件过小：{size} bytes）")
    obj = _ffprobe(path)
    streams = obj.get("streams") or []
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float((obj.get("format") or {}).get("duration") or 0.0)
    if not has_audio or duration <= min_duration:
        raise RuntimeError(f"{label}校验失败（duration={duration}）：{_tail(json.dumps(obj, ensure_ascii=False), 2000)}")


def _encode_wav_to_mp3(wav: Path, mp3: Path) -> None:
    errors: List[str] = []
    for encoder in ["libmp3lame", "mp3"]:
        if mp3.exists():
            mp3.unlink()
        p = _run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "warning",
                "-i",
                str(wav),
                "-c:a",
                encoder,
                "-b:a",
                "160k",
                str(mp3),
            ]
        )
        if p.returncode == 0 and mp3.exists():
            _assert_audio_ok(mp3, min_duration=0.2, min_size=10_000, label="音频产物")
            return
        err = (p.stderr or b"").decode(errors="replace").strip()
        code_hex = hex(p.returncode & 0xFFFFFFFF)
        errors.append(f"encoder={encoder}, code={p.returncode}/{code_hex}, detail={_tail(err, 2000)}")
    raise RuntimeError("ffmpeg 编码失败：" + " | ".join(errors))


def adjust_mp3_volume_inplace(mp3_path: Path, *, gain: float) -> None:
    gain = float(gain)
    if gain <= 0:
        raise ValueError(f"gain 必须 > 0：{gain}")
    if abs(gain - 1.0) < 1e-6:
        return
    if not mp3_path.exists():
        raise FileNotFoundError(str(mp3_path))

    tmp_wav = mp3_path.parent / f"{mp3_path.stem}._voltmp.wav"
    tmp_mp3 = mp3_path.parent / f"{mp3_path.stem}._voltmp.mp3"
    for p in (tmp_wav, tmp_mp3):
        if p.exists():
            p.unlink()

    p = _run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-i",
            str(mp3_path),
            "-filter:a",
            f"volume={gain}",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "1",
            str(tmp_wav),
        ]
    )
    if p.returncode != 0 or not tmp_wav.exists():
        err = (p.stderr or b"").decode(errors="replace").strip()
        code_hex = hex(p.returncode & 0xFFFFFFFF)
        raise RuntimeError(f"ffmpeg 音量调整生成 WAV 失败（code={p.returncode}/{code_hex}）。{_tail(err, 2000)}")

    _encode_wav_to_mp3(tmp_wav, tmp_mp3)

    tmp_mp3.replace(mp3_path)
    if tmp_wav.exists():
        tmp_wav.unlink()


def merge_segments_with_pause(segment_files: List[Path], pauses: List[int], output_mp3: Path) -> None:
    if len(segment_files) != len(pauses):
        raise ValueError(f"segment_files 与 pauses 长度不一致：{len(segment_files)} vs {len(pauses)}")
    if not segment_files:
        raise ValueError("没有可拼接的分段音频")

    output_mp3.parent.mkdir(parents=True, exist_ok=True)

    missing = [str(p) for p in segment_files if not Path(p).exists()]
    if missing:
        raise FileNotFoundError(f"以下分段音频不存在：{missing[:5]}" + (" ..." if len(missing) > 5 else ""))

    tmp_wav = output_mp3.parent / "_merge_tmp.wav"
    tmp_mp3 = output_mp3.parent / "_merge_tmp.mp3"
    for p in [tmp_wav, tmp_mp3]:
        if p.exists():
            p.unlink()

    args: List[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning"]
    filters: List[str] = []
    concat_inputs: List[str] = []
    target_sr = 44100

    input_index = 0
    for idx, (seg_file, pause_sec) in enumerate(zip(segment_files, pauses)):
        args += ["-i", str(seg_file)]
        filters.append(f"[{input_index}:a]aresample={target_sr},aformat=channel_layouts=mono[a{idx}]")
        concat_inputs.append(f"[a{idx}]")
        input_index += 1

        silence = max(0.0, float(pause_sec))
        if silence > 0:
            args += ["-f", "lavfi", "-t", str(silence), "-i", f"anullsrc=r={target_sr}:cl=mono"]
            filters.append(f"[{input_index}:a]aresample={target_sr},aformat=channel_layouts=mono[s{idx}]")
            concat_inputs.append(f"[s{idx}]")
            input_index += 1

    filters.append(f"{''.join(concat_inputs)}concat=n={len(concat_inputs)}:v=0:a=1[outa]")
    filter_complex = ";".join(filters)
    base_args = args + ["-filter_complex", filter_complex, "-map", "[outa]"]

    wav_cmd = base_args + ["-c:a", "pcm_s16le", "-ar", str(target_sr), "-ac", "1", str(tmp_wav)]
    p = _run(wav_cmd)
    if p.returncode != 0 or not tmp_wav.exists():
        err = (p.stderr or b"").decode(errors="replace").strip()
        code_hex = hex(p.returncode & 0xFFFFFFFF)
        raise RuntimeError(f"ffmpeg 生成 WAV 失败（code={p.returncode}/{code_hex}）。{_tail(err, 4000)}")

    _encode_wav_to_mp3(tmp_wav, tmp_mp3)
    _assert_audio_ok(tmp_mp3, min_duration=0.5, min_size=10_000, label="拼接产物")

    tmp_mp3.replace(output_mp3)
    if tmp_wav.exists():
        tmp_wav.unlink()
