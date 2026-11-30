import hashlib
import hmac
import urllib.parse
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.adapters.base import IPaymentGateway
from app.config import settings

VN_TZ = timezone(timedelta(hours=7))


def build_vnpay_hash(params: dict[str, str], secret_key: str) -> tuple[str, str]:
    """Sắp xếp tham số tăng dần, URL-encode theo chuẩn VNPay 2.1.0 và ký HMAC-SHA512."""
    sorted_items = sorted(
        (k, str(v))
        for k, v in params.items()
        if v is not None and str(v) != "" and k not in ("vnp_SecureHash", "vnp_SecureHashType")
    )
    query_string = "&".join(
        f"{k}={urllib.parse.quote_plus(v)}" for k, v in sorted_items
    )
    signature = hmac.new(
        secret_key.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()
    return query_string, signature


class VNPaySandboxAdapter(IPaymentGateway):
    provider_name = "VNPAY"

    def create_payment_url(
        self,
        txn_ref: str,
        amount: Decimal,
        order_info: str,
        ip_addr: str,
    ) -> str:
        now = datetime.now(VN_TZ)
        expire = now + timedelta(minutes=15)

        vnp_params = {
            "vnp_Version": "2.1.0",
            "vnp_Command": "pay",
            "vnp_TmnCode": settings.VNPAY_TMN_CODE,
            "vnp_Amount": str(int(amount * 100)),  # VNPay nhân 100
            "vnp_CurrCode": "VND",
            "vnp_TxnRef": txn_ref,
            "vnp_OrderInfo": order_info,
            "vnp_OrderType": "other",
            "vnp_Locale": "vn",
            "vnp_ReturnUrl": settings.VNPAY_RETURN_URL,
            "vnp_IpAddr": ip_addr or "127.0.0.1",
            "vnp_CreateDate": now.strftime("%Y%m%d%H%M%S"),
            "vnp_ExpireDate": expire.strftime("%Y%m%d%H%M%S"),
        }

        query_string, secure_hash = build_vnpay_hash(vnp_params, settings.VNPAY_HASH_SECRET)
        return f"{settings.VNPAY_PAYMENT_URL}?{query_string}&vnp_SecureHash={secure_hash}"

    def verify_signature(self, query_params: dict[str, str]) -> bool:
        received_hash = query_params.get("vnp_SecureHash", "")
        if not received_hash:
            return False
        _, expected_hash = build_vnpay_hash(query_params, settings.VNPAY_HASH_SECRET)
        return hmac.compare_digest(received_hash.lower(), expected_hash.lower())