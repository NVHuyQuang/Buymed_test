# Bài thực hành trực tuyến - B01

Bạn được sử dụng AI, tài liệu, công cụ tìm kiếm và ngôn ngữ lập trình tùy chọn. Không giới hạn thời gian làm bài; nộp trước hạn do nhà tuyển dụng thông báo. Khối lượng dự kiến 2–3 giờ, không tính điểm theo thời gian. Không cần làm giao diện, cơ sở dữ liệu hay triển khai cloud. Dữ liệu hoàn toàn giả lập. Không nhờ người khác làm thay. Chỉ nộp dữ liệu giả lập; không đưa thông tin bí mật, thông tin cá nhân hoặc thông tin đăng nhập vào bài làm. Có thể trả lời bằng tiếng Việt hoặc tiếng Anh.

## Bài 1

Bạn nhận được orders.csv và report.txt. Hãy kiểm tra và sửa báo cáo.

Quy tắc: đọc theo thứ tự dòng; order_id trùng thì giữ dòng đầu tiên (các bản sao trong đề giống nhau). Chỉ tính COMPLETED. Số tiền phải là số nguyên không âm, không bỏ qua giá trị 0. Chỉ hỗ trợ VND và USD, tỷ giá 1 USD = 24,100 VND. Không tự điền dữ liệu thiếu. Với mỗi dòng bị loại, ghi số dòng trong CSV (header là dòng 1), order_id và lý do; ưu tiên lý do theo thứ tự: trùng, trạng thái, thiếu số tiền, số âm, tiền tệ không hỗ trợ.

Nộp clean.csv gồm order_id, customer_id, revenue_vnd; excluded.csv gồm row, order_id, reason (DUPLICATE, STATUS, MISSING_AMOUNT, NEGATIVE_AMOUNT, CURRENCY); summary.json gồm valid_orders, revenue_vnd, revenue_by_customer (object mã khách hàng → doanh thu, chỉ khách có đơn hợp lệ). Thứ tự dòng không quan trọng. Giải thích sai sót trong báo cáo, khách hàng có doanh thu cao nhất, liệu có thể xác định lợi nhuận và phân bổ ngân sách hay không, và dữ liệu cần thêm. Nêu cách đối chiếu kết quả.

## Bài 2

Sửa starter.py hoặc tự viết bằng ngôn ngữ khác. Viết chương trình tính thanh toán theo các quy tắc sau (đơn vị VND):

- subtotal > 420,000: giảm tự động 9% subtotal, làm tròn xuống, tối đa 70,000 VND. Không giảm trên phí giao hàng.
- subtotal >= 930,000: miễn phí giao hàng, dựa trên subtotal trước giảm.
- Voucher (chỉ khi voucher=true): nếu cơ sở tính ưu đãi >= 665,000 VND thì giảm thêm tối đa 68,000 VND. Tổng hai khoản giảm không vượt 16% cơ sở tính (làm tròn xuống); ưu tiên giảm tự động, phần voucher bị cắt nếu vượt trần. Nếu không đủ điều kiện thì voucher_discount=0. Trường voucher bắt buộc kiểu boolean.
- subtotal và shipping bắt buộc là số nguyên từ 0 đến 1.000.000.000, không chấp nhận boolean, chuỗi, null hoặc số thập phân. Dữ liệu sai trả về error=INVALID_INPUT. Trường dư có thể bỏ qua.
- Tổng = subtotal - automatic_discount - voucher_discount + shipping (phí sau miễn giảm).

Giao diện kiểm tra: chương trình đọc một mảng JSON từ file đầu vào hoặc stdin và trả về một mảng JSON. Mỗi phần tử có id (chuỗi duy nhất), subtotal, shipping, voucher. Kết quả mỗi phần tử gồm id, automatic_discount, voucher_discount, shipping, total; nếu không hợp lệ chỉ trả id và error. Giữ id và xử lý mọi phần tử, không dừng cả mảng khi một đơn sai. Ví dụ đầu vào có trong sample_v1.json. Nộp phiên bản v1 cùng hướng dẫn chạy, kiểm thử tự động và kết quả thực tế.

## Bài 3

Thay đổi yêu cầu: thêm trường eligible, là tổng giá trị sản phẩm được áp dụng ưu đãi. eligible bắt buộc là số nguyên từ 0 đến subtotal. Tất cả điều kiện và khoản giảm (kể cả trần kết hợp nếu có) dùng eligible thay cho subtotal. Miễn phí giao hàng và tổng thanh toán vẫn dựa trên subtotal đầy đủ. Giữ các quy tắc khác. Nộp phiên bản v2 với cùng giao diện JSON và thêm eligible ở đầu vào; xem sample_v2.json. Giải thích phần đã thay đổi, thêm kiểm thử và kiểm tra không làm hỏng hành vi cũ khi eligible=subtotal.

## Nộp bài

Gửi một ZIP hoặc repository có: clean.csv, excluded.csv, summary.json, mã nguồn v1 và v2, bộ kiểm thử, README hướng dẫn chạy cả hai phiên bản, kết quả chạy thực tế, ghi chú về giả định/giới hạn và cách bạn sử dụng AI (nếu có), cách bạn kiểm tra kết quả. Không cần gửi toàn bộ lịch sử chat. Nếu chưa hoàn thành, mô tả trung thực phần còn thiếu. Bạn cần có khả năng giải thích bài làm trong buổi trao đổi tiếp theo.
