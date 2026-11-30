from abc import ABC, abstractmethod
from decimal import Decimal


class IShippingProvider(ABC):
    """Interface trừu tượng giúp mở rộng thêm GHTK/ViettelPost sau này không cần sửa nghiệp vụ."""

    provider_name: str = "UNKNOWN"

    @abstractmethod
    async def calculate_fee(
        self,
        to_district_id: int,
        to_ward_code: str,
        weight_gram: int,
    ) -> Decimal:
        pass

    @abstractmethod
    async def create_shipment(
        self,
        order_data: dict,
        weight_gram: int,
    ) -> dict:
        """Trả về dict gồm tối thiểu: tracking_code, shipping_fee."""
        pass