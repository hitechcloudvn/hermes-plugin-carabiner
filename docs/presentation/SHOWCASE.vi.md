<p align="center"><img src="images/banner-vi.png" alt="Hermes Carabiner"></p>

# Showcase: Hermes Carabiner

[English](SHOWCASE.md) · **Tiếng Việt** · [Về README](../../README.vi.md)

Giúp các agent Hermes chuyên trách nhớ cách phối hợp với nhau.

Tải về: [PowerPoint](hermes-plugin-carabiner-vi.pptx) · [PDF](hermes-plugin-carabiner-vi.pdf)

## Mỗi lần bàn giao tốt hơn ở đâu

| Trước đây | Với dự án này |
| --- | --- |
| Lần nào giao cho QA cũng bắt đầu từ con số không | Bên giao đọc trước những gì QA từng yêu cầu |
| Góp ý review bị quên khi task đóng lại | Phản hồi được lưu kèm repo, loại việc và bằng chứng |
| Diễn biến công việc chỉ thấy trên bảng Kanban | Sự kiện Kanban được ghi thành các lượt phối hợp ngắn |

## Plugin thêm gì cho Hermes

<img src="images/features-vi.png" alt="Ghi phản hồi; Ngữ cảnh bàn giao; Thu thập từ Kanban; Tra cứu bản ghi; Trạng thái và telemetry; Lỗi nhẹ nhàng">

## Từ một lần review tới lần bàn giao sau

<img src="images/flow-vi.png" alt="Review → Lưu → Hỏi → Bàn giao">

## Bảy công cụ

| Thành phần | Nhiệm vụ |
| --- | --- |
| carabiner_record_feedback | Nhận xét về sản phẩm quan sát được, có bằng chứng |
| carabiner_record_episode | Một lượt phối hợp ngắn |
| carabiner_handoff_context | Ngữ cảnh trước khi giao việc |
| carabiner_context | Một agent biết gì về agent khác |
| carabiner_audit | Bản ghi thô, dùng để gỡ lỗi |
| carabiner_poll_kanban_events | Nhập task_events từ Kanban |
| carabiner_status | Cấu hình, kết nối Honcho, sự kiện gần đây |

## Thiết lập

1. Chạy máy chủ Honcho v3 và tạo token có phạm vi
2. Cài plugin vào mọi profile tham gia
3. Đặt biến trong .env, khởi động lại rồi gọi carabiner_status

```bash
hermes plugins install \
  hitechcloudvn/hermes-plugin-carabiner --enable

# .env of each Hermes profile
CARABINER_BASE_URL=https://honcho.example.com
CARABINER_WORKSPACE=my-workspace
CARABINER_API_KEY=<scoped Honcho JWT>
CARABINER_AGENT_ID=agent:frontend
```

## Trước khi dùng

- **Cần máy chủ Honcho của bạn.** Plugin chỉ gọi HTTP API công khai của Honcho v3
- **Bạn phải tự đặt lịch.** Chạy carabiner_poll_kanban_events bằng cron hoặc vòng lặp nhỏ
- **Không phải bộ nhớ về người dùng.** Thông tin về người và dự án nên để ở memory provider chính

## Xem trước bài giới thiệu

[<img src="images/deck-vi.png" alt="Xem trước bài giới thiệu">](hermes-plugin-carabiner-vi.pdf)
