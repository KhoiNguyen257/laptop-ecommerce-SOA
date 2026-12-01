import re
from dataclasses import dataclass
from typing import Literal, Optional

AuthMode = Literal["PUBLIC", "OPTIONAL_PRIME", "PROTECTED"]


@dataclass(frozen=True)
class RoutePolicy:
    method: str
    pattern: re.Pattern
    service_key: str
    auth_mode: AuthMode
    required_prime: Optional[int] = None


ROUTE_POLICIES: list[RoutePolicy] = [
    # --- AUTH SERVICE (8001) ---
    RoutePolicy("POST",  re.compile(r"^/api/v1/auth/register$"),                "auth", "PUBLIC"),
    RoutePolicy("POST",  re.compile(r"^/api/v1/auth/login$"),                   "auth", "PUBLIC"),
    RoutePolicy("POST",  re.compile(r"^/api/v1/auth/users$"),                   "auth", "PROTECTED", 31),
    RoutePolicy("GET",   re.compile(r"^/api/v1/auth/permissions$"),             "auth", "PROTECTED", 31),
    RoutePolicy("PATCH", re.compile(r"^/api/v1/auth/users/[^/]+/permissions$"), "auth", "PROTECTED", 31),
    RoutePolicy("GET",   re.compile(r"^/api/v1/auth/users$"),                   "auth", "PROTECTED", 31),
    # --- PRODUCT SERVICE (8002) ---
    RoutePolicy("GET",   re.compile(r"^/api/v1/products$"),                     "product", "OPTIONAL_PRIME", 2),
    RoutePolicy("GET",   re.compile(r"^/api/v1/products/[^/]+$"),               "product", "OPTIONAL_PRIME", 2),
    RoutePolicy("POST",  re.compile(r"^/api/v1/products$"),                     "product", "PROTECTED", 3),
    RoutePolicy("PUT",   re.compile(r"^/api/v1/products/[^/]+$"),               "product", "PROTECTED", 3),
    RoutePolicy("PATCH", re.compile(r"^/api/v1/products/[^/]+/stock$"),         "product", "PROTECTED", 5),

    # --- ORDER SERVICE (8003) ---
    RoutePolicy("POST",  re.compile(r"^/api/v1/orders$"),                       "order", "PROTECTED", 7),
    RoutePolicy("GET",   re.compile(r"^/api/v1/orders/my-orders$"),             "order", "PROTECTED", 11),
    RoutePolicy("POST",  re.compile(r"^/api/v1/orders/[^/]+/cancel$"),          "order", "PROTECTED", 11),
    RoutePolicy("GET",   re.compile(r"^/api/v1/orders$"),                       "order", "PROTECTED", 13),
    RoutePolicy("PATCH", re.compile(r"^/api/v1/orders/[^/]+/pack$"),            "order", "PROTECTED", 13),

    # --- PAYMENT SERVICE (8004) ---
    RoutePolicy("POST",  re.compile(r"^/api/v1/payments/create$"),              "payment", "PROTECTED", 17),
    RoutePolicy("GET",   re.compile(r"^/api/v1/payments/transactions$"),        "payment", "PROTECTED", 19),
    RoutePolicy("GET",   re.compile(r"^/api/v1/payments/vnpay-ipn$"),           "payment", "PUBLIC"),
    RoutePolicy("GET",   re.compile(r"^/api/v1/payments/vnpay-return$"),        "payment", "PUBLIC"),

    # --- DELIVERY SERVICE (8005) ---
    RoutePolicy("POST",  re.compile(r"^/api/v1/deliveries/calculate-fee$"),     "delivery", "PROTECTED", 23),
    RoutePolicy("GET",   re.compile(r"^/api/v1/deliveries/shipments/[^/]+$"),   "delivery", "PROTECTED", 23),
    RoutePolicy("POST",  re.compile(r"^/api/v1/deliveries/shipments$"),         "delivery", "PROTECTED", 29),
    RoutePolicy("POST",  re.compile(r"^/api/v1/deliveries/ghn-webhook$"),       "delivery", "PUBLIC"),
]


def match_policy(method: str, path: str) -> Optional[RoutePolicy]:
    normalized_method = method.upper()
    normalized_path = path.rstrip("/") or "/"
    for policy in ROUTE_POLICIES:
        if policy.method == normalized_method and policy.pattern.match(normalized_path):
            return policy
    return None