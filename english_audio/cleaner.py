import json
import re
import time
from typing import List

import requests

from .models import AppConfig, Segment


def _normalize_line(text: str) -> str:
    t = (text or "").strip()
    t = t.replace("\\.", ".").replace("\\(", "(").replace("\\)", ")")
    return re.sub(r"\s+", " ", t)


def is_section_heading(text: str) -> bool:
    t = _normalize_line(text)
    return bool(re.match(r"^[IVX]+\.\s*听", t))


def should_drop_line(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if is_section_heading(t):
        return False
    if re.search(r"文档部分内容可能由\s*AI\s*生成", t, flags=re.IGNORECASE):
        return True
    if re.match(r"^第[一二三四五六七八九十]+\s*部分", t):
        return True
    if re.search(r"听录音|听对话|听问句|判断句子|选择正确|选择合适", t):
        return True
    return False


def split_text_by_length(text: str, max_chars: int) -> List[str]:
    if len(text) <= max_chars:
        return [text]

    parts: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for sentence in re.split(r"(?<=[\.\!\?。！？])\s+", text):
        if not sentence:
            continue
        sentence = sentence.strip()
        if not sentence:
            continue
        add_len = len(sentence) + (1 if cur else 0)
        if cur and cur_len + add_len > max_chars:
            parts.append(" ".join(cur))
            cur = [sentence]
            cur_len = len(sentence)
        else:
            cur.append(sentence)
            cur_len += add_len
    if cur:
        parts.append(" ".join(cur))
    return parts if parts else [text]


def split_dialogue_by_speaker(text: str, max_chars_per_segment: int, pause_seconds: int) -> List[Segment]:
    matches = list(re.finditer(r"(?<!\w)([AB]):", text))
    if not matches:
        return []

    segments: List[Segment] = []
    for idx, m in enumerate(matches):
        speaker = m.group(1)
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        piece = text[start:end].strip()
        if not piece:
            continue
        for chunk in split_text_by_length(piece, max_chars_per_segment):
            segments.append(
                Segment(text=chunk, kind="dialogue", speaker=speaker, pause_seconds=max(1, pause_seconds))
            )
    return segments


def _add_segments(
    out: List[Segment],
    *,
    text: str,
    kind: str,
    pause_seconds: int,
    max_chars_per_segment: int,
    speaker: str = "",
) -> None:
    txt = (text or "").strip()
    if not txt or should_drop_line(txt):
        return
    kind = (kind or "").strip().lower() or "sentence"
    speaker = (speaker or "").strip().upper()
    pause = int(pause_seconds)
    pause = max(0, pause)

    if kind == "dialogue" or ("A:" in txt or "B:" in txt):
        if speaker in {"A", "B"}:
            for piece in split_text_by_length(txt, max_chars_per_segment):
                out.append(Segment(text=piece, kind="dialogue", speaker=speaker, pause_seconds=pause))
            return
        split_dialogue = split_dialogue_by_speaker(txt, max_chars_per_segment, pause_seconds=pause)
        if split_dialogue:
            out.extend(split_dialogue)
            return
        for piece in split_text_by_length(txt, max_chars_per_segment):
            out.append(Segment(text=piece, kind="dialogue", pause_seconds=pause))
        return

    if kind == "heading":
        kind = "sentence"
    for piece in split_text_by_length(txt, max_chars_per_segment):
        out.append(
            Segment(
                text=piece,
                kind=kind,
                speaker=speaker if speaker in {"A", "B"} else "",
                pause_seconds=pause,
            )
        )


def fallback_clean_to_segments(text: str, max_chars_per_segment: int) -> List[Segment]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    clean_lines: List[str] = []
    for ln in lines:
        if ln.startswith(">"):
            ln = ln.lstrip(">").strip()
        if ln.startswith("#"):
            candidate = ln.lstrip("#").strip()
            if is_section_heading(candidate):
                ln = candidate
            else:
                continue
        if should_drop_line(ln):
            continue
        ln = ln.replace("\\.", ".").replace("\\(", "(").replace("\\)", ")")
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            clean_lines.append(ln)

    segments: List[Segment] = []
    for ln in clean_lines:
        _add_segments(
            segments,
            text=ln,
            kind="sentence",
            pause_seconds=5,
            max_chars_per_segment=max_chars_per_segment,
        )
    return segments


def _deepseek_chat(config: AppConfig, prompt: str, *, timeout_seconds: float) -> str:
    base_url = (config.deepseek_base_url or "").strip().rstrip("/")
    url = f"{base_url}/chat/completions"
    session = requests.Session()
    session.trust_env = False
    headers = {
        "Authorization": f"Bearer {config.deepseek_api_key.strip()}",
        "Content-Type": "application/json",
    }
    body = {
        "model": (config.deepseek_model or "").strip() or "deepseek-chat",
        "messages": [
            {"role": "system", "content": "只输出纯文本分段列表，不要 JSON，不要代码块，不要额外文本。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
    }
    resp = None
    for attempt in range(2):
        try:
            resp = session.post(url, headers=headers, json=body, timeout=(10.0, timeout_seconds))
            break
        except requests.RequestException:
            if attempt == 1:
                raise
            time.sleep(1.0)
    assert resp is not None
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
    obj = resp.json()
    content = (((obj.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
    return str(content).strip()


def _parse_stable_lines(config: AppConfig, content: str) -> List[Segment]:
    lines = [ln.strip().lstrip("-").strip() for ln in (content or "").splitlines()]
    segments: List[Segment] = []
    for ln in lines:
        if not ln or "|||" not in ln:
            continue
        kind, speaker, pause_raw, txt = (ln.split("|||", 3) + ["", "", "", ""])[:4]
        kind = (kind or "").strip().lower() or "sentence"
        try:
            pause = int(float((pause_raw or "").strip() or "5"))
        except Exception:
            pause = 5
        _add_segments(
            segments,
            text=txt,
            kind=kind,
            speaker=speaker,
            pause_seconds=pause,
            max_chars_per_segment=config.max_chars_per_segment,
        )
    return segments


def _parse_json_segments(config: AppConfig, content: str) -> List[Segment]:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", content or "")
        if not match:
            return []
        parsed = json.loads(match.group(0))

    items = parsed.get("segments", [])
    segments: List[Segment] = []
    for item in items:
        txt = str(item.get("text", "")).strip()
        kind = str(item.get("kind", "sentence")).strip() or "sentence"
        try:
            pause = int(item.get("pause_seconds", 5))
        except Exception:
            pause = 5
        _add_segments(
            segments,
            text=txt,
            kind=kind,
            pause_seconds=pause,
            max_chars_per_segment=config.max_chars_per_segment,
        )
    return segments


def clean_with_seed(config: AppConfig, raw_text: str) -> List[Segment]:
    if not config.deepseek_api_key.strip():
        return fallback_clean_to_segments(raw_text, config.max_chars_per_segment)

    prompt = f"""
你是“中小学英语听力材料整理助手”。请把输入文本整理成可直接播报的听力脚本，要求：
1) 删除无关信息：标题、注释、来源说明、AI生成提示、markdown符号、中文说明等。
2) 保留栏目提示（例如：I. 听录音... II. 听对话...），并作为单独分段输出；不要把 I/II/III/IV 改写成中文。
3) 对每个小题保留题号前缀（例如：1. clean / 2. usually / 1. When do you go to school?），不要重复内容（重复与朗读格式由程序后处理）。
4) 只输出纯文本（不要 JSON、不要代码块、不要任何解释），每行一个分段，严格使用分隔符 "|||":
   kind|||speaker|||pause_seconds|||text
   - kind 只能是 heading/word/dialogue/sentence
   - speaker 只能是 A/B 或留空
   - pause_seconds 是整数秒
   - text 不要包含 "|||"
5) 每段尽量不超过 {config.max_chars_per_segment} 个英文字符；不要输出空行。

输入文本：
{raw_text}
""".strip()

    api_timeout = min(float(config.request_timeout_seconds), 30.0)
    print(f"[Step 1] 调用 DeepSeek 文本清理接口（timeout={api_timeout}s）...")
    try:
        content = _deepseek_chat(config, prompt, timeout_seconds=api_timeout)
    except Exception as exc:
        print(f"[Step 1] DeepSeek 清理失败，改用本地规则清理：{type(exc).__name__}: {exc}")
        return fallback_clean_to_segments(raw_text, config.max_chars_per_segment)
    if not content:
        print("[Step 1] DeepSeek 返回空 content")
        return fallback_clean_to_segments(raw_text, config.max_chars_per_segment)

    stable_segments = _parse_stable_lines(config, content)
    if stable_segments:
        return stable_segments
    json_segments = _parse_json_segments(config, content)
    return json_segments if json_segments else fallback_clean_to_segments(raw_text, config.max_chars_per_segment)
