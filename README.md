# Automatic stabilized camera panorama + YOLO

Put fixed-camera recordings in `inputs/` as `cam-1.mp4`, `cam-2.mp4`, `cam-3.mp4`, etc. Download names such as `cam-01-<hex-id>.mp4` also work. Use one file per slot; remove old duplicates. The largest slot must view the left side. The pipeline discovers 1–10 sources, accepts landscape/portrait and differing sizes/FPS, and uses their common readable duration. Sources must start at the same real-world time.

Run from the project folder:

```powershell
.\AutoBoxes.cmd
# or
.\.venv\Scripts\python.exe auto_boxes.py --stitch
```

This automatically analyzes the sources, generates `panorama.mp4`, then runs YOLO World for people, bicycles, cars and motorcycles and writes `boxes.mp4` and `boxes.csv`. Every run gets a new folder under `outputs/boxes/`. The console prints its path. The panorama report records inferred alignments, crop, frame count and stabilization acceptance. Existing outputs are preserved.

```powershell
# Short end-to-end check (source motion is still analyzed across the full recordings)
.\.venv\Scripts\python.exe auto_boxes.py --stitch --seconds 2
# Another input directory
.\.venv\Scripts\python.exe auto_boxes.py --stitch --input-dir D:\Recordings
# Detection on an existing video, without stitching
.\AutoBoxes.cmd D:\Videos\example.mp4
# Panorama only, generated in a new outputs/automatic/run-* folder
.\.venv\Scripts\python.exe main.py
# Tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## How automatic processing works

`automatic_panorama.py` measures the actual readable frame range, builds temporal reference images, estimates each camera's movement with forward/backward optical flow, and smooths/interpolates the motion. It automatically matches adjacent camera views with SIFT and robust fitting. Bright neutral marking-edge correspondences strengthen the fit when available; a similarity transform is preferred when it fits well enough to avoid unnecessary distortion. Unreliable or degenerate fits are rejected.

Overlap samples determine bounded, fixed Lab brightness/color corrections. A fixed content-aware seam avoids strong structural edges; a narrow fade blends each cut. A conservative coverage mask across measured motions determines an inner rectangular crop. Output is 30 FPS, without audio. Alignment works at a maximum reference dimension of 800 pixels, so the output may be smaller than source resolution; it is not artificially enlarged. Use `--analysis-size 1280` (up to 1920) on `main.py` or `auto_boxes.py --stitch` for a larger working/output resolution, at higher memory and CPU cost. YOLO runs on the generated panorama, not on manually edited footage.

No matrices, click points, color patches, source dimensions or movement keyframes for a particular recording are loaded by the automatic path. Old `configs/` files are only used by the optional legacy path: `python main.py --legacy ...`.

## Practical limits

- This is for a stationary camera rig with mild shake and sufficiently textured shared views. Adjacent views need meaningful overlap. Large pans, scene cuts, severe blur, very narrow overlap or inconsistent camera order can fail with an error.
- Starts must already be synchronized. Different frame rates are sampled by timestamps, but automatic audio synchronization and clock-drift correction are not implemented.
- Aligning a ground plane cannot make trees, buildings, vehicles and people at different depths all coincide. Some visible seams, stretched objects or duplicate/missing people near seams may remain. Exact parking-line continuity is not guaranteed; the code reports marking evidence rather than inventing points.
- Seams are fixed for temporal stability. They do not dynamically track and route around every moving person. Detection boxes do not repair a person lost at a seam. Do not use the result to count unique vehicles or people.
- Crop safety is estimated from sampled camera motion with a margin; extreme motion between samples may still expose an edge. Cropping can remove a substantial portion of a source view. There is no generative fill.
- Exposure changes during capture, rolling shutter, lens distortion and severe parallax are not fully corrected. Lock focus, exposure and white balance when possible.
- A small unreadable tail is reported and excluded; large truncation, invalid timestamps and empty sources are rejected. Processing is CPU-based and can take longer than the video.

## Environment

Core dependencies are in `requirements.txt`. YOLO dependencies are in `requirements-yolo.txt`. Supply trusted local weights at `models/yolov8s-worldv2.pt`. `auto_boxes.py` reuses `.yolo-python` / existing virtual environments and can install a dedicated detection environment if missing. No footage is uploaded by this local pipeline. Keep inputs, models and outputs out of Git.


## Matching diagnostics and small unreadable tails

Alignment uses sharp reference frames rather than an unregistered temporal median. Matching is performed at at least 1280 pixels along the longest side, independently of the panorama working resolution. Three sampled frame pairs are stabilized into common reference coordinates. Features must match mutually in both directions; models must have sufficient inliers, coverage in both images, actual overlap and temporal agreement from at least two samples. Invalid, disjoint and temporally inconsistent models are rejected. No synthetic transform or hard-coded calibration is substituted on failure. Slot order is checked geometrically; rename/reorder sources only when they really were assigned in the wrong physical order.

Use `--input-dir` to test another room without replacing `inputs`. A low feature count means the matcher could not establish overlap; it does not by itself prove that overlap is absent. The report includes accepted sample, inliers, overlap and temporal agreement, plus source timing diagnostics on new runs.

Small unreadable tails (for example 1834 reported / 1833 readable or 908 reported / 904 readable) are warned about and excluded using decoded timestamps. They are separate from feature matching. The code does not pad the missing tail or claim to repair it; large truncation remains an error.
