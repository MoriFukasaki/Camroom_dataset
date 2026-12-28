> Default behavior updated: running AutoBoxes.cmd without a video now automatically stitches the current inputs before detection. Supply an explicit video path to detect an existing video. The automatic path does not use configs/panorama.json or motion_keyframes.json. See README.md.

# Nhận diện trên video

Chạy từ thư mục dự án. Mặc định dùng CPU, kích thước suy luận 960, ngưỡng 0.25 và các lớp người, xe đạp, ô tô, xe máy (0–3).

```powershell
.\AutoBoxes.cmd "D:\Videos\example.mp4" --seconds 1
.\AutoBoxes.cmd --classes 0 --confidence 0.4
.\AutoBoxes.cmd --stitch --classes all
```

Có thể thay `.\AutoBoxes.cmd` bằng `python auto_boxes.py`. Dùng `--model` để chỉ định tệp YOLO World cục bộ đáng tin cậy. Xem [YOLO World](https://docs.ultralytics.com/models/yolo-world/) và [điều khoản Ultralytics](https://www.ultralytics.com/license).

## Môi trường

Trình chạy tìm Python trong tệp riêng `.yolo-python` (một dòng đường dẫn đến trình thông dịch), `.venv-yolo`, môi trường hiện tại và `.venv`. Khi cần, nó tạo môi trường và cài các gói trong `requirements-yolo.txt`. Có thể chuẩn bị thủ công như sau.

```powershell
python -m venv .venv-yolo
.\.venv-yolo\Scripts\python.exe -m pip install -r requirements-yolo.txt
.\.venv-yolo\Scripts\python.exe main_yolo.py --input outputs/panorama.mp4 --output outputs/demo_boxes.mp4 --seconds 1
```

Lệnh trực tiếp hỗ trợ thêm `--threads` và `--image-size`. Chọn đích MP4 và CSV chưa tồn tại. FFmpeg lấy từ IMAGEIO_FFMPEG_EXE, PATH hoặc imageio-ffmpeg.

CSV ghi frame từ 0, thời gian tính theo FPS, ID lớp, tên lớp, độ tin cậy và hai góc (x1, y1), (x2, y2) theo pixel trên video đầu vào. Dùng video có tốc độ khung hình cố định và kích thước chẵn để thời gian và mã hóa H.264 chính xác.
