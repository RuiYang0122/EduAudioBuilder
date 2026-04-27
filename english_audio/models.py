from dataclasses import dataclass
from pathlib import Path


@dataclass
class Segment:
    text: str
    kind: str  # "word" | "dialogue" | "sentence"
    speaker: str = ""
    pause_seconds: int = 5


@dataclass
class AppConfig:
    input_dir: Path
    output_dir: Path
    ark_api_base_url: str
    seed_api_key: str
    deepseek_base_url: str
    deepseek_api_key: str
    deepseek_model: str
    doubao_tts_appid: str
    doubao_tts_access_token: str
    doubao_tts_cluster: str
    doubao_tts_uid: str
    doubao_speed_ratio_zh: float
    doubao_speed_ratio_en: float
    seed_model: str
    doubao_tts_endpoint: str
    doubao_voice_female: str
    doubao_voice_male: str
    doubao_audio_format: str
    request_timeout_seconds: int
    max_chars_per_segment: int
