"""Burn Vietnamese subtitles into video using PIL + ffmpeg.

Renders a frosted rounded-rectangle overlay (covers Chinese text + shows
Vietnamese text) entirely in PIL, then composites via ffmpeg overlay filter.
"""

import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from rich.console import Console

from vid_translate.srt_utils import parse_srt

console = Console()

_FONT_FALLBACKS = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/SFNS.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _get_video_info(video_path: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-show_entries", "format=duration",
        "-of", "json",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed:\n{result.stderr}")
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    w, h = stream["width"], stream["height"]
    fps_parts = stream["r_frame_rate"].split("/")
    fps = float(fps_parts[0]) / float(fps_parts[1])
    duration = float(data["format"]["duration"])
    return {"width": w, "height": h, "fps": fps, "duration": duration}


def _find_font(font_name: str) -> str | None:
    import glob
    search_dirs = [
        "/System/Library/Fonts",
        "/Library/Fonts",
        str(Path.home() / "Library/Fonts"),
        "/System/Library/Fonts/Supplemental",
    ]
    for d in search_dirs:
        for ext in ("ttf", "ttc", "otf"):
            matches = glob.glob(f"{d}/**/*{font_name}*.{ext}", recursive=True)
            if matches:
                return matches[0]
            matches = glob.glob(f"{d}/**/*{font_name.replace(' ', '')}*.{ext}", recursive=True)
            if matches:
                return matches[0]
    return None


def _load_font(font_name: str, font_size: int) -> ImageFont.FreeTypeFont:
    font_path = _find_font(font_name)
    if font_path:
        try:
            return ImageFont.truetype(font_path, font_size)
        except (OSError, IOError):
            pass
    for path in _FONT_FALLBACKS:
        try:
            return ImageFont.truetype(path, font_size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default(size=font_size)


def _wrap_text(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int
) -> str:
    lines: list[str] = []
    current_line = ""
    for char in text:
        test_line = current_line + char
        bbox = draw.textbbox((0, 0), test_line, font=font)
        if bbox[2] - bbox[0] > max_width and current_line:
            lines.append(current_line)
            current_line = char
        else:
            current_line = test_line
    if current_line:
        lines.append(current_line)
    return "\n".join(lines)


def _render_frosted_subtitle(
    text: str,
    width: int,
    height: int,
    font: ImageFont.FreeTypeFont,
    rect_y_start: int,
    rect_y_end: int,
    margin_x: int = 20,
    radius: int = 18,
) -> Image.Image:
    """Render a frosted rounded rectangle with Vietnamese text inside."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # --- Frosted rounded rectangle ---
    rect = [margin_x, rect_y_start, width - margin_x, rect_y_end]
    draw.rounded_rectangle(rect, radius=radius, fill=(255, 255, 255, 255))

    # Soften edges
    alpha = img.split()[3]
    alpha = alpha.filter(ImageFilter.GaussianBlur(radius=2))
    img.putalpha(alpha)
    draw = ImageDraw.Draw(img)

    # --- Vietnamese text: fixed padding from bar edges, stable position ---
    inner_pad = 18  # padding from bar left/right edges
    text_left = margin_x + inner_pad
    text_right = width - margin_x - inner_pad
    max_text_width = text_right - text_left

    wrapped = _wrap_text(draw, text, font, max_text_width)

    bbox = draw.textbbox((0, 0), wrapped, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    # Horizontally centered within bar
    x = margin_x + (width - 2 * margin_x - text_w) // 2
    # Vertically: slight upward bias from center
    y = (rect_y_start + rect_y_end - text_h) // 2 - 4

    draw.text((x, y), wrapped, font=font, fill=(30, 30, 30, 240))

    return img


def run_burn(
    video_path: Path,
    srt_path: Path,
    output_path: Path,
    mode: str = "overlay",
    font: str = "Arial Unicode",
    font_size: int = 18,
    margin_v: int = 120,
    cover_y_start: int | None = None,
    cover_y_end: int | None = None,
) -> Path:
    """Burn subtitles into video."""
    if mode == "inpaint":
        raise NotImplementedError("Inpaint mode not yet implemented.")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    subtitles = parse_srt(srt_path)
    if not subtitles:
        raise RuntimeError("No subtitles found in SRT file")

    info = _get_video_info(video_path)
    w, h = info["width"], info["height"]
    console.print(f"[blue]Video:[/] {w}x{h} @ {info['fps']:.1f}fps, {info['duration']:.1f}s")

    # Rounded rect region: covers Chinese text + fits Vietnamese text
    if cover_y_start is None:
        cover_y_start = int(h * 0.735)
    if cover_y_end is None:
        cover_y_end = int(h * 0.82)

    console.print(f"[blue]Frosted rect:[/] y={cover_y_start}-{cover_y_end} ({cover_y_end - cover_y_start}px)")

    loaded_font = _load_font(font, font_size)
    console.print(f"[blue]Font:[/] {loaded_font.getname()}")

    with tempfile.TemporaryDirectory(prefix="vt_burn_") as tmpdir:
        tmpdir_path = Path(tmpdir)

        # Render subtitle overlay PNGs
        console.print("[bold blue]Rendering subtitle frames...[/]")
        sub_images: dict[int, Path] = {}
        for sub in subtitles:
            img = _render_frosted_subtitle(
                sub.content, w, h, loaded_font,
                cover_y_start, cover_y_end,
            )
            img_path = tmpdir_path / f"sub_{sub.index:04d}.png"
            img.save(img_path)
            sub_images[sub.index] = img_path

        # Build ffmpeg command
        inputs = ["-i", str(video_path)]
        for sub in subtitles:
            inputs.extend(["-i", str(sub_images[sub.index])])

        n = len(subtitles)
        filter_parts = []
        filter_parts.append("[0:v]format=rgba[base]")
        prev = "[base]"
        for i, sub in enumerate(subtitles):
            start = sub.start.total_seconds()
            end = sub.end.total_seconds()
            out_label = f"[v{i}]"
            filter_parts.append(
                f"{prev}[{i+1}:v]overlay=0:0:format=auto"
                f":enable='between(t,{start:.3f},{end:.3f})'{out_label}"
            )
            prev = out_label
        filter_parts.append(f"{prev}format=yuv420p[vout]")
        filtergraph = ";".join(filter_parts)

        cmd = [
            "ffmpeg", "-y",
            *inputs,
            "-filter_complex", filtergraph,
            "-map", "[vout]",
            "-map", "0:a",
            "-c:v", "libx264", "-crf", "20", "-preset", "medium",
            "-c:a", "copy",
            str(output_path),
        ]

        console.print(f"[bold blue]Burning {n} subtitles...[/]")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg burn failed:\n{result.stderr}")

    console.print(f"[green]✓[/] Video saved: {output_path}")
    return output_path
