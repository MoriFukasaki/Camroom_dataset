# Ghép panorama ba camera và vẽ bounding box tự động

Ghép video theo thứ tự **Cam 3 → Cam 2 → Cam 1**, hoặc nhận diện trực tiếp trên video đã ổn định. YOLO World vẽ khung, tên lớp và độ tin cậy trên từng khung hình, đồng thời ghi tọa độ vào CSV.

## Chạy trên Windows

1. Chuẩn bị Python (đã chạy với Python 3.14 trên Windows) và đặt trọng số YOLO World được phép sử dụng tại `models/yolov8s-worldv2.pt`.
2. Kéo một video vào **AutoBoxes.cmd**. Có thể nhấp đúp để dùng `output1/panorama_stabilized_source.mp4` nếu có, sau đó mới đến `outputs/panorama.mp4`.
3. Mở thư mục mới trong `outputs/boxes/` để xem `boxes.mp4` và `boxes.csv`. Mỗi lần chạy có thư mục riêng.

Chương trình dùng lại môi trường đã có. Khi thiếu thư viện, lần đầu có thể tải các gói Python lớn vào môi trường riêng `.venv-yolo`. Cần Internet cho bước cài đặt này. Video và trọng số do người dùng cung cấp cục bộ. [Chi tiết cài đặt và lựa chọn lớp](README_YOLO.md).

## Ghép rồi nhận diện

Đặt ba video 1920×1080 đúng bộ hiệu chuẩn tại `inputs/cam-3.mp4`, `inputs/cam-2.mp4`, `inputs/cam-1.mp4`. Bộ mẫu dùng tên `Cam 1.mp4`, `Cam 2.mp4`, `Cam 3.mp4` cũng được hỗ trợ. Chạy các lệnh bên dưới từ thư mục `legacy/` bằng PowerShell. Bỏ `--seconds 1` để chạy toàn bộ.

```powershell
.\AutoBoxes.cmd --stitch --seconds 1
```

Luồng này lưu thêm `panorama.mp4` và `preview.jpg`. Trên hệ điều hành khác dùng `python auto_boxes.py --stitch --seconds 1`.

```text
Cam 3, 2, 1 → chọn timestamp gần nhất ở 30 fps → cân màu Lab
            → căn theo Cam 2 → chiếu và ghép → panorama 2080×780
Video có sẵn hoặc panorama vừa ghép → YOLO World → MP4 + CSV
```

## Chỉ ghép panorama

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --seconds 1 --output outputs/demo.mp4 --preview outputs/demo.jpg
```

Dùng tên đích mới cho cả video và ảnh. Xem `python main.py --help` để thay đường dẫn, mẫu tên camera, cấu hình và keyframe. FFmpeg đi kèm imageio-ffmpeg cần hỗ trợ libx264.

## Kiểm tra và giới hạn

Với ba nguồn đủ dài, lệnh thử một giây tạo 30 khung hình. Kiểm tra thứ tự camera, đường nối và vị trí box so với CSV. Mỗi dòng là một phát hiện, một đối tượng có thể xuất hiện ở nhiều dòng. Video xuất không có âm thanh.

`configs/panorama.json` mô tả phép chiếu, vùng màu, đường ghép và vùng đối chiếu. `configs/motion_keyframes.json` cung cấp các mốc chuyển động. Chương trình nội suy và dùng tương quan pha để hiệu chỉnh từng khung hình theo Cam 2. Vật thể ngoài mặt sân có thể lệch tại đường nối. Khi đổi góc quay hoặc bản ghi cần đo lại cấu hình. Bước ổn định toàn cảnh riêng của video có sẵn không nằm trong mã nguồn này.

## Chia sẻ

Dự án chưa có giấy phép phân phối. Xác nhận quyền chia sẻ mã nguồn và dữ liệu hiệu chuẩn trước khi công bố. Không đưa video, ảnh, CSV, trọng số, cấu hình máy hoặc bản sao lưu vào Git. Kiểm tra điều khoản của từng thư viện và model trước khi phân phối.
