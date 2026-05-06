"""Translate SRT files from Chinese to Vietnamese with multiple backends."""

import json
import os
from pathlib import Path

import srt
from rich.console import Console
from rich.progress import Progress

from vid_translate.srt_utils import parse_srt, replace_content, write_srt

console = Console()

CLAUDE_SYSTEM_PROMPT = (
    "Bạn là biên dịch viên Trung-Việt chuyên nghiệp về thời trang/sản phẩm. "
    "Dịch các đoạn subtitle sau từ tiếng Trung sang tiếng Việt tự nhiên, ngắn gọn, "
    "phù hợp văn phong TikTok/Reels Việt. Giữ nguyên thứ tự và số lượng dòng. "
    'Output JSON format {"translations": ["dòng 1", "dòng 2", ...]}.'
)

BATCH_SIZE = 10


def translate_claude(texts: list[str]) -> list[str]:
    """Translate texts using Claude API in batches."""
    import anthropic

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY environment variable is required for claude backend"
        )

    client = anthropic.Anthropic()
    translations: list[str] = []

    with Progress(console=console) as progress:
        task = progress.add_task("[cyan]Translating (Claude)...", total=len(texts))

        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            numbered = "\n".join(f"{j+1}. {t}" for j, t in enumerate(batch))
            prompt = f"Dịch {len(batch)} dòng subtitle sau:\n\n{numbered}"

            response = client.messages.create(
                model="claude-sonnet-4-5",
                max_tokens=4096,
                system=CLAUDE_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )

            response_text = response.content[0].text
            # Extract JSON from response
            try:
                # Try direct parse first
                data = json.loads(response_text)
            except json.JSONDecodeError:
                # Try to find JSON in response
                start = response_text.find("{")
                end = response_text.rfind("}") + 1
                if start == -1 or end == 0:
                    raise RuntimeError(f"Could not parse Claude response:\n{response_text}")
                data = json.loads(response_text[start:end])

            batch_translations = data["translations"]
            if len(batch_translations) != len(batch):
                raise RuntimeError(
                    f"Claude returned {len(batch_translations)} translations for {len(batch)} inputs"
                )
            translations.extend(batch_translations)
            progress.update(task, advance=len(batch))

    return translations


def translate_google(texts: list[str]) -> list[str]:
    """Translate texts using Google Translate (free, via deep-translator)."""
    import time
    from deep_translator import GoogleTranslator

    translations: list[str] = []

    with Progress(console=console) as progress:
        task = progress.add_task("[cyan]Translating (Google)...", total=len(texts))
        for text in texts:
            result = None
            for attempt in range(3):
                try:
                    translator = GoogleTranslator(source="zh-CN", target="vi")
                    result = translator.translate(text)
                    break
                except Exception:
                    if attempt < 2:
                        time.sleep(1.5 * (attempt + 1))
                    else:
                        # Last resort: return original text
                        console.print(f"[yellow]Warning: Could not translate: {text[:30]}...[/]")
                        result = text
            translations.append(result)
            progress.update(task, advance=1)
            time.sleep(0.3)  # rate limit

    return translations


def translate_nllb(texts: list[str]) -> list[str]:
    """Translate texts using NLLB model (offline, runs on MPS)."""
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    console.print(f"[blue]NLLB device:[/] {device}")

    model_name = "facebook/nllb-200-distilled-600M"
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSeq2SeqLM.from_pretrained(model_name).to(device)

    tokenizer.src_lang = "zho_Hans"
    vie_token_id = tokenizer.convert_tokens_to_ids("vie_Latn")
    translations: list[str] = []

    with Progress(console=console) as progress:
        task = progress.add_task("[cyan]Translating (NLLB)...", total=len(texts))
        for text in texts:
            inputs = tokenizer(text, return_tensors="pt").to(device)
            translated = model.generate(
                **inputs,
                forced_bos_token_id=vie_token_id,
                max_length=256,
            )
            result = tokenizer.batch_decode(translated, skip_special_tokens=True)[0]
            translations.append(result)
            progress.update(task, advance=1)

    return translations


BACKENDS = {
    "claude": translate_claude,
    "google": translate_google,
    "nllb": translate_nllb,
}


def run_translate(
    srt_path: Path, output_path: Path, backend: str = "nllb"
) -> Path:
    """Translate an SRT file from Chinese to Vietnamese."""
    if backend not in BACKENDS:
        raise ValueError(f"Unknown backend: {backend}. Choose from: {list(BACKENDS.keys())}")

    subtitles = parse_srt(srt_path)
    texts = [sub.content for sub in subtitles]

    console.print(f"[bold blue]Translating {len(texts)} segments with backend:[/] {backend}")

    translate_fn = BACKENDS[backend]
    translations = translate_fn(texts)

    translated_subs = replace_content(subtitles, translations)
    write_srt(translated_subs, output_path)

    console.print(f"[green]✓[/] Translation saved: {output_path}")
    return output_path
