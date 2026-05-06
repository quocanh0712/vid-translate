"""Transcribe Chinese audio to SRT using mlx-whisper."""

import subprocess
import tempfile
from datetime import timedelta
from pathlib import Path

import srt
from rich.console import Console

from vid_translate.srt_utils import write_srt

console = Console()


def extract_audio(video_path: Path, audio_path: Path) -> None:
    """Extract audio from video as 16kHz mono WAV."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg audio extraction failed:\n{result.stderr}")


def transcribe_audio(audio_path: Path, model_name: str = "mlx-community/whisper-large-v3-mlx") -> list[srt.Subtitle]:
    """Transcribe audio file using mlx-whisper, return SRT subtitles."""
    import mlx_whisper

    console.print(f"[bold blue]Transcribing with model:[/] {model_name}")

    result = mlx_whisper.transcribe(
        str(audio_path),
        path_or_hf_repo=model_name,
        language="zh",
        word_timestamps=False,
    )

    subtitles = []
    for i, seg in enumerate(result["segments"], start=1):
        subtitles.append(
            srt.Subtitle(
                index=i,
                start=timedelta(seconds=seg["start"]),
                end=timedelta(seconds=seg["end"]),
                content=seg["text"].strip(),
            )
        )
    return subtitles


def run_transcribe(video_path: Path, output_path: Path, model: str | None = None) -> Path:
    """Full transcribe pipeline: extract audio → whisper → SRT file."""
    model_name = model or "mlx-community/whisper-large-v3-mlx"

    with tempfile.TemporaryDirectory() as tmpdir:
        audio_path = Path(tmpdir) / "audio.wav"

        with console.status("[bold green]Extracting audio..."):
            extract_audio(video_path, audio_path)
        console.print("[green]✓[/] Audio extracted")

        subtitles = transcribe_audio(audio_path, model_name)

    write_srt(subtitles, output_path)
    console.print(f"[green]✓[/] Transcription saved: {output_path} ({len(subtitles)} segments)")
    return output_path
