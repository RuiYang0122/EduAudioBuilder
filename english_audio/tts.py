import base64
import json
import time
from typing import Optional
import uuid
from pathlib import Path

import requests
from requests import exceptions as requests_exceptions

from .models import AppConfig


def _sanitize_endpoint(raw: str) -> str:
    endpoint = (raw or "").strip()
    if not endpoint:
        return endpoint

    if (endpoint.startswith("`") and endpoint.endswith("`")) or (
        endpoint.startswith('"') and endpoint.endswith('"')
    ):
        endpoint = endpoint[1:-1].strip()

    while endpoint and endpoint[-1] in {",", "，", ";", "；", "`"}:
        endpoint = endpoint[:-1].rstrip()

    if "`" in endpoint:
        endpoint = endpoint.replace("`", "").strip()

    return endpoint


def _synthesize_v1(
    config: AppConfig,
    text: str,
    out_path: Path,
    voice_type: str,
    *,
    speed_ratio: float,
) -> None:
    endpoint = _sanitize_endpoint(config.doubao_tts_endpoint)
    if not endpoint.startswith("http"):
        raise RuntimeError(f"豆包语音合成 endpoint 配置不合法：{endpoint!r}")

    if not config.doubao_tts_appid.strip() or not config.doubao_tts_access_token.strip():
        raise RuntimeError(
            "豆包语音合成 1.0 需要配置 doubao_tts_appid 与 doubao_tts_access_token（见 english_audio/config.py）。"
        )

    headers = {
        "Authorization": f"Bearer;{config.doubao_tts_access_token.strip()}",
        "Content-Type": "application/json",
        "User-Agent": "english-audio/1.0",
    }
    speed_ratio = float(speed_ratio)
    if speed_ratio < 0.2:
        speed_ratio = 0.2
    if speed_ratio > 3.0:
        speed_ratio = 3.0
    payload = {
        "app": {
            "appid": config.doubao_tts_appid.strip(),
            "token": config.doubao_tts_access_token.strip(),
            "cluster": config.doubao_tts_cluster.strip() or "volcano_tts",
        },
        "user": {"uid": config.doubao_tts_uid.strip() or "uid123"},
        "audio": {
            "voice_type": voice_type,
            "encoding": config.doubao_audio_format,
            "speed_ratio": speed_ratio,
        },
        "request": {
            "reqid": str(uuid.uuid4()),
            "text": text,
            "text_type": "plain",
            "operation": "query",
        },
    }

    connect_timeout = 30.0
    base_read_timeout = float(config.request_timeout_seconds)
    if base_read_timeout <= 0:
        base_read_timeout = 120.0

    direct_session = requests.Session()
    direct_session.trust_env = False

    last_exc: Optional[Exception] = None
    for attempt in range(1, 4):
        read_timeout = base_read_timeout + (attempt - 1) * 30.0
        try:
            print(f"[TTS] 请求中... attempt={attempt}/3, connect={connect_timeout}s, read={read_timeout}s")
            response = direct_session.post(
                endpoint,
                headers=headers,
                json=payload,
                timeout=(connect_timeout, read_timeout),
            )
            last_exc = None
            break
        except (requests_exceptions.Timeout, requests_exceptions.ConnectionError) as exc:
            last_exc = exc
            if attempt >= 3:
                raise RuntimeError(f"请求失败：{exc}") from exc
            time.sleep(1.0 * attempt)
        except requests.RequestException as exc:
            raise RuntimeError(f"请求失败：{exc}") from exc

    if last_exc is not None:
        raise RuntimeError(f"请求失败：{last_exc}") from last_exc

    try:
        obj = response.json()
    except Exception:
        raise RuntimeError(f"响应不是 JSON（status={response.status_code}）：{response.text[:800]}") from None

    code = obj.get("code")
    message = obj.get("message")
    data = obj.get("data")
    if response.status_code >= 400 or code not in {3000, "3000"}:
        raise RuntimeError(json.dumps(obj, ensure_ascii=False))

    if not isinstance(data, str) or not data:
        raise RuntimeError(f"返回成功但 data 为空：{json.dumps(obj, ensure_ascii=False)}")

    try:
        audio_bytes = base64.b64decode(data, validate=False)
    except Exception:
        raise RuntimeError(f"data base64 解码失败：{json.dumps(obj, ensure_ascii=False)}") from None

    if not audio_bytes:
        raise RuntimeError(f"data base64 解码后为空：{json.dumps(obj, ensure_ascii=False)}")

    out_path.write_bytes(audio_bytes)


def synthesize_one_segment(
    config: AppConfig,
    text: str,
    out_path: Path,
    *,
    voice: str = "",
    speed_ratio: float = 1.0,
) -> None:
    voice = (voice or "").strip() or config.doubao_voice_female
    _synthesize_v1(config, text, out_path, voice_type=voice, speed_ratio=speed_ratio)
