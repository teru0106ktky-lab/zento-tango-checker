#!/usr/bin/env python3
"""
2026 全統記述Ⅲ 単語マスター（英・中）
Neural TTS MP3 一括生成スクリプト (edge-tts)

全55語 × 4音声 (英語単語・英語文脈・中国語単語・中国語例文) = 220 MP3
"""
import asyncio
import json
import os
import sys
from pathlib import Path
import edge_tts

EN_VOICE = "en-US-AriaNeural"
ZH_VOICE = "zh-CN-XiaoxiaoNeural"
CONCURRENCY = 5
MAX_RETRIES = 4


async def synth_one(sem: asyncio.Semaphore, text: str, voice: str, out_path: Path, force: bool = False) -> str:
    if not force and out_path.exists() and out_path.stat().st_size > 1000:
        return "skipped"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".tmp.mp3")

    async with sem:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                comm = edge_tts.Communicate(text=text, voice=voice)
                await comm.save(str(tmp_path))
                if tmp_path.exists() and tmp_path.stat().st_size > 500:
                    tmp_path.replace(out_path)
                    return "generated"
                raise RuntimeError("Generated empty audio file")
            except Exception as e:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                if attempt == MAX_RETRIES:
                    raise RuntimeError(f"Failed after {MAX_RETRIES} attempts for {out_path.name}: {e}") from e
                await asyncio.sleep(1.5 * attempt)
    return "failed"


async def main():
    force = "--force" in sys.argv
    root = Path(__file__).resolve().parent.parent
    vocab_path = root / "vocab.json"

    with vocab_path.open("r", encoding="utf-8") as f:
        vocab = json.load(f)

    tasks = []
    sem = asyncio.Semaphore(CONCURRENCY)

    for item in vocab:
        en = item["en"]
        zh = item["zh"]
        pairs = [
            (en["tts_word"], EN_VOICE, root / en["audio_word"]),
            (en["tts_context"], EN_VOICE, root / en["audio_context"]),
            (zh["tts_word"], ZH_VOICE, root / zh["audio_word"]),
            (zh["tts_context"], ZH_VOICE, root / zh["audio_context"]),
        ]
        for text, voice, out_path in pairs:
            tasks.append((out_path.name, synth_one(sem, text, voice, out_path, force=force)))

    total = len(tasks)
    print(f"Preparing {total} Neural MP3 files (EN: {EN_VOICE}, ZH: {ZH_VOICE})...")

    generated = 0
    skipped = 0
    for idx, (name, coro) in enumerate(tasks, 1):
        status = await coro
        if status == "generated":
            generated += 1
        elif status == "skipped":
            skipped += 1
        if idx % 20 == 0 or idx == total:
            print(f"[{idx}/{total}] generated={generated}, skipped={skipped}")

    print(f"Done! Total={total}, Generated={generated}, Skipped={skipped}")


if __name__ == "__main__":
    asyncio.run(main())
