# Evi 3D

Mô hình dựng theo ảnh tham chiếu nhiều góc do chủ dự án cung cấp. Đầu, mỏ, mắt, cánh và râu có khớp riêng.

- Trên web, Evi3DStage mặc định dựng hình từ eviOwl.js. evi3dScene.js điều khiển trực tiếp theo trạng thái phiên, âm lượng và con trỏ. Không cần tải GLB để bắt đầu.
- Bản trao đổi evi.glb có 6 clip Idle, Wave, Listen, Talk, Think và Complete. Có thể mở trong Blender hoặc truyền modelUrl="/assets/evi/evi.glb" cho Evi3DStage để dùng clip có sẵn. Các clip được tạo trước nên không bám âm lượng như bản tương tác.
- Chạy `node tools/export-evi.mjs` từ apps/frontend sau khi chỉnh hình khối. Chạy `node --test tests/evi-owl.test.mjs` để kiểm tra hình học và clip.
- Kéo ngang để xoay. Bấm hoặc nhấn Enter để chào. Mũi tên trái và phải xoay theo nấc 45 độ. Home đưa về hướng trước. Khi trình duyệt bật giảm chuyển động lúc mở trang hoặc WebGL không khởi tạo được, trang hiển thị ảnh WebP.
- Mức âm thanh trong trang giới thiệu phục vụ minh họa. Phòng luyện tập nhận audioLevel từ bộ điều khiển giọng nói.
