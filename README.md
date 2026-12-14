# SAL · Helpdesk Agent của Trạm Máy

**CNTNUS** là công ty hư cấu sở hữu **Trạm Máy**, cửa hàng bán laptop và PC lắp sẵn cho khách học tập, làm việc và chơi game. **SAL** là trợ lý hỗ trợ khách hàng của cửa hàng. Mã đơn và mã sản phẩm dưới đây là ví dụ giả lập.

## Năm loại yêu cầu khách thường gửi

| Loại yêu cầu | Ví dụ khách hỏi |
| --- | --- |
| Tra trạng thái đơn hàng | Đơn `TM1001` của mình giao đến đâu rồi? |
| Kiểm tra tồn kho | Laptop mã `LT01` còn mấy chiếc? |
| Hỏi chính sách bảo hành | Laptop mua ở Trạm Máy được bảo hành bao lâu? |
| Yêu cầu đổi hoặc trả hàng | Laptop trong đơn `TM1003` bị lỗi màn hình. Mình muốn đổi máy. |
| Yêu cầu hoàn tiền | Mình muốn xin hoàn tiền cho đơn `TM1003`. |

Lab Buổi 1 tập trung vào phân loại yêu cầu và tra cứu đơn hàng, tồn kho từ dữ liệu mẫu. Với câu hỏi chính sách hoặc yêu cầu đổi trả, hoàn tiền, luồng dự kiến của SAL là hướng dẫn khách liên hệ nhân viên.

## Chạy bộ phân loại ý định · Task 2

Dùng Python 3.12. Chạy các lệnh sau tại thư mục gốc của dự án bằng PowerShell.

```powershell
python -m venv .venv-lab
.\.venv-lab\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-lab\Scripts\python.exe -m helpdesk.classifier --demo
```

Bản demo dùng một phản hồi model có sẵn để thử bước kiểm tra schema mà không cần khóa API. Kết quả mẫu gồm ba trường.

```json
{"intent":"order_status","order_id":"TM1001","phone":"0000000000"}
```

Để phân loại câu hỏi của bạn, tạo `.env` từ `.env.example` nếu chưa có. Điền `OPENAI_API_KEY`, `OPENAI_BASE_URL` và `OPENAI_MODEL` theo cấu hình API trường. `OPENAI_BASE_URL` là URL gốc tương thích Chat Completions, ví dụ kết thúc bằng `/v1`.

```powershell
.\.venv-lab\Scripts\python.exe -m helpdesk.classifier "Đơn TM1001 đang ở đâu?"
.\.venv-lab\Scripts\python.exe -m unittest discover -s tests -v
```

`order_id` và `phone` nhận `null` khi thiếu thông tin. Bộ phân loại giữ số điện thoại dưới dạng chuỗi và cho model sửa tối đa hai lần nếu phản hồi sai schema. Task 2 kết thúc sau khi trả JSON phân loại. Tra cứu dữ liệu đơn và tồn kho thuộc Task 3.

## Chạy hai tool tra cứu · Task 3

Trạm Máy có 20 đơn hàng và 10 mẫu máy giả lập trong [`data/orders.json`](data/orders.json) và [`data/inventory.json`](data/inventory.json).

| Tool | Tham số | Dữ liệu trả về |
| --- | --- | --- |
| `track_order` | `order_id`, gồm `TM` và 4 chữ số | Mã đơn, trạng thái và ngày giao dự kiến. Ngày dự kiến là `null` nếu chưa có. |
| `check_stock` | `sku`, gồm `LT` hoặc `PC` và 2 chữ số | SKU, tên mẫu máy và số lượng còn trong kho. Số lượng `0` nghĩa là đã hết hàng. |

Dùng `.venv-lab` đã cài thư viện ở Task 2 để gọi tool trực tiếp. Các lệnh này chạy offline, không cần cấu hình API.

```powershell
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.tools track_order TM1001
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.tools check_stock LT01
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.tools check_stock LT02
```

Kết quả mẫu gồm `TM1001` đang giao (`in_transit`) với ngày dự kiến `2026-12-16`, `LT01` còn 4 chiếc và `LT02` còn 0 chiếc. Kết quả thành công có `ok: true` và `data`. Nhập `TM9999` để thử `NOT_FOUND` hoặc `TM12` để thử `INVALID_INPUT`. Khi có lỗi, tool trả `ok: false`, mã `error` và gợi ý `hint`. Mã `DATA_ERROR` báo dữ liệu mẫu có sự cố.

Chạy riêng bộ test cho hai tool bằng lệnh sau.

```powershell
.\.venv-lab\Scripts\python.exe -m unittest discover -s tests -p "test_tools.py" -v
```

Task 4 sẽ nối hai tool này vào vòng lặp SAL để xử lý câu hỏi bằng ngôn ngữ tự nhiên.
