"""Run detection on a video or stitch three cameras first."""
import argparse
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STABLE = ROOT / "output1/panorama_stabilized_source.mp4"
MODEL = ROOT / "models/yolov8s-worldv2.pt"


def environment(name):
    return ROOT / name / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def detector_python(has_core):
    local = ROOT / ".yolo-python"
    candidates = [environment(".venv-yolo"), Path(sys.executable), environment(".venv")]
    if local.exists():
        candidates.insert(0, Path(local.read_text(encoding="utf-8-sig").strip()))
    for python in dict.fromkeys(candidates):
        modules = ("torch", "ultralytics", "cv2")
        if not has_core:
            modules += ("imageio_ffmpeg",)
        if python.is_file() and subprocess.run(
            [python, "-c", "from importlib.util import find_spec as f; "
             f"exit(int(not all(f(m) for m in {modules!r})))"]
        ).returncode == 0:
            return python

    python = environment(".venv-yolo")
    print("Installing YOLO dependencies in .venv-yolo ...", flush=True)
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", ROOT / ".venv-yolo"], check=True)
    subprocess.run([python, "-m", "pip", "install", "-r", ROOT / "requirements-yolo.txt"], check=True)
    return python


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("video", nargs="?", type=Path, help="Existing video")
    source.add_argument("--stitch", action="store_true", help="Build a new panorama first")
    parser.add_argument("--input-dir", type=Path, default=ROOT / "inputs")
    parser.add_argument("--analysis-size", type=int, default=800)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--classes", default="0,1,2,3")
    parser.add_argument("--confidence", type=float, default=0.25)
    args = parser.parse_args()
    args.stitch = args.stitch or args.video is None
    if args.seconds is not None and not 0 < args.seconds < float("inf"):
        parser.error("Expected a positive finite duration")
    if not 0 <= args.confidence <= 1:
        parser.error("Expected confidence in [0, 1]")
    video = args.video or (STABLE if STABLE.is_file() else ROOT / "outputs/panorama.mp4")
    if not args.stitch and not video.is_file():
        parser.error(f"Missing {video}. Supply a video or use --stitch.")
    if not args.model.is_file():
        parser.error(f"Missing local weights at {args.model}. Supply --model.")
    core = environment(".venv")
    has_core = core.is_file() and subprocess.run(
        [core, "-c", "import imageio_ffmpeg, cv2, numpy"], stderr=subprocess.DEVNULL
    ).returncode == 0
    detector = detector_python(has_core)
    if not has_core:
        core = detector
    ffmpeg = subprocess.check_output(
        [core, "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        text=True
    ).strip()
    folder = ROOT / "outputs/boxes"
    folder.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=folder))
    print(f"Output folder: {run}", flush=True)
    duration = ["--seconds", str(args.seconds)] if args.seconds else []
    if args.stitch:
        video = run / "panorama.mp4"
        subprocess.run([core, "automatic_panorama.py", "--input-dir", args.input_dir, "--analysis-size", str(args.analysis_size), "--output", video, "--preview", run / "preview.jpg",
                        *duration], cwd=ROOT, check=True)
        duration = []
    print(f"Detecting objects in {video}", flush=True)
    subprocess.run([detector, ROOT / "main_yolo.py", "--input", video.resolve(),
                    "--output", run / "boxes.mp4", "--model", args.model.resolve(),
                    "--classes", args.classes, "--confidence", str(args.confidence), *duration],
                   env={**os.environ, "IMAGEIO_FFMPEG_EXE": ffmpeg}, check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
