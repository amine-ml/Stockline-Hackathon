"""Inspect a local audio or image fixture from the command line."""

import argparse
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from contracts.models import InboundMessage

from . import ingest_message


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Transcribe a local voice note or photo and print the ingestion result."
    )
    parser.add_argument("path", type=Path)
    parser.add_argument("--type", choices=("audio", "image"), default="audio")
    parser.add_argument("--provider", choices=("auto", "groq", "gemini", "local"))
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show provider fallback details on stderr.",
    )
    args = parser.parse_args()
    if args.provider and args.type != "audio":
        parser.error("--provider selects an audio transcription provider")
    if args.provider:
        os.environ["STT_PROVIDER"] = args.provider
    if args.verbose:
        logging.basicConfig(level=logging.WARNING)
        logging.getLogger("core.inputs.pipeline").setLevel(logging.INFO)

    message = InboundMessage(
        id="cli",
        channel="upload",
        sender_phone="",
        received_at=datetime.now(UTC),
        type=args.type,
        media_path=str(args.path),
    )
    item = ingest_message(message)
    print(item.model_dump_json(indent=2))
    return 0 if item.cleaned_text else 1


if __name__ == "__main__":
    raise SystemExit(main())
