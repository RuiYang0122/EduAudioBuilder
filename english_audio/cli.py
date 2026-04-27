import argparse
from pathlib import Path

from .config import load_config
from .pipeline import process_file
from .reader import list_input_files


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="English Audio Builder: parse files -> clean text -> TTS -> merged mp3"
    )
    parser.add_argument("--input-dir", default=None, help="Input directory path")
    parser.add_argument("--output-dir", default=None, help="Output directory path")
    return parser.parse_args()


def run() -> None:
    args = parse_args()
    config = load_config()
    if args.input_dir:
        config.input_dir = Path(args.input_dir).resolve()
    if args.output_dir:
        config.output_dir = Path(args.output_dir).resolve()

    config.output_dir.mkdir(parents=True, exist_ok=True)
    files = list_input_files(config.input_dir)
    if not files:
        print(f"No supported files found in: {config.input_dir}")
        return

    print(f"Found {len(files)} file(s) in {config.input_dir}")
    for file_path in files:
        print(f"Processing: {file_path}")
        out_file = process_file(config, file_path)
        print(f"Generated: {out_file}")

    print("All done.")

