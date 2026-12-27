# CamRoom · Quay ba camera, ghép panorama và nhận diện bằng YOLO

CamRoom tự xử lý video **sau khi cả ba bản gốc đã tải lên thành công**. Người dùng chuẩn bị nguồn và bắt đầu lượt quay hoặc nhập tệp. Nếu căn camera thành công, hệ thống ghép video, vẽ bounding box và trả MP4 về phòng mà không cần chạy thêm lệnh cho từng lượt. Ảnh xem trước trong phòng chưa có kết quả YOLO trực tiếp.

## Phần nào tự động, phần nào cần thao tác?

| Giai đoạn | Người dùng hoặc người vận hành | Hệ thống tự làm |
| --- | --- | --- |
| Chuẩn bị máy xử lý | Cài thư viện, đặt model, cấu hình kết nối và bật worker. Giữ máy hoạt động khi có tác vụ. | Worker tìm việc trong hàng đợi và xử lý lần lượt. |
| Quay bằng camera | Tạo phòng 3 camera, cấp quyền, đặt CAM 3 trái, CAM 2 giữa, CAM 1 phải. Từng máy bấm **Sẵn sàng**. Admin bắt đầu và dừng quay. | Các máy nhận lệnh chung, ghi bản gốc trên thiết bị và tải lên sau khi dừng nếu không hoãn upload. |
| Hoặc nhập video có sẵn | Admin chọn ba tệp, kiểm tra góc quay và thời điểm bắt đầu, xác nhận rồi bấm **Upload và ghép + YOLO**. | Web kiểm tra tên, định dạng, tạo ảnh xem trước và gửi từng video lên máy chủ. |
| Đồng bộ và căn camera | Bố trí máy cố định, có vùng nhìn chung. Với tệp nhập, cắt cho khớp thời điểm trước khi gửi nếu cần. | Bản quay trong phòng dùng mốc bắt đầu và timestamp. Tệp nhập bắt đầu từ giây 0. Worker lấy đoạn chung và thử căn hai bên theo CAM 2. |
| Ghép và nhận diện | Chỉ cần can thiệp nếu căn thất bại hoặc muốn thay đổi cấu hình YOLO. | Cân màu, chọn đường nối, cắt viền, chạy YOLO trên từng khung panorama, vẽ nhãn và mã hóa MP4 không âm thanh. |
| Nhận kết quả | Admin kiểm tra đường ghép, độ khớp thời gian và khung nhận diện, sau đó tải tệp cần giữ trước lượt mới. | Worker gửi video và báo cáo về web. Mục **Video thành phẩm tự động** hiển thị tiến độ và tổng lượt phát hiện. CSV lưu trên máy worker. |

**Web trên Render và worker trên PC chạy riêng.** Khi worker tắt, web vẫn có thể nhận video nhưng tác vụ sẽ chờ. Sau khi cấu hình máy xử lý, chạy `npm run worker` trên PC để nhận việc từ Render. Khi thử hoàn toàn trên máy cá nhân, dùng `npm run dev:local` để khởi động cả web và worker cục bộ.

## Khi nào cần can thiệp?

| Trạng thái | Việc cần làm |
| --- | --- |
| Chờ đủ 3 video gốc (`waiting_inputs`) | Kiểm tra máy còn thiếu bản ghi. Giữ trang mở, kết nối lại mạng và tiếp tục upload nếu đã tạm hoãn. |
| Đã đủ 3 video, chờ máy xử lý (`queued`) | Nếu chờ lâu, kiểm tra worker có đang bận, đang chạy và kết nối đúng máy chủ hay không. Không cần gửi lại video. |
| Cần căn điểm (`needs_calibration`) | Admin chọn ít nhất 4 cặp điểm cho **mỗi** camera bên với CAM 2 rồi bấm **Lưu điểm và xử lý lại**. Worker tự nhận lại tác vụ. |
| Xử lý lỗi (`failed`) | Xem thông báo trên web và nhật ký worker. Sửa nguyên nhân rồi bấm **Thử xử lý lại**. Nếu worker mất kết nối giữa chừng, tác vụ có thể được nhận lại sau khi hết hạn giữ việc. |

**Phòng chỉ giữ lượt gần nhất.** Bắt đầu lượt quay hoặc nhập bộ mới sẽ xóa video của lượt trước. Tải bản muốn giữ trước khi tiếp tục.

