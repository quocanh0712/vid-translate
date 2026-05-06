"""Streamlit web app for vid-translate pipeline."""

import threading
import traceback
from pathlib import Path

import streamlit as st

st.set_page_config(
    page_title="vid-translate",
    page_icon="🎬",
    layout="wide",
)

# --- Thread-safe shared state (survives across reruns via st.session_state) ---
# We use a plain dict stored in session_state as the bridge between thread and UI.
# The thread writes to it, the UI reads from it.
if "_shared" not in st.session_state:
    st.session_state["_shared"] = {
        "status": "idle",  # idle | running | done | error
        "step": "",
        "step_num": 0,
        "error": None,
        "logs": [],
        "original_srt": None,
        "vietnamese_srt": None,
        "final_video": None,
    }

shared = st.session_state["_shared"]

# Other session state
for k, v in {"input_video": None, "output_dir": None}.items():
    if k not in st.session_state:
        st.session_state[k] = v


def log(msg: str):
    """Thread-safe log append."""
    shared["logs"].append(msg)


def run_pipeline_thread(
    video_path: Path, output_dir: Path, backend: str, font_size: int
):
    """Run the full pipeline in a background thread."""
    try:
        shared["status"] = "running"
        shared["logs"] = []
        log("Pipeline started")

        # Redirect rich consoles to capture output
        import io
        from rich.console import Console

        class LogWriter(io.TextIOBase):
            def write(self, text):
                if text.strip():
                    log(text.strip())
                return len(text)

        log_writer = LogWriter()
        log_console = Console(file=log_writer, highlight=False, markup=False, no_color=True)

        from vid_translate import burn, transcribe, translate
        from vid_translate.burn import run_burn
        from vid_translate.transcribe import run_transcribe
        from vid_translate.translate import run_translate

        burn.console = log_console
        transcribe.console = log_console
        translate.console = log_console

        output_dir.mkdir(parents=True, exist_ok=True)
        original_srt = output_dir / "original.srt"
        vietnamese_srt = output_dir / "vietnamese.srt"
        final_video = output_dir / "final.mp4"

        # Step 1: Transcribe
        shared["step"] = "Transcribing audio (Chinese)..."
        shared["step_num"] = 1
        log("▶ Step 1/3: Extracting audio & transcribing...")
        run_transcribe(video_path, original_srt)
        shared["original_srt"] = str(original_srt)
        log("✓ Transcription complete")

        # Step 2: Translate
        shared["step"] = f"Translating to Vietnamese ({backend})..."
        shared["step_num"] = 2
        log(f"▶ Step 2/3: Translating with {backend}...")
        run_translate(original_srt, vietnamese_srt, backend=backend)
        shared["vietnamese_srt"] = str(vietnamese_srt)
        log("✓ Translation complete")

        # Step 3: Burn
        shared["step"] = "Burning subtitles into video..."
        shared["step_num"] = 3
        log("▶ Step 3/3: Rendering subtitles & encoding video...")
        run_burn(video_path, vietnamese_srt, final_video, font_size=font_size)
        shared["final_video"] = str(final_video)
        log("✓ Video saved")

        shared["status"] = "done"
        shared["step"] = "Complete!"
        log("🎉 Pipeline finished successfully!")

    except Exception as e:
        shared["error"] = f"{e}\n\n{traceback.format_exc()}"
        shared["status"] = "error"
        log(f"✗ Error: {e}")


# ==================== SIDEBAR ====================
with st.sidebar:
    st.title("🎬 vid-translate")
    st.caption("Chinese → Vietnamese video translation")
    st.divider()

    # --- Video input ---
    st.subheader("Video Input")
    input_mode = st.radio(
        "Source", ["Local file path", "Upload"], horizontal=True, label_visibility="collapsed"
    )

    video_path = None
    if input_mode == "Local file path":
        local_path = st.text_input("File path", placeholder="/Users/.../video.mp4")
        if local_path and Path(local_path).exists():
            video_path = Path(local_path)
        elif local_path:
            st.error("File not found")
    else:
        uploaded = st.file_uploader("Upload video", type=["mp4", "mov", "avi"])
        if uploaded:
            if st.session_state.get("_uploaded_name") != uploaded.name:
                import tempfile
                tmp_dir = Path(tempfile.mkdtemp(prefix="vt_upload_"))
                tmp_path = tmp_dir / uploaded.name
                tmp_path.write_bytes(uploaded.read())
                st.session_state["_uploaded_name"] = uploaded.name
                st.session_state["_uploaded_path"] = str(tmp_path)
            video_path = Path(st.session_state["_uploaded_path"])

    st.divider()

    # --- Settings ---
    st.subheader("Settings")
    backend = st.selectbox(
        "Translation backend",
        ["google", "claude", "nllb"],
        help="google: free | claude: best quality, needs API key | nllb: offline",
    )
    if backend == "claude":
        import os
        if not os.environ.get("ANTHROPIC_API_KEY"):
            st.warning("Set `ANTHROPIC_API_KEY` env var before running")

    font_size = st.slider("Font size", 12, 32, 18)
    st.divider()

    # --- Run / Reset buttons ---
    is_running = shared["status"] == "running"

    if st.button(
        "🚀 Run Pipeline",
        disabled=is_running or video_path is None,
        use_container_width=True,
        type="primary",
    ):
        output_dir = Path("./output") / video_path.stem
        st.session_state["input_video"] = str(video_path)
        st.session_state["output_dir"] = str(output_dir)

        # Reset shared state
        shared.update({
            "status": "running", "step": "Starting...", "step_num": 0,
            "error": None, "logs": [], "original_srt": None,
            "vietnamese_srt": None, "final_video": None,
        })

        thread = threading.Thread(
            target=run_pipeline_thread,
            args=(video_path, output_dir, backend, font_size),
            daemon=True,
        )
        thread.start()
        st.rerun()

    if st.button("🔄 Reset", use_container_width=True):
        shared.update({
            "status": "idle", "step": "", "step_num": 0,
            "error": None, "logs": [], "original_srt": None,
            "vietnamese_srt": None, "final_video": None,
        })
        st.rerun()


