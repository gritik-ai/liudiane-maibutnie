#!/usr/bin/env python3
"""One-off quality probe for OPUS-MT TC-BIG en→uk; does not modify site content."""

from __future__ import annotations

import json
import re
from pathlib import Path

import ctranslate2
import sentencepiece as spm
from huggingface_hub import snapshot_download


MODEL_ID = "NothingSoftware/opus-mt-tc-big-en-zle-ct2-int8"
SAMPLE_IDS = [
    "rss-2026-12-02-9e3dd3a9a487",  # climate resilience / community restoration
    "rss-2026-12-01-a78d2b622948",  # medical foundation model
    "rss-2026-12-01-0dc3584db4f1",  # AI and judicial decisions
    "rss-2026-12-01-df328fe1a6fe",  # hallucinations and creativity
    "rss-2026-12-01-c88c45e2fcf3",  # medical multi-agent consultation
    "rss-2026-11-30-4c3a415252b2",  # HIV public-health report
    "rss-2026-11-27-f4792ce8d232",  # mangrove mapping / satellite imagery
    "rss-2026-11-27-531a165974fb",  # model trustworthiness
    "rss-2026-11-27-4a2d4028739f",  # predictive maintenance / explainable AI
]


def main() -> None:
    articles_path = Path("content/articles.json")
    articles = json.loads(articles_path.read_text(encoding="utf-8"))
    by_id = {item.get("id"): item for item in articles}
    missing = [item_id for item_id in SAMPLE_IDS if item_id not in by_id]
    if missing:
        raise SystemExit(f"Test fixtures missing from content/articles.json: {missing}")

    print(f"MODEL={MODEL_ID}")
    print("TARGET=Ukrainian (required prefix: >>ukr<<)")
    print("RUNTIME=CTranslate2 CPU INT8")
    model_dir = snapshot_download(
        repo_id=MODEL_ID,
        allow_patterns=[
            "config.json",
            "model.bin",
            "shared_vocabulary.json",
            "source.spm",
            "target.spm",
        ],
    )
    source_spm = spm.SentencePieceProcessor(model_file=str(Path(model_dir) / "source.spm"))
    target_spm = spm.SentencePieceProcessor(model_file=str(Path(model_dir) / "target.spm"))
    translator = ctranslate2.Translator(
        model_dir,
        device="cpu",
        compute_type="int8",
        inter_threads=2,
        intra_threads=2,
    )

    def translate_chunk(text: str, max_length: int) -> str:
        pieces = [">>ukr<<"] + source_spm.encode(text, out_type=str) + ["</s>"]
        result = translator.translate_batch(
            [pieces],
            beam_size=4,
            max_decoding_length=max_length,
        )[0]
        return target_spm.decode(result.hypotheses[0]).strip()

    def clean_arxiv_prefix(text: str) -> str:
        return re.sub(
            r"^arXiv:\\S+\\s+(?:Announce Type:.*?\\s+)?Abstract:\\s*",
            "",
            text.strip(),
            flags=re.IGNORECASE,
        ).strip()

    def split_text(text: str, max_chars: int = 520) -> list[str]:
        # Match the site's sentence-aware chunking so long abstracts are tested fairly.
        chunks: list[str] = []
        current = ""
        for sentence in re.split(r"(?<=[.!?])\\s+", re.sub(r"\\s+", " ", text).strip()):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) > max_chars:
                words = sentence.split()
                piece = ""
                for word in words:
                    candidate = f"{piece} {word}".strip()
                    if len(candidate) > max_chars and piece:
                        if current:
                            chunks.append(current)
                            current = ""
                        chunks.append(piece)
                        piece = word
                    else:
                        piece = candidate
                if piece:
                    if current:
                        chunks.append(current)
                        current = ""
                    chunks.append(piece)
                continue
            candidate = f"{current} {sentence}".strip()
            if len(candidate) > max_chars and current:
                chunks.append(current)
                current = sentence
            else:
                current = candidate
        if current:
            chunks.append(current)
        return chunks

    def translate(text: str, max_length: int) -> str:
        return " ".join(translate_chunk(part, max_length) for part in split_text(text))

    for index, item_id in enumerate(SAMPLE_IDS, start=1):
        item = by_id[item_id]
        original_title = str(item.get("originalTitle") or "")
        original_description = str(item.get("originalDescription") or item.get("sourceDescription") or "")
        if not original_title or not original_description:
            raise SystemExit(f"Missing English source title/description for {item_id}")

        clean_description = clean_arxiv_prefix(original_description)
        opus_title = translate(original_title, 128)
        opus_description = translate(clean_description, 256)
        print(f"\\n===== SAMPLE {index}: {item_id} =====")
        print(f"SOURCE TITLE: {original_title}")
        print(f"ARGOS TITLE:  {item.get('title', '')}")
        print(f"OPUS TITLE:   {opus_title}")
        print(f"SOURCE TEXT:  {clean_description}")
        print(f"ARGOS TEXT:   {item.get('summary', '')}")
        print(f"OPUS TEXT:    {opus_description}")


if __name__ == "__main__":
    main()