## Chạy AutoBoxes trên máy cá nhân

Kéo một video vào [legacy/AutoBoxes.cmd](legacy/AutoBoxes.cmd) trên Windows để vẽ khung và xuất MP4 cùng CSV vào `legacy/outputs/boxes/`. Với bộ ba camera đúng cấu hình mẫu, chạy `.\legacy\AutoBoxes.cmd --stitch` từ thư mục gốc. Xem [hướng dẫn AutoBoxes](legacy/README.md) để chuẩn bị model và video. Công cụ này chạy độc lập trên máy, không gửi video vào phòng CamRoom.

## Cấu hình YOLO

Mặc định worker nhận diện mọi lớp với ngưỡng tin cậy 0.25. Để chỉ nhận diện người, xe đạp, ô tô và xe máy, đặt các biến sau trong môi trường của worker rồi khởi động lại khi tác vụ hiện tại đã xong.

```dotenv
YOLO_CLASSES=0,1,2,3
YOLO_CONFIDENCE=0.25
```

Dùng `YOLO_CLASSES=all` để trở về mọi lớp. Tổng lượt phát hiện được cộng theo từng khung hình. Một người xuất hiện trên 30 khung hình có thể được tính 30 lần. Hệ thống chưa theo dõi danh tính để đếm số người riêng biệt.

## Chuẩn bị môi trường

Dự án đã được thử với Node.js 24 và Python 3.14. Xem [hướng dẫn cài trên máy mới](docs/GITHUB.md). Đặt model tại `legacy/models/yolov8s-worldv2.pt` trên máy worker. Video mẫu, trọng số, môi trường ảo và khóa truy cập không nằm trong repo.

### Chạy cục bộ sau khi cài đặt

Mở terminal tại thư mục gốc của repo và chạy lệnh sau.

```powershell
npm run dev:local
```

Mở `http://localhost:3108`. Lệnh chạy web và worker, Ctrl+C dừng cả hai. Nếu thiếu `.env.local`, lệnh tạo cấu hình thử nghiệm cục bộ. Nếu tệp đã tồn tại, kiểm tra cấu hình trước khi chạy vì lệnh giữ nguyên tệp này. Không chạy đồng thời thêm `npm start` vào cùng cổng.

Máy tính có thể cấp quyền camera trên localhost. Điện thoại cần link HTTPS (Render/Caddy), không mở camera qua HTTP địa chỉ IP LAN. Local mode phục vụ thử nghiệm, không dành cho deploy: phòng vẫn ở RAM, không restart giữa buổi quay; media/queue nằm trong `data/`. Khi dùng Neon, metadata phòng và hàng đợi có migration riêng để phục hồi.

## Quay bằng ba camera

1. Tạo phòng **3 camera**. Join đúng vị trí: **CAM 1 bên phải**, **CAM 2 giữa**, **CAM 3 bên trái**. Giữ camera cố định, cùng hướng ngang, giữ nguyên zoom/ống kính/độ phân giải; các camera liền kề phải thấy chung một vùng sân đủ rộng. Slot là vị trí, không tự suy ra từ nội dung ảnh. Có thể thêm một máy Chỉ xem làm admin.
2. Preview mặc định là **một ảnh JPEG mỗi 5 giây, luân phiên từng máy**. Với 3 camera, mỗi góc mới khoảng 15 giây/lần; ảnh hiển thị tuổi. Không truyền WebRTC video ở chế độ này, không cần TURN cho ảnh. `PREVIEW_MODE=video` mới bật lại WebRTC (khi đó cần cấu hình TURN như web cũ).
3. Mỗi máy bấm Sẵn sàng; admin quay/dừng chung. Bản gốc yêu cầu 1080p/30 FPS/10 Mbps theo khả năng máy; không hạ track ghi để giảm preview. Dữ liệu ghi vào bộ nhớ trình duyệt, **chỉ upload sau khi dừng**. Có nút hoãn upload chờ mạng tốt, dừng riêng máy khi mất kết nối. Giữ trang mở/màn hình sáng. 10 Mbps khoảng 75 MB/phút/máy; nếu IndexedDB lỗi thì RAM chỉ 64 MB, không phù hợp quay dài.
4. Đợi đủ ba bản gốc. Tác vụ tự chuyển Chờ video → Chờ worker → Căn camera → Ghép và nhận diện → Hoàn tất. Worker trên PC phải đang chạy (`npm run worker` hoặc `npm run dev:local`). Video cuối không có âm thanh, giống pipeline panorama cũ.
5. Nếu báo **needs_calibration**, mở Căn điểm thủ công. Lấy ảnh các camera khi vị trí vẫn giống lúc quay, chọn CAM 3 rồi CAM 1: bấm một giao vạch trên ảnh camera bên, rồi bấm cùng giao vạch trên CAM 2. Tối thiểu 4 cặp/camera, nên chọn 6–10 cặp rải rộng, không thẳng hàng và không chọn người/cây. Lưu để worker tự chạy lại. Đây là căn phối cảnh, không phải chỉnh cho đẹp bằng cắt chồng ảnh tùy ý.
6. Chỉ admin được tải/xóa bản gốc và thành phẩm. Đợi xử lý xong trước khi quay lượt mới. Lượt mới xóa video cũ theo chính sách của phòng; tải bản muốn giữ trước. Có nút **Bỏ tác vụ ghép** nếu muốn ngừng xử lý, rồi admin mới xóa video đầu vào lỗi. Không tự xóa các bản chưa upload/đang ghép.

## Nhập ba video có sẵn

1. Tạo phòng với vai trò **Chỉ xem**. Trong **Ghép video có sẵn + YOLO**, chọn `cam-1.mp4` (phải), `cam-2.mp4` (giữa), `cam-3.mp4` (trái). Có thể dùng đuôi `.webm`.
2. Kiểm tra ảnh xem trước và thời điểm bắt đầu. Tên tệp chỉ quy định vị trí. Hệ thống chưa tự tìm độ lệch thời gian giữa ba tệp nhập.
3. Đánh dấu xác nhận, bấm **Upload và ghép + YOLO** và giữ trang mở trong lúc tải lên. Nếu nhập dở bị lỗi, hủy tác vụ và xóa các tệp nhập dở trước khi nhập lại. Giữ các bản gốc trên máy.

## Cách worker xử lý video

`processor/pipeline.py` đồng bộ theo mốc bắt đầu thực tế + timestamp video, lấy vùng thời gian chung; ước lượng SIFT/RANSAC cho camera cố định; kiểm tra số điểm, độ phủ, sai số, hướng trái/phải và canvas. Không đạt sẽ yêu cầu điểm thủ công. Không tái sử dụng motion-keyframes đo theo video cũ.

Pipeline cân màu trên vùng chung, chọn đường nối có phạt vùng chuyển động và thay đổi đường nối theo thời gian, hòa mép hẹp, tự cắt canvas thành hình chữ nhật tránh viền đen/răng cưa. YOLOWorld nhận diện trên panorama sau ghép, vẽ box rồi encode H.264 CRF 18 **một lần**. CSV box, ảnh preview, calibration và báo cáo nằm cạnh file `data/worker/<job-id>/final.mp4`. Bản gốc không bị encode lại.

Hiệu chỉnh theo mặt sân không thể bảo đảm người/cột/cây ở độ sâu khác không bị thị sai. Ảnh thiếu vùng nhìn chung hoặc vị trí thay đổi không thể sửa hoàn toàn bằng blending. Timestamp/đồng hồ mạng không thay thế đồng bộ phần cứng: nên tạo tín hiệu chung đầu lượt để kiểm tra hậu kỳ; hiện chưa tự đồng bộ bằng âm thanh. Nhận diện có thể sai/bỏ sót; model COCO có nhiều lớp, không bảo đảm bắt được bóng nhỏ ngoài sân.

### Hiệu chỉnh méo ống kính (tùy chọn)

Chụp ít nhất 10 ảnh bàn cờ bằng đúng ống kính/hướng và cấu hình cần dùng. Ví dụ bàn cờ 9×6 góc trong:

```powershell
.\.venv\Scripts\python.exe processor/calibrate_lens.py --images calibration/cam1 --columns 9 --rows 6 --output calibration/lens1.json
```

Tạo file rig JSON dạng `{"lenses":{"1":<nội dung lens1.json>,"2":<...>,"3":<...>}}` (thay placeholders bằng JSON thật), đặt `PROCESSING_CALIBRATION_FILE=calibration/rig.json` trong env worker. Pipeline sửa méo cả frame và tọa độ điểm trước khi ghép. Đây là hiệu chuẩn riêng từng máy/ống kính; không có thông số giả mặc định. File rig cũng có thể chứa `points` với cấu trúc cặp `source`/`target` tọa độ chuẩn hóa 0..1 cho slot `1` và `3`.

## Kết nối web trên Render với worker

- Web Node chạy trên Render. Worker chạy trên PC hoặc máy xử lý riêng và chủ động kết nối tới web.
- Build `npm ci && npm run build`; Start `npm start` chạy migration 001/002/**003_processing.sql**. Dùng Neon branch/database riêng cho bản dự phòng và bucket private; không lấy nhầm env production. Runtime giữ driver `pg`/AWS SDK đang dùng. Migration dùng URL unpooled.
- Render env: `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `AWS_*`, `NEON_BUCKET`, optional Realtime, `PREVIEW_MODE=snapshots`, `NODE_ENV=production`, **PROCESSING_WORKER_TOKEN** random ít nhất 32 ký tự. Không đặt `CAMROOM_LOCAL_MEDIA=1` trên production, bỏ `CAMROOM_OFFLINE`. Bản local không sẵn cloud credentials.
- PC worker env: `PROCESSING_SERVER_URL=https://<service>.onrender.com`, cùng `PROCESSING_WORKER_TOKEN`, optional `PROCESSING_PYTHON`. Xóa `CAMROOM_OFFLINE/CAMROOM_LOCAL_MEDIA` khi chuyển sang cloud. Chạy `npm run worker`. Worker chỉ cần URL + token, không cần đưa khóa bucket/DB lên trình duyệt hoặc mở cổng PC.
- **Chỉ chạy 1 web instance** cho phòng và queue hiện tại, worker chạy tuần tự một job. Worker báo trạng thái mỗi 15 giây. Thời hạn giữ tác vụ 90 giây cho phép nhận lại việc nếu worker chết; lỗi xử lý hiển thị để admin thử lại. Metadata queue dùng Postgres khi cấu hình DB, local dùng JSON atomic trong `data/processing`.
- Khi dùng đĩa tạm trên Render, video đã hoàn tất trong Neon còn nguyên, nhưng phiên upload/chunks chưa chốt có thể mất khi restart/deploy. Không restart giữa upload; dùng persistent disk nếu cần. Khi chưa upload thành công, không đóng/xóa dữ liệu trình duyệt.

## Cài lại và kiểm thử

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm test
npm run test:python
npm run build
```

Các file video/model đã sao chép chỉ nằm trên máy, bị gitignore để tránh push nặng. Khi chuyển máy, sao chép riêng `legacy/models/yolov8s-worldv2.pt`. Không tải model từ đường dẫn người dùng chưa tin cậy.

Để thử toàn bộ luồng cục bộ, chuẩn bị bộ mẫu đúng hiệu chuẩn tại `legacy/inputs/Cam 1.mp4`, `Cam 2.mp4`, `Cam 3.mp4` và model đã nêu ở trên. Chạy `npm run setup:local` nếu chưa có `.env.local` cho chế độ thử nghiệm.

```powershell
.\.venv\Scripts\python.exe scripts/make-sample-manifest.py --legacy-calibration --short
npm run prove:integration
```

Bài này dùng đúng cấu hình đã đo cho **bộ mẫu**, xuất 1 giây 30 FPS có YOLO, chạy đủ API upload → queue → worker → Python → upload thành phẩm → admin download và so SHA-256. Kết quả ở `verification/final-integrated.mp4`, báo cáo `verification/integration-report.json`. Cấu hình bộ mẫu không được áp mặc định cho video mới. Giới hạn 1 giây chỉ nằm trong script QA; worker bình thường xử lý toàn bộ phần thời gian chung. Không đặt `PROCESSING_TEST_SECONDS` khi dùng thật.

Mã ghép và nhận diện đang chạy nằm trong [processor/pipeline.py](processor/pipeline.py). Xem [worker.mjs](worker.mjs) để biết cách nhận tác vụ và gửi kết quả. Xem thêm [tài liệu CamRoom ban đầu](docs/CAMROOM-LEGACY.md).
