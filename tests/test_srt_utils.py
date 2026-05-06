"""Tests for SRT utilities."""

from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import pytest
import srt

from vid_translate.srt_utils import parse_srt, replace_content, write_srt

SAMPLE_SRT = """\
1
00:00:01,000 --> 00:00:03,000
你好世界

2
00:00:04,000 --> 00:00:06,500
这是测试

3
00:00:07,000 --> 00:00:10,000
谢谢大家
"""


@pytest.fixture
def sample_srt_file(tmp_path: Path) -> Path:
    p = tmp_path / "test.srt"
    p.write_text(SAMPLE_SRT, encoding="utf-8")
    return p


def test_parse_srt(sample_srt_file: Path):
    subs = parse_srt(sample_srt_file)
    assert len(subs) == 3
    assert subs[0].content == "你好世界"
    assert subs[1].start == timedelta(seconds=4)
    assert subs[2].end == timedelta(seconds=10)


def test_write_srt(tmp_path: Path):
    subs = [
        srt.Subtitle(index=1, start=timedelta(seconds=1), end=timedelta(seconds=2), content="Hello"),
        srt.Subtitle(index=2, start=timedelta(seconds=3), end=timedelta(seconds=4), content="World"),
    ]
    out = tmp_path / "output.srt"
    write_srt(subs, out)
    assert out.exists()

    parsed = parse_srt(out)
    assert len(parsed) == 2
    assert parsed[0].content == "Hello"
    assert parsed[1].content == "World"


def test_write_srt_creates_parent_dirs(tmp_path: Path):
    out = tmp_path / "a" / "b" / "c" / "output.srt"
    subs = [srt.Subtitle(index=1, start=timedelta(0), end=timedelta(seconds=1), content="test")]
    write_srt(subs, out)
    assert out.exists()


def test_replace_content(sample_srt_file: Path):
    subs = parse_srt(sample_srt_file)
    translations = ["Xin chào thế giới", "Đây là bài test", "Cảm ơn mọi người"]
    result = replace_content(subs, translations)

    assert len(result) == 3
    assert result[0].content == "Xin chào thế giới"
    assert result[1].content == "Đây là bài test"
    assert result[2].content == "Cảm ơn mọi người"

    # Timestamps preserved
    assert result[0].start == subs[0].start
    assert result[0].end == subs[0].end
    assert result[2].start == subs[2].start


def test_replace_content_mismatch(sample_srt_file: Path):
    subs = parse_srt(sample_srt_file)
    with pytest.raises(ValueError, match="Mismatch"):
        replace_content(subs, ["only one"])


def test_roundtrip(tmp_path: Path):
    """Write and re-read SRT to verify no data loss."""
    original = [
        srt.Subtitle(
            index=i,
            start=timedelta(seconds=i * 3),
            end=timedelta(seconds=i * 3 + 2, milliseconds=500),
            content=f"Line {i}",
        )
        for i in range(1, 6)
    ]
    path = tmp_path / "roundtrip.srt"
    write_srt(original, path)
    parsed = parse_srt(path)

    assert len(parsed) == len(original)
    for orig, p in zip(original, parsed):
        assert orig.content == p.content
        assert orig.start == p.start
        assert orig.end == p.end
