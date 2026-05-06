# vid-translate

CLI tool dịch video tiếng Trung sang tiếng Việt với subtitle burn-in. Tối ưu cho Apple Silicon (M-series).

## Quick Start

```bash
# Install
cd vid-translate
uv sync

# Run full pipeline
uv run vid-translate pipeline input.mp4 --backend claude --mode overlay

# Output: ./output/<video_name>/final.mp4
```

## Commands

| Command | Description |
|---------|-------------|
| `transcribe` | Transcribe audio tiếng Trung → file `.srt` (dùng mlx-whisper) |
| `translate` | Dịch file `.srt` Trung → Việt |
| `burn` | Burn subtitle Việt vào video bằng ffmpeg |
| `pipeline` | Chạy cả 3 bước trên |

## Translation Backends

| Backend | Flag | Ưu điểm | Nhược điểm |
|---------|------|---------|------------|
| `nllb` (default) | `--backend nllb` | Offline, free, chạy trên MPS | Chất lượng trung bình |
| `claude` | `--backend claude` | Chất lượng tốt nhất, hiểu context | Cần API key, tốn phí |
| `google` | `--backend google` | Free, không cần setup | Cần internet, kém ổn định |

Dùng `claude` backend cần set: `export ANTHROPIC_API_KEY=sk-...`

## Troubleshooting

- **Metal not available**: Kiểm tra `python -c "import torch; print(torch.backends.mps.is_available())"` — nếu False, NLLB sẽ chạy trên CPU (chậm hơn).
- **Model download lỗi**: Kiểm tra kết nối internet. Model cache ở `~/.cache/huggingface/`.
- **Font tiếng Việt vỡ**: Dùng `--font "PingFang SC"` (mặc định, có sẵn trên Mac). Nếu vẫn lỗi, thử `--font "Arial Unicode MS"`.
- **ffmpeg not found**: `brew install ffmpeg`
