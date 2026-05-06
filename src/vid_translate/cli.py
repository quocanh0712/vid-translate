"""CLI entry point for vid-translate."""

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.panel import Panel

app = typer.Typer(
    name="vid-translate",
    help="Video translation pipeline: Chinese → Vietnamese",
    rich_markup_mode="rich",
    no_args_is_help=True,
)
console = Console()


@app.command()
def transcribe(
    video: Annotated[Path, typer.Argument(help="Input video file (.mp4)")],
    output: Annotated[Optional[Path], typer.Option("--output", "-o", help="Output SRT path")] = None,
    model: Annotated[Optional[str], typer.Option("--model", "-m", help="Whisper model name")] = None,
) -> None:
    """Transcribe Chinese audio from video to SRT."""
    from vid_translate.transcribe import run_transcribe

    if not video.exists():
        console.print(f"[red]Error:[/] File not found: {video}")
        raise typer.Exit(1)

    if output is None:
        output = video.with_suffix(".srt")

    try:
        run_transcribe(video, output, model=model)
    except Exception as e:
        console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1)


@app.command()
def translate(
    srt_file: Annotated[Path, typer.Argument(help="Input SRT file (Chinese)")],
    output: Annotated[Optional[Path], typer.Option("--output", "-o", help="Output SRT path")] = None,
    backend: Annotated[str, typer.Option("--backend", "-b", help="Translation backend: nllb, claude, google")] = "nllb",
) -> None:
    """Translate Chinese SRT to Vietnamese."""
    from vid_translate.translate import run_translate

    if not srt_file.exists():
        console.print(f"[red]Error:[/] File not found: {srt_file}")
        raise typer.Exit(1)

    if output is None:
        output = srt_file.with_suffix(".vi.srt")

    try:
        run_translate(srt_file, output, backend=backend)
    except Exception as e:
        console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1)


@app.command()
def burn(
    video: Annotated[Path, typer.Argument(help="Input video file")],
    srt_file: Annotated[Path, typer.Argument(help="Vietnamese SRT file")],
    output: Annotated[Optional[Path], typer.Option("--output", "-o", help="Output video path")] = None,
    mode: Annotated[str, typer.Option("--mode", help="Burn mode: overlay or inpaint")] = "overlay",
    font: Annotated[str, typer.Option("--font", help="Font name")] = "Arial Unicode",
    font_size: Annotated[int, typer.Option("--font-size", help="Font size")] = 24,
    margin_v: Annotated[int, typer.Option("--margin-v", help="Vertical margin from bottom")] = 120,
) -> None:
    """Burn Vietnamese subtitles into video."""
    from vid_translate.burn import run_burn

    if not video.exists():
        console.print(f"[red]Error:[/] Video not found: {video}")
        raise typer.Exit(1)
    if not srt_file.exists():
        console.print(f"[red]Error:[/] SRT not found: {srt_file}")
        raise typer.Exit(1)

    if output is None:
        output = video.with_stem(video.stem + "_subtitled").with_suffix(".mp4")

    try:
        run_burn(video, srt_file, output, mode=mode, font=font, font_size=font_size, margin_v=margin_v)
    except Exception as e:
        console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1)


@app.command()
def pipeline(
    video: Annotated[Path, typer.Argument(help="Input video file (.mp4)")],
    backend: Annotated[str, typer.Option("--backend", "-b", help="Translation backend: nllb, claude, google")] = "nllb",
    mode: Annotated[str, typer.Option("--mode", help="Burn mode: overlay or inpaint")] = "overlay",
    model: Annotated[Optional[str], typer.Option("--model", "-m", help="Whisper model name")] = None,
    font: Annotated[str, typer.Option("--font", help="Font name")] = "Arial Unicode",
    font_size: Annotated[int, typer.Option("--font-size", help="Font size")] = 24,
    margin_v: Annotated[int, typer.Option("--margin-v", help="Vertical margin from bottom")] = 120,
    output_dir: Annotated[Optional[Path], typer.Option("--output-dir", help="Output directory")] = None,
) -> None:
    """Run full pipeline: transcribe → translate → burn subtitles."""
    from vid_translate.burn import run_burn
    from vid_translate.transcribe import run_transcribe
    from vid_translate.translate import run_translate

    if not video.exists():
        console.print(f"[red]Error:[/] File not found: {video}")
        raise typer.Exit(1)

    # Setup output directory
    if output_dir is None:
        output_dir = Path("./output") / video.stem
    output_dir.mkdir(parents=True, exist_ok=True)

    original_srt = output_dir / "original.srt"
    vietnamese_srt = output_dir / "vietnamese.srt"
    final_video = output_dir / "final.mp4"

    console.print(Panel(
        f"[bold]Video:[/] {video}\n"
        f"[bold]Backend:[/] {backend}\n"
        f"[bold]Mode:[/] {mode}\n"
        f"[bold]Output:[/] {output_dir}",
        title="🎬 vid-translate pipeline",
    ))

    try:
        # Step 1: Transcribe
        console.print("\n[bold yellow]Step 1/3:[/] Transcribing Chinese audio...")
        run_transcribe(video, original_srt, model=model)

        # Step 2: Translate
        console.print("\n[bold yellow]Step 2/3:[/] Translating to Vietnamese...")
        run_translate(original_srt, vietnamese_srt, backend=backend)

        # Step 3: Burn
        console.print("\n[bold yellow]Step 3/3:[/] Burning subtitles into video...")
        run_burn(video, vietnamese_srt, final_video, mode=mode, font=font, font_size=font_size, margin_v=margin_v)

        console.print(Panel(
            f"[green bold]Pipeline complete![/]\n\n"
            f"📝 Chinese SRT:    {original_srt}\n"
            f"📝 Vietnamese SRT: {vietnamese_srt}\n"
            f"🎬 Final video:    {final_video}",
            title="✅ Done",
        ))
    except Exception as e:
        console.print(f"\n[red bold]Pipeline failed:[/] {e}")
        raise typer.Exit(1)
