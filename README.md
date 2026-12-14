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

## Chạy vòng lặp SAL · Task 4

SAL dùng mẫu vòng lặp gọi model → gọi tool → gửi kết quả về model từ `s1_03_agent_loop.py` ở slide Buổi 1 trang 63. Điều kiện dừng khi lặp lấy từ `s1_04_stop_conditions.py` ở trang 75.

Mỗi câu có tối đa **8 lần gọi model** mặc định, kể cả phân loại và lần sửa JSON. SAL chỉ cho gọi tool phù hợp với ý định và đúng mã trong câu khách gửi. Nếu model đề xuất cùng tool với cùng tham số đã chuẩn hóa lần thứ **3**, SAL dừng trước khi thực thi lần đó. Khi trả lời, SAL lấy trạng thái, ngày giao và số lượng từ kết quả tra cứu đã kiểm tra.

### Chạy offline

```powershell
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.cli --demo order --trace
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.cli --demo stock --trace
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.cli --demo missing-order --trace
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.cli --demo loop --trace
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.cli --demo order --budget 2 --trace
```

| Kịch bản | Kết quả kỳ vọng |
| --- | --- |
| `order` | Tra `TM1001`, trả trạng thái đang giao, dừng `answered` sau 3 bước |
| `stock` | Báo `LT01` còn 4 chiếc, dừng `answered` sau 3 bước |
| `missing-order` | Hỏi mã đơn, dừng `needs_input` sau 1 bước |
| `loop` | Chặn lần gọi tool thứ 3, dừng `loop_detected` sau 4 bước, gồm cả phân loại |
| `order --budget 2` | Dừng `budget_exhausted` sau 2 bước |

Hai kịch bản dừng bất thường trả mã thoát `1` để script có thể phát hiện. Dùng `--trace` để xem số bước, tool đã thực thi và lý do dừng.

### Chạy với API trường

Sau khi cấu hình `.env` như ở Task 2, gửi câu hỏi tiếng Việt bằng lệnh sau.

```powershell
.\.venv-lab\Scripts\python.exe -X utf8 -m helpdesk.cli "Đơn TM1001 đang ở đâu?" --trace
```

Mặc định, SAL nhận đề xuất gọi tool dưới dạng JSON để dùng được với endpoint Chat Completions hỗ trợ văn bản. Nếu API trường hỗ trợ function calling gốc, chạy cùng lệnh với `--tool-mode native`.

Chạy lại toàn bộ unit test sau khi sửa vòng lặp.

```powershell
.\.venv-lab\Scripts\python.exe -m unittest discover -s tests -v
```
