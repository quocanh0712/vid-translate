"""SRT file parsing and writing utilities."""

from pathlib import Path

import srt


def parse_srt(path: Path) -> list[srt.Subtitle]:
    """Parse an SRT file and return a list of Subtitle objects."""
    text = path.read_text(encoding="utf-8")
    return list(srt.parse(text))


def write_srt(subtitles: list[srt.Subtitle], path: Path) -> None:
    """Write a list of Subtitle objects to an SRT file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(srt.compose(subtitles), encoding="utf-8")


def replace_content(
    subtitles: list[srt.Subtitle], translations: list[str]
) -> list[srt.Subtitle]:
    """Replace subtitle content with translations, keeping timestamps intact."""
    if len(subtitles) != len(translations):
        raise ValueError(
            f"Mismatch: {len(subtitles)} subtitles vs {len(translations)} translations"
        )
    result = []
    for sub, trans in zip(subtitles, translations):
        result.append(
            srt.Subtitle(
                index=sub.index,
                start=sub.start,
                end=sub.end,
                content=trans,
                proprietary=sub.proprietary,
            )
        )
    return result