# ==================== MAIN AREA ====================
status = shared["status"]


@st.fragment(run_every=2 if status == "running" else None)
def progress_panel():
    s = shared["status"]
    step_n = shared["step_num"]
    step_text = shared["step"]
    logs = shared["logs"]

    if s == "idle":
        st.info("Select a video and click **Run Pipeline** to start.", icon="👈")
        return

    if s == "running":
        st.progress(step_n / 3, text=f"Step {step_n}/3: {step_text}")
    elif s == "done":
        st.success("Pipeline complete!", icon="✅")
        # Trigger full page rerun to show results section
        if status == "running":
            st.rerun(scope="app")
    elif s == "error":
        st.error("Pipeline failed", icon="❌")
        if status == "running":
            st.rerun(scope="app")

    # Always show log box when pipeline has been triggered
    with st.expander("📋 Pipeline logs", expanded=s in ("running", "error")):
        if logs:
            st.code("\n".join(logs[-80:]), language=None)
        else:
            st.caption("Waiting for output...")


progress_panel()


# --- Results section ---
if status == "done":
    st.divider()

    # Video preview
    st.subheader("Preview")
    col1, col2 = st.columns(2)
    input_video = st.session_state.get("input_video")
    final_video = shared.get("final_video")

    with col1:
        st.caption("Original")
        if input_video and Path(input_video).exists():
            st.video(input_video)
    with col2:
        st.caption("Translated")
        if final_video and Path(final_video).exists():
            st.video(final_video)

    st.divider()

    # --- Subtitle Editor ---
    st.subheader("Subtitles Editor")
    st.caption("Edit Vietnamese text, then click **Re-burn Video** to apply.")

    original_srt = shared.get("original_srt")
    vietnamese_srt = shared.get("vietnamese_srt")

    if original_srt and vietnamese_srt:
        original_srt_path = Path(original_srt)
        vietnamese_srt_path = Path(vietnamese_srt)

        if original_srt_path.exists() and vietnamese_srt_path.exists():
            import srt as srt_lib
            cn_subs = list(srt_lib.parse(original_srt_path.read_text(encoding="utf-8")))
            vi_subs = list(srt_lib.parse(vietnamese_srt_path.read_text(encoding="utf-8")))

            # Header row
            col_h1, col_h2, col_h3 = st.columns([1, 3.5, 3.5])
            with col_h1:
                st.markdown("**Time**")
            with col_h2:
                st.markdown("**Chinese (original)**")
            with col_h3:
                st.markdown("**Vietnamese (editable)**")

            edited_texts = []
            for cn, vi in zip(cn_subs, vi_subs):
                start = str(cn.start).split(".")[0]
                end = str(cn.end).split(".")[0]
                # Estimate height based on text length
                row_h = max(68, 34 + 20 * (len(vi.content) // 30))
                col_time, col_cn, col_vi = st.columns([1, 3.5, 3.5])
                with col_time:
                    st.caption(f"#{cn.index}")
                    st.caption(f"{start}")
                    st.caption(f"{end}")
                with col_cn:
                    st.text_area(
                        "CN", cn.content, disabled=True, height=row_h,
                        key=f"cn_{cn.index}", label_visibility="collapsed",
                    )
                with col_vi:
                    new_text = st.text_area(
                        "VI", vi.content, height=row_h,
                        key=f"vi_{vi.index}", label_visibility="collapsed",
                    )
                    edited_texts.append(new_text)

            st.divider()
            reburn_col1, reburn_col2, _ = st.columns([1, 1, 2])
            with reburn_col1:
                if st.button("🔥 Re-burn Video", type="primary", use_container_width=True):
                    from vid_translate.srt_utils import replace_content, write_srt
                    from vid_translate.burn import run_burn

                    new_subs = replace_content(vi_subs, edited_texts)
                    write_srt(new_subs, vietnamese_srt_path)

                    input_video_path = Path(st.session_state["input_video"])
                    final_path = Path(st.session_state["output_dir"]) / "final.mp4"

                    with st.spinner("Re-burning subtitles..."):
                        run_burn(input_video_path, vietnamese_srt_path, final_path, font_size=font_size)

                    shared["final_video"] = str(final_path)
                    st.success("Video updated!")
                    st.rerun()

            with reburn_col2:
                if st.button("↩️ Reset translations", use_container_width=True):
                    st.rerun()

    st.divider()

    # Downloads
    st.subheader("Download")
    col_d1, col_d2, col_d3 = st.columns(3)
    with col_d1:
        if original_srt and Path(original_srt).exists():
            st.download_button(
                "📝 Chinese SRT",
                Path(original_srt).read_text(encoding="utf-8"),
                file_name="original.srt", use_container_width=True,
            )
    with col_d2:
        if vietnamese_srt and Path(vietnamese_srt).exists():
            st.download_button(
                "📝 Vietnamese SRT",
                Path(vietnamese_srt).read_text(encoding="utf-8"),
                file_name="vietnamese.srt", use_container_width=True,
            )
    with col_d3:
        if final_video and Path(final_video).exists():
            st.download_button(
                "🎬 Final Video",
                Path(final_video).read_bytes(),
                file_name="final.mp4", mime="video/mp4",
                use_container_width=True,
            )

elif status == "idle" and video_path:
    st.divider()
    st.subheader("Input Preview")
    st.video(str(video_path))
