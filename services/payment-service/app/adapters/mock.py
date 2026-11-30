from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.adapters.base import IPaymentGateway
from app.adapters.vnpay import build_vnpay_hash
from app.config import settings

VN_TZ = timezone(timedelta(hours=7))


class MockPaymentAdapter(IPaymentGateway):
    """Chế độ dự phòng (PAYMENT_MODE=mock): sinh sẵn URL IPN hợp lệ để test không cần mạng Sandbox."""

    provider_name = "VNPAY_MOCK"

    def create_payment_url(
        self,
        txn_ref: str,
        amount: Decimal,
        order_info: str,
        ip_addr: str,
    ) -> str:
        now = datetime.now(VN_TZ)
        mock_params = {
            "vnp_TmnCode": settings.VNPAY_TMN_CODE,
            "vnp_Amount": str(int(amount * 100)),
            "vnp_TxnRef": txn_ref,
            "vnp_OrderInfo": order_info,
            "vnp_TransactionNo": f"MOCK{now.strftime('%H%M%S')}",
            "vnp_ResponseCode": "00",
            "vnp_TransactionStatus": "00",
            "vnp_PayDate": now.strftime("%Y%m%d%H%M%S"),
        }
        query_string, secure_hash = build_vnpay_hash(mock_params, settings.VNPAY_HASH_SECRET)
        # Trả về đường dẫn IPN có chữ ký thật để em copy gọi thẳng trên trình duyệt/Postman
        return f"http://localhost:8000/api/v1/payments/vnpay-ipn?{query_string}&vnp_SecureHash={secure_hash}"

    def verify_signature(self, query_params: dict[str, str]) -> bool:
        received_hash = query_params.get("vnp_SecureHash", "")
        if not received_hash:
            return False
        _, expected_hash = build_vnpay_hash(query_params, settings.VNPAY_HASH_SECRET)
        return received_hash.lower() == expected_hash.lower()