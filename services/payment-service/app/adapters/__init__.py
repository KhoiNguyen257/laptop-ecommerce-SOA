from app.adapters.base import IPaymentGateway
from app.adapters.mock import MockPaymentAdapter
from app.adapters.vnpay import VNPaySandboxAdapter
from app.config import settings


def get_payment_adapter() -> IPaymentGateway:
    if settings.PAYMENT_MODE.lower() == "mock":
        return MockPaymentAdapter()
    return VNPaySandboxAdapter()