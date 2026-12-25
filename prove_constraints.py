from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from db import SessionLocal
from models import Product, User

def snapshot():
    with SessionLocal() as session:
        user = session.get(User, 1)
        product = session.get(Product, 1)
        if user is None or product is None:
            raise SystemExit("Сначала выполни setup.py в учебной базе")
        return user.balance, product.stock

def try_impossible(constraint, statement, params):
    before = snapshot()
    try:
        with SessionLocal.begin() as session:
            result = session.execute(text(statement), params)
            if result.rowcount != 1:
                raise RuntimeError("Ожидалось обновление ровно одной строки")
            raise RuntimeError(f"База приняла недопустимое изменение для {constraint}")
    except IntegrityError as error:
        code = getattr(error.orig, "pgcode", None)
        name = getattr(error.orig.diag, "constraint_name", None)
        if (code, name) != ("23514", constraint):
            raise
        after = snapshot()
        if after != before:
            raise RuntimeError("Данные изменились после отклонения операции") from error
        print(f"[OK] {constraint}: PostgreSQL отклонил UPDATE (SQLSTATE {code})")
        print(f"     до: balance={before[0]}, stock={before[1]}")
        print(f"     после: balance={after[0]}, stock={after[1]}")

def main():
    balance, stock = snapshot()
    try_impossible(
        "ck_users_balance_non_negative",
        "UPDATE users SET balance = :balance WHERE id = :id",
        {"balance": min(balance, Decimal("0.00")) - Decimal("1.00"), "id": 1},
    )
    try_impossible(
        "ck_products_stock_non_negative",
        "UPDATE products SET stock = :stock WHERE id = :id",
        {"stock": min(stock, 0) - 1, "id": 1},
    )
    print("Оба UPDATE отклонены, исходные значения сохранились")

if __name__ == "__main__":
    main()