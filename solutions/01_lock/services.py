from models import Order, Product, User

class OutOfStockError(Exception):
    pass

class InsufficientFundsError(Exception):
    pass

def _check_user_exists(session, user_id):
    if session.scalar(select(User.id).where(User.id == user_id)) is None:
        raise LookupError("Пользователь не найден")

def create_order(session, user_id, product_id):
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