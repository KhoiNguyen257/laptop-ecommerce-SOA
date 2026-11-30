from app.adapters.base import IShippingProvider
from app.adapters.ghn import GHNSandboxAdapter
from app.adapters.mock import MockShippingAdapter
from app.config import settings


def get_shipping_adapter() -> IShippingProvider:
    if settings.DELIVERY_MODE.lower() == "mock":
        return MockShippingAdapter()
    return GHNSandboxAdapter()