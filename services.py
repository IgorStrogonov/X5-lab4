import os
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from models import Order, Product, User

class OutOfStockError(Exception):
    pass

class InsufficientFundsError(Exception):
    pass

class OrderBusyError(OutOfStockError):
    """Retryable contention, compatible with the supplied race scripts."""

def _check_user_exists(session, user_id):
    if session.scalar(select(User.id).where(User.id == user_id)) is None:
        raise LookupError("Пользователь не найден")

def _create_order_pessimistic(session, user_id, product_id):
    with session.begin():
        _check_user_exists(session, user_id)
        product = session.get(
            Product, product_id, with_for_update=True, populate_existing=True
        )
        if product is None:
            raise LookupError("Товар не найден")
        user = session.get(
            User, user_id, with_for_update=True, populate_existing=True
        )
        if user is None:
            raise LookupError("Пользователь не найден")
        if product.stock <= 0:
            raise OutOfStockError("Товара нет в наличии")
        if user.balance < product.price:
            raise InsufficientFundsError("Недостаточно средств")
        user.balance -= product.price
        product.stock -= 1
        session.add(Order(user_id=user_id, product_id=product_id, amount=product.price))

def _create_order_conditional(session, user_id, product_id):
    try:
        with session.begin():
            _check_user_exists(session, user_id)
            locked_product = (
                select(Product.id)
                .where(Product.id == product_id)
                .with_for_update(nowait=True)
                .cte("locked_product")
            )
            price = session.scalar(
                update(Product)
                .where(Product.id == locked_product.c.id, Product.stock > 0)
                .values(stock=Product.stock - 1)
                .returning(Product.price)
            )
            if price is None:
                if session.scalar(select(Product.id).where(Product.id == product_id)) is None:
                    raise LookupError("Товар не найден")
                raise OutOfStockError("Товара нет в наличии")
            locked_user = (
                select(User.id)
                .where(User.id == user_id)
                .with_for_update(nowait=True)
                .cte("locked_user")
            )
            debit = session.scalar(
                update(User)
                .where(User.id == locked_user.c.id, User.balance >= price)
                .values(balance=User.balance - price)
                .returning(User.id)
            )
            if debit is None:
                _check_user_exists(session, user_id)
                raise InsufficientFundsError("Недостаточно средств")
            session.add(Order(user_id=user_id, product_id=product_id, amount=price))
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", None) or getattr(error.orig, "pgcode", None)
        if code == "55P03":
            raise OrderBusyError("Товар или баланс сейчас обновляются. Повторите заказ.") from error
        raise

def create_order(session, user_id, product_id):
    mechanism = os.environ.get("ORDER_MECHANISM", "lock").strip().lower()
    if mechanism == "lock":
        return _create_order_pessimistic(session, user_id, product_id)
    if mechanism in {"cas", "conditional", "optimistic", "2"}:
        return _create_order_conditional(session, user_id, product_id)
    raise ValueError(f"Неизвестный ORDER_MECHANISM: {mechanism}")