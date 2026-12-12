from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class Role:
    id: int
    code: str
    title: str


@dataclass
class User:
    id: int
    login: str
    password_hash: str = field(repr=False)
    full_name: str
    role_id: int
    is_active: bool
    created_at: datetime
    role_code: str | None = None


@dataclass
class Category:
    id: int
    name: str


@dataclass
class MenuItem:
    id: int
    name: str
    description: str
    price: Decimal
    stock: int
    category_id: int
    image: str | None
    is_active: bool
    category_name: str | None = None


@dataclass
class OrderItem:
    id: int
    order_id: int
    item_id: int
    quantity: int
    price: Decimal
    item_name: str | None = None

    @property
    def subtotal(self):
        return self.price * self.quantity


@dataclass
class Order:
    id: int
    user_id: int
    status: str
    total: Decimal
    created_at: datetime
    user_name: str | None = None
    items: list[OrderItem] = field(default_factory=list)


@dataclass
class ActionLog:
    id: int
    user_id: int | None
    action: str
    details: str
    created_at: datetime
    user_name: str | None = None