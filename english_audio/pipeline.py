import json
import hashlib
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .audio import adjust_mp3_volume_inplace, merge_segments_with_pause
from .cleaner import clean_with_seed
from .models import AppConfig, Segment
from .reader import read_file_text, safe_stem
from .tts import synthesize_one_segment


def _contains_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _normalize_text(text: str) -> str:
    t = (text or "").strip()
    t = t.lstrip("#").strip()
    t = t.replace("\\.", ".").replace("\\(", "(").replace("\\)", ")")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _is_section_heading_text(text: str) -> bool:
    t = _normalize_text(text)
    return bool(t and re.match(r"^[IVX]+\.\s*听", t))


def _heading_to_chinese(text: str) -> str:
    t = _normalize_text(text)
    m = re.match(r"^([IVX]+)\.\s*(.*)$", t)
    if not m:
        return t
    roman = m.group(1)
    rest = m.group(2).strip()
    mapping = {
        "I": "第一题",
        "II": "第二题",
        "III": "第三题",
        "IV": "第四题",
        "V": "第五题",
        "VI": "第六题",
        "VII": "第七题",
        "VIII": "第八题",
        "IX": "第九题",
        "X": "第十题",
    }
    prefix = mapping.get(roman, "第一题")
    return f"{prefix} {rest}".strip()


def _extract_number(text: str) -> Tuple[Optional[int], str]:
    t = _normalize_text(text)
    m = re.match(r"^(\d+)[\.\)]\s*(.*)$", t)
    if not m:
        return None, t
    return int(m.group(1)), m.group(2).strip()


def _number_to_words(n: int) -> str:
    if n <= 0:
        return str(n)

    ones = [
        "zero",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
    ]
    teens = [
        "ten",
        "eleven",
        "twelve",
        "thirteen",
        "fourteen",
        "fifteen",
        "sixteen",
        "seventeen",
        "eighteen",
        "nineteen",
    ]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]

    if n < 10:
        return ones[n]
    if n < 20:
        return teens[n - 10]
    if n < 100:
        t = tens[n // 10]
        u = n % 10
        return f"{t} {ones[u]}".strip() if u else t
    if n < 1000:
        h = n // 100
        r = n % 100
        tail = _number_to_words(r) if r else ""
        return f"{ones[h]} hundred {tail}".strip()
    return str(n)


def _format_for_playback(segments: List[Segment]) -> List[Segment]:
    out: List[Segment] = []
    current_section: str = ""
    word_index = 0
    question_index = 0
    dialogue_index = 0

    i = 0
    while i < len(segments):
        seg = segments[i]
        if _is_section_heading_text(seg.text):
            current_section = _normalize_text(seg.text)
            word_index = 0
            question_index = 0
            dialogue_index = 0
            out.append(Segment(text=_heading_to_chinese(seg.text), kind="sentence", pause_seconds=seg.pause_seconds))
            i += 1
            continue

        if current_section.startswith("I."):
            word_index += 1
            n, rest = _extract_number(seg.text)
            number = n if n is not None else word_index
            word = rest or _normalize_text(seg.text)
            spoken_n = _number_to_words(int(number))
            out.append(Segment(text=f"Number {spoken_n}, {word}".strip(), kind="word", pause_seconds=5))
            out.append(Segment(text=word, kind="word", pause_seconds=5))
            i += 1
            continue

        if current_section.startswith("IV."):
            question_index += 1
            n, rest = _extract_number(seg.text)
            number = n if n is not None else question_index
            q = rest or _normalize_text(seg.text)
            spoken_n = _number_to_words(int(number))
            out.append(Segment(text=f"Number {spoken_n}, {q}".strip(), kind=seg.kind, pause_seconds=5))
            out.append(Segment(text=q, kind=seg.kind, pause_seconds=5))
            i += 1
            continue

        if seg.kind == "dialogue":
            item: List[Segment] = []
            j = i
            seen_b = False
            while j < len(segments):
                cur = segments[j]
                if _is_section_heading_text(cur.text) or cur.kind != "dialogue":
                    break
                cur_speaker = getattr(cur, "speaker", "")
                if cur_speaker == "A" and seen_b:
                    break
                if cur_speaker == "B":
                    seen_b = True
                item.append(cur)
                j += 1

            dialogue_index += 1
            spoken_n = _number_to_words(int(dialogue_index))
            out.append(Segment(text=f"Number {spoken_n}.", kind="sentence", pause_seconds=0))
            for pass_idx in range(2):
                for k, x in enumerate(item):
                    is_last = k == len(item) - 1
                    pause = 5 if is_last else 0
                    out.append(
                        Segment(
                            text=x.text,
                            kind=x.kind,
                            speaker=getattr(x, "speaker", ""),
                            pause_seconds=pause,
                        )
                    )
            i = j
            continue

        out.append(
            Segment(
                text=f"{_normalize_text(seg.text)} {_normalize_text(seg.text)}".strip(),
                kind=seg.kind,
                speaker=getattr(seg, "speaker", ""),
                pause_seconds=seg.pause_seconds,
            )
        )
        i += 1

    return out


def _cache_key(text: str, *, voice: str, speed_ratio: float, gain: float) -> str:
    raw = f"{voice}|{speed_ratio}|{gain}|{text}".encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()


def process_file(config: AppConfig, input_file: Path) -> Path:
    print("[Step 0] 读取源文件...")
    raw_text = read_file_text(input_file)
    print(f"[Step 0] 完成，原始文本长度: {len(raw_text)} 字符")

    print("[Step 1] 开始文本清理...")
    segments = _format_for_playback(clean_with_seed(config, raw_text))
    if not segments:
        raise RuntimeError(f"No segments generated for file: {input_file}")
    print(f"[Step 1] 完成，得到可播报分段: {len(segments)} 段")

    name = safe_stem(input_file)
    work_dir = config.output_dir / name
    seg_dir = work_dir / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    seg_files: List[Path] = []
    pauses: List[int] = []

    existing_cache: Dict[int, str] = {}
    existing_meta = work_dir / "segments.json"
    if existing_meta.exists():
        try:
            obj = json.loads(existing_meta.read_text(encoding="utf-8"))
            for item in obj.get("segments", []):
                idx = int(item.get("index", 0))
                key = str(item.get("cache_key", "")).strip()
                if idx > 0 and key:
                    existing_cache[idx] = key
        except Exception:
            existing_cache = {}

    metadata = {"source_file": str(input_file), "segments": []}
    (work_dir / "cleaned_preview.txt").write_text(
        "\n".join(seg.text for seg in segments),
        encoding="utf-8",
    )
    print(f"[Step 1] 已写入清理预览: {work_dir / 'cleaned_preview.txt'}")

    print(
        f"[Step 2] 开始语音合成... appid={config.doubao_tts_appid}, cluster={config.doubao_tts_cluster}, female_voice={config.doubao_voice_female}, male_voice={config.doubao_voice_male}"
    )
    failures: List[dict] = []
    male_gain = 1.3
    for idx, seg in enumerate(segments, start=1):
        seg_path = seg_dir / f"{idx:03d}.mp3"
        prefix = f"{seg.speaker}: " if getattr(seg, "speaker", "") else ""
        print(f"[Step 2] 合成第 {idx}/{len(segments)} 段: {prefix}{seg.text[:60]}")
        voice = config.doubao_voice_female
        is_zh = _contains_chinese(seg.text)
        gain = 1.0
        if not is_zh and seg.kind == "dialogue" and getattr(seg, "speaker", "") == "B":
            voice = config.doubao_voice_male
            gain = male_gain
        speed_ratio = float(config.doubao_speed_ratio_zh if is_zh else config.doubao_speed_ratio_en)
        key = _cache_key(seg.text, voice=voice, speed_ratio=speed_ratio, gain=gain)
        try:
            if seg_path.exists() and seg_path.stat().st_size >= 1000 and existing_cache.get(idx) == key:
                pass
            else:
                synthesize_one_segment(config, seg.text, seg_path, voice=voice, speed_ratio=speed_ratio)
                if gain != 1.0:
                    adjust_mp3_volume_inplace(seg_path, gain=gain)
        except Exception as exc:
            failures.append(
                {
                    "index": idx,
                    "text": seg.text[:120],
                    "error": str(exc),
                }
            )
        metadata["segments"].append(
            {
                "index": idx,
                "kind": seg.kind,
                "speaker": getattr(seg, "speaker", ""),
                "pause_seconds": seg.pause_seconds,
                "text": seg.text,
                "audio_file": str(seg_path),
                "cache_key": key,
            }
        )
        if seg_path.exists() and seg_path.stat().st_size >= 1000:
            seg_files.append(seg_path)
            pauses.append(seg.pause_seconds)

    if failures:
        preview = "; ".join(f"{f['index']}: {f['text']} -> {f['error']}" for f in failures[:5])
        raise RuntimeError(
            f"共有 {len(failures)} 段语音合成失败（示例前5条）：{preview}"
        )

    output_mp3 = work_dir / f"{name}_final.mp3"
    print("[Step 3] 开始拼接音频...")
    merge_segments_with_pause(seg_files, pauses, output_mp3)
    print(f"[Step 3] 完成，输出: {output_mp3}")

    (work_dir / "segments.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_mp3
