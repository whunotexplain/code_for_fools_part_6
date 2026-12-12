from models.all_models import Order, OrderItem
from database_units.database_connection import DatabaseConnection

class OrderRepository:
    def __init__(self, con) -> None:
        self.con = con

    def create_order(user_id, positions) -> int:
        sql_script = """
            INSERT INTO orders()
            VALUES (%s,%s,%s)
        """

        with DatabaseConnection as conn:
             

    def get_orders(user_id=None, status=None) -> list[Order]:
        pass

    def set_order(order_id: int) -> Order | None:
        pass

    def set_order_status(order_id: int, status: str):
        pass