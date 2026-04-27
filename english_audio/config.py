from pathlib import Path

from .models import AppConfig


def load_config() -> AppConfig:
    root = Path(__file__).resolve().parent.parent

    # 按你的要求：配置直接写死在代码里，不从环境变量读取。
    input_dir = (root / "input").resolve()
    output_dir = (root / "output").resolve()
    ark_api_base_url = "https://ark.cn-beijing.volces.com/api/v3"
    seed_api_key = ""
    deepseek_base_url = "https://api.deepseek.com"
    deepseek_api_key = ""
    deepseek_model = "deepseek-chat"
    doubao_tts_appid = "9063333620"
    doubao_tts_access_token = ""
    doubao_tts_cluster = "volcano_tts"
    doubao_tts_uid = "uid123"
    doubao_speed_ratio_zh = 1.0
    doubao_speed_ratio_en = 0.75
    seed_model = "doubao-seed-2-0-lite-260215"
    doubao_tts_endpoint = "https://openspeech.bytedance.com/api/v1/tts"
    doubao_voice_female = "zh_female_yingyujiaoxue_uranus_bigtts"
    doubao_voice_male = "en_male_tim_uranus_bigtts"
    doubao_audio_format = "mp3"
    request_timeout_seconds = 120
    max_chars_per_segment = 280

    return AppConfig(
        input_dir=input_dir,
        output_dir=output_dir,
        ark_api_base_url=ark_api_base_url,
        seed_api_key=seed_api_key,
        deepseek_base_url=deepseek_base_url,
        deepseek_api_key=deepseek_api_key,
        deepseek_model=deepseek_model,
        doubao_tts_appid=doubao_tts_appid,
        doubao_tts_access_token=doubao_tts_access_token,
        doubao_tts_cluster=doubao_tts_cluster,
        doubao_tts_uid=doubao_tts_uid,
        doubao_speed_ratio_zh=doubao_speed_ratio_zh,
        doubao_speed_ratio_en=doubao_speed_ratio_en,
        seed_model=seed_model,
        doubao_tts_endpoint=doubao_tts_endpoint,
        doubao_voice_female=doubao_voice_female,
        doubao_voice_male=doubao_voice_male,
        doubao_audio_format=doubao_audio_format,
        request_timeout_seconds=request_timeout_seconds,
        max_chars_per_segment=max_chars_per_segment,
    )
