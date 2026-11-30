from abc import ABC, abstractmethod
from decimal import Decimal


class IPaymentGateway(ABC):
    """Interface trừu tượng giúp dễ dàng thêm MoMo/Stripe sau này mà không sửa logic nghiệp vụ."""

    provider_name: str = "UNKNOWN"

    @abstractmethod
    def create_payment_url(
        self,
        txn_ref: str,
        amount: Decimal,
        order_info: str,
        ip_addr: str,
    ) -> str:
        pass

    @abstractmethod
    def verify_signature(self, query_params: dict[str, str]) -> bool:
        pass