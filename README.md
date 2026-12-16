# Vibe Content Studio · Clean 3-Step AI Video Maker

Ứng dụng tạo video dọc `9:16` tối giản theo đúng **3 bước** sử dụng trực tiếp **Google Gemini API Key** hoặc **OpenAI API Key** (không phụ thuộc agent ngoài máy).

## Luồng hoạt động (3 Bước)

1. **Bước 1 · Ý tưởng & AI:** Chọn 1 trong 15 ngách US, nhập chủ đề hoặc dán link YouTube/TikTok → AI dùng API Key viết kịch bản gốc mới 100% (dài hơn `+7%`, chuẩn TikTok Creator Rewards `>= 65s`).
2. **Bước 2 · Kịch bản & Nhân vật:** Duyệt/sửa 5 cảnh thoại, chọn phong cách nhân vật (`Blockframe 3D Cinema`, `Người Đất Sét 3D`, `Người Thật`, `Samurai`, `Thám Tử Noir`...) & giọng đọc Mỹ → Xem nháp 9:16.
3. **Bước 3 · Xuất MP4:** Render trực tiếp file `.mp4` (giọng đọc Mỹ + nhạc nền sạch + phụ đề) và tải về máy.

## Cài đặt & Cấu hình API Key

1. Cài **Node.js 18+** và **Python 3.10+**.
2. Chạy `1-Cai-Dat-Lan-Dau.bat` (cài thư viện Python & FFmpeg 1 lần duy nhất).
3. Cấu hình API Key theo 1 trong 2 cách:
   - **Cách A (trên giao diện):** Mở app bằng `start-studio.bat` (hoặc `Vibe-Content-Studio.vbs`) → bấm nút **⚙️ Cài đặt API Key** ở góc trên → dán **Gemini API Key** (lấy miễn phí tại `aistudio.google.com/apikey`) hoặc **OpenAI API Key** → bấm **Kiểm tra kết nối** → **Lưu**.
   - **Cách B (file `.env`):** Copy `.env.example` thành `.env` và điền `GEMINI_API_KEY=...` (hoặc `OPENAI_API_KEY=...`).

> **Bảo mật:** File `.env` đã bị chặn trong `.gitignore` và server chặn `HTTP 403` nên API Key không bao giờ bị đẩy lên GitHub hay lộ ra ngoài.
