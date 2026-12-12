# ТЗ: репозитории, сервисы, сессия (кофейня «Зёрна»)

Приоритеты: **[A]** обязательно для экзамена, **[B]** желательно для 4-5, **[C]** по желанию.

## Правила слоёв

1. Файлы: `repository.py`, `services.py`, `session.py` (по одному на слой, так быстрее).
2. `repository.py` пишет только SQL и возвращает модели. Никаких проверок прав и бизнес-правил. Единственное исключение: `create_order` превращает `CheckViolation` в `ValueError`.
3. `services.py` ничего не знает про SQL. Импорт: `import repository as repo`. Все проверки, права, валидация и запись в журнал здесь.
4. Окна импортируют только `services` и `session`, никогда `repository` и `db`.
5. Ошибки, которые может исправить пользователь, это `ValueError("понятный текст")`. Нет прав: `PermissionError`. Окно ловит оба и показывает `QMessageBox`.
6. SQL-параметры всегда через `%s` и кортеж или список. Сортировка только из словаря.

## Константы (в начале `services.py`)

```
STATUSES = {"new": "Новый", "preparing": "Готовится", "ready": "Готов", "cancelled": "Отменён"}
TRANSITIONS = {"new": ("preparing", "cancelled"), "preparing": ("ready", "cancelled"), "ready": (), "cancelled": ()}
LOW_STOCK_LIMIT = 5
```

Роли в БД: `client`, `barista`, `admin`. Гость это отсутствие пользователя в сессии.

---

## session.py [A]

Класс `Session` с атрибутами `user: User | None = None` и `cart: dict[int, int] = {}` (`{item_id: quantity}`). Все методы `@classmethod`.

| Метод | Возвращает | Что делает |
|---|---|---|
| `login(user)` | None | запоминает пользователя, **обнуляет** корзину новым словарём |
| `logout()` | None | `user = None`, корзина обнуляется |
| `role()` | str | `user.role_code` или `"guest"` |
| `user_id()` | int \| None | `user.id` или None |
| `has_role(*roles)` | bool | `role() in roles` |
| `require(*roles)` | None | если роли нет, `PermissionError("Недостаточно прав для этого действия")` |

---

## repository.py

Уже готово [A]: `get_menu`, `get_menu_item`, `get_categories`, `create_menu_item`, `update_menu_item`, `hide_menu_item`.

### Пользователи

**`get_user_by_login(login) -> User | None`** [A]
`SELECT u.*, r.code AS role_code FROM users u JOIN roles r ON r.id = u.role_id WHERE u.login = %s`. `fetch_one`.

**`get_users() -> list[User]`** [B]
То же с JOIN, без WHERE, `ORDER BY u.id`.

**`user_exists(login) -> bool`** [A]
`SELECT 1 AS x FROM users WHERE login = %s`. True, если строка есть.

**`create_user(login, password_hash, full_name, role_id) -> int`** [A]
`INSERT ... RETURNING id`, функция `insert`.

**`update_user(user_id, full_name, role_id, is_active) -> int`** [B]
`UPDATE users SET ... WHERE id = %s`, возвращает `rowcount`.

**`set_password(user_id, password_hash) -> int`** [B]
`UPDATE users SET password_hash = %s WHERE id = %s`.

**`get_roles() -> list[Role]`** [B]
`SELECT * FROM roles ORDER BY id`.

**`get_role_id(code) -> int | None`** [A]
`SELECT id FROM roles WHERE code = %s`. Из строки возьми `["id"]`, нет строки, вернуть None. Нужна `with DatabaseConnection() as cur`, потому что модели `Role` для одной колонки мало.

### Заказы

**`create_order(user_id, positions) -> int`** [A]
`positions` это список кортежей `(item_id, quantity, price)`.
- Всё внутри **одного** `with DatabaseConnection() as cur`.
- Считаешь `total = sum(price * quantity)`.
- `INSERT INTO orders (user_id, total) VALUES (...) RETURNING id`.
- Для каждой позиции `INSERT INTO order_items (order_id, item_id, quantity, price)`.
- `except psycopg2.errors.CheckViolation:` поднимаешь `ValueError("Недостаточно товара на складе")` с `from None`. Остаток списывает триггер, нехватку ловит `CHECK (stock >= 0)`.
- Возвращаешь `order_id`.

**`get_orders(user_id=None, status=None) -> list[Order]`** [A]
- `SELECT o.*, u.full_name AS user_name FROM orders o JOIN users u ON u.id = o.user_id`, условия `WHERE` собираешь списком, как в `get_menu`. `ORDER BY o.created_at DESC, o.id DESC`.
- Затем один запрос позиций для всех заказов: `SELECT oi.*, m.name AS item_name FROM order_items oi JOIN menu_items m ON m.id = oi.item_id WHERE oi.order_id = ANY(%s) ORDER BY oi.id`.
- Раскладываешь позиции по `order.items` через словарь `{order.id: order}`. Пустой список заказов: возвращаешь `[]` без второго запроса.

**`get_order(order_id) -> Order | None`** [A]
`get_orders` с условием по `o.id`, вернуть первый элемент или None. Можно добавить параметр `order_id=None` в `get_orders`.

**`set_order_status(order_id, status) -> int`** [A]
`UPDATE orders SET status = %s WHERE id = %s`, `execute`. Возврат остатков при отмене делает триггер.

### Журнал и мониторинг

**`add_log(user_id, action, details="") -> int`** [B]
`INSERT INTO action_log (user_id, action, details) VALUES (...) RETURNING id`. `user_id` может быть None.

**`get_log(limit=20) -> list[ActionLog]`** [B]
`SELECT l.*, u.full_name AS user_name FROM action_log l LEFT JOIN users u ON u.id = l.user_id ORDER BY l.created_at DESC, l.id DESC LIMIT %s`. Нужен именно `LEFT JOIN`: у события может не быть пользователя.

**`get_today_stats() -> dict`** [B]
Один запрос: `SELECT COUNT(*) AS orders_count, COALESCE(SUM(total), 0) AS revenue FROM orders WHERE created_at::date = CURRENT_DATE AND status <> 'cancelled'`. Вернуть словарь `{"orders_count": int, "revenue": Decimal}`.

**`get_low_stock(limit_value) -> list[MenuItem]`** [B]
`MENU_SELECT ... WHERE m.is_active AND m.stock <= %s ORDER BY m.stock, m.name`.

---

## services.py

Импорты: `hashlib`, `Decimal, InvalidOperation`, `import repository as repo`, `from session import Session`.

### Вход и регистрация

**`hash_password(password) -> str`** [A]
`hashlib.sha256(password.encode("utf-8")).hexdigest()`. Тот же алгоритм, что в `init_db.py`, иначе пароли из сида не подойдут.

**`login(login, password) -> User`** [A]
1. `login = login.strip()`. Пустой логин или пароль: `ValueError("Введите логин и пароль")`.
2. `user = repo.get_user_by_login(login)`. Нет пользователя **или** хэш не совпал: **одно и то же** `ValueError("Неверный логин или пароль")` (не подсказываем, что именно неверно).
3. `not user.is_active`: `ValueError("Учётная запись заблокирована")`.
4. `Session.login(user)`, запись в журнал (`login`), вернуть `user`.

**`login_as_guest() -> None`** [A]: `Session.logout()`.

**`logout() -> None`** [A]: запись в журнал, если пользователь был, затем `Session.logout()`.

**`register(login, full_name, password, password_repeat) -> int`** [B]
Проверки по порядку, каждая со своим текстом: имя не пустое; логин не короче 3 символов и без пробелов; пароль не короче 4; пароли совпадают; логин свободен (`user_exists`). Роль клиента через `get_role_id("client")`. Создать, записать в журнал, вернуть id.

### Меню

**`search_menu(text="", category_id=None, sort="name") -> list[MenuItem]`** [A]
`repo.get_menu(text.strip(), category_id, sort)`. Права не нужны, меню видят все.

**`get_categories() -> list[Category]`** [A]: прокси к репозиторию.

**`list_menu_for_manage(text="") -> list[MenuItem]`** [A]
`Session.require("barista", "admin")`, затем `repo.get_menu(text.strip(), include_inactive=True)`.

**`save_menu_item(item_id, name, description, price, stock, category_id, image, is_active) -> int`** [A]
`Session.require("barista", "admin")`, затем валидация по порядку:
1. `name` после `strip()` не пустое и не длиннее 150: `ValueError("Введите название")`.
2. `price`: заменить запятую на точку, `Decimal(...)`. `InvalidOperation` превращаешь в `ValueError("Цена должна быть числом")`. Меньше или равно 0: `ValueError("Цена должна быть больше нуля")`.
3. `stock`: `int(...)`. Не число: `ValueError("Остаток должен быть целым числом")`. Меньше 0: `ValueError("Остаток не может быть отрицательным")`.
4. `category_id is None`: `ValueError("Выберите категорию")`.
5. `image` пустую строку превратить в `None`.
6. `item_id is None`: `repo.create_menu_item`, иначе `repo.update_menu_item`. Запись в журнал. Вернуть id.

**`hide_menu_item(item_id) -> None`** [A]
`require("barista", "admin")`, `repo.hide_menu_item`, запись в журнал.

### Корзина (всё хранится в `Session.cart`)

**`cart_add(item_id) -> None`** [A]
`require("client")`. Позиция не найдена или `not is_active`: `ValueError("Позиция недоступна")`. `текущее + 1 > stock`: `ValueError("Больше нет в наличии")`. Иначе `Session.cart[item_id] = текущее + 1`.

**`cart_change(item_id, delta) -> None`** [A]
`require("client")`. `новое = текущее + delta`. Меньше или равно 0: удалить из корзины и выйти. Больше остатка: `ValueError("Больше нет в наличии")`. Иначе записать.

**`cart_remove(item_id) -> None`** [A]: `Session.cart.pop(item_id, None)`.

**`cart_clear() -> None`** [A]: `Session.cart.clear()`.

**`cart_items() -> list[tuple[MenuItem, int]]`** [A]
Для каждого id в корзине `repo.get_menu_item`. Если позиции нет или она скрыта, **удали её из корзины** и пропусти. Результат отсортирован по названию.

**`cart_total(items=None) -> Decimal`** [A]
Сумма `item.price * quantity`. Если `items` не передан, берёт `cart_items()`. Пустая корзина: `Decimal(0)`.

**`cart_count() -> int`** [A]: сумма количеств в корзине.

### Заказы

**`checkout() -> int`** [A]
`require("client")`. `items = cart_items()`. Пусто: `ValueError("Корзина пуста")`. `positions = [(i.id, qty, i.price) ...]`. `order_id = repo.create_order(Session.user_id(), positions)`. Потом `cart_clear()`, запись в журнал (`order_created`, текст «Заказ №N, сумма S»), вернуть id. **Очищать корзину только после успешного создания.**

**`my_orders() -> list[Order]`** [A]
`require("client")`, `repo.get_orders(user_id=Session.user_id())`.

**`all_orders(status=None) -> list[Order]`** [A]
`require("barista", "admin")`, `repo.get_orders(status=status)`.

**`change_order_status(order_id, new_status) -> None`** [A]
`require("barista", "admin")`. Порядок проверок:
1. `new_status not in STATUSES`: `ValueError("Неизвестный статус")`.
2. `order = repo.get_order(order_id)`, нет: `ValueError("Заказ не найден")`.
3. `new_status not in TRANSITIONS[order.status]`: `ValueError("Нельзя перевести заказ из «...» в «...»")` (подставь русские названия из `STATUSES`).
4. `repo.set_order_status`, запись в журнал.

**`cancel_my_order(order_id) -> None`** [A]
`require("client")`. Заказа нет **или** он чужой: `ValueError("Заказ не найден")` (одинаково, не раскрываем чужие заказы). Статус не `new`: `ValueError("Отменить можно только новый заказ")`. Иначе `set_order_status(order_id, "cancelled")`, запись в журнал.

### Пользователи и роли

**`list_users() -> list[User]`** [B]: `require("admin")`, `repo.get_users()`.

**`list_roles() -> list[Role]`** [B]: `repo.get_roles()`.

**`save_user(user_id, login, full_name, password, role_id, is_active) -> int`** [B]
`require("admin")`. Имя не пустое, роль выбрана.
- **Создание** (`user_id is None`): логин не короче 3 и без пробелов, пароль не короче 4, логин свободен.
- **Редактирование:** если `user_id == Session.user_id()` и (`not is_active` или роль не админская), `ValueError("Нельзя заблокировать или разжаловать самого себя")`. Затем `update_user`. Если пароль не пустой, проверить длину и `set_password`.
- Запись в журнал.

### Мониторинг

**`get_dashboard() -> dict`** [B]
`require("barista", "admin")`. Один словарь, который окно просто показывает:
```
{
  "orders_today": int,
  "revenue_today": Decimal,
  "avg_check": Decimal,
  "low_stock_count": int,
  "low_stock": list[MenuItem],
  "log": list[ActionLog],
}
```
`avg_check = revenue / orders_count`, а если заказов 0, то `Decimal(0)`. `low_stock = repo.get_low_stock(LOW_STOCK_LIMIT)`, `low_stock_count = len(low_stock)`, `log = repo.get_log(20)`.

### Запись в журнал

**`log(action, details="") -> None`** (внутренняя, [B])
`repo.add_log(Session.user_id(), action, details)`. Во всех сервисах выше «запись в журнал» это вызов `log(...)`. Если журнал недоступен, он не должен ломать основное действие, поэтому вызывай его **после** успешной операции.

---

## Порядок работы и контрольные точки

| Этап | Что пишешь | Контроль (консольный скрипт, окон нет) | Время |
|---|---|---|---|
| 1 | `get_user_by_login`, `user_exists`, `create_user`, `get_role_id` | печать пользователя `client` с `role_code` | 20 мин |
| 2 | `session.py` + `hash_password`, `login`, `logout` | неверный пароль даёт ошибку, верный даёт роль в `Session.role()` | 25 мин |
| 3 | `cart_*` + `search_menu`, `get_categories` | гость не может добавить (PermissionError), клиент добавляет, сверх остатка ошибка | 30 мин |
| 4 | `create_order`, `get_orders`, `get_order`, `set_order_status` | оформил заказ: остаток уменьшился, корзина пуста, отмена вернула остаток | 40 мин |
| 5 | `checkout`, `my_orders`, `all_orders`, `change_order_status`, `cancel_my_order` | недопустимый переход статуса отклонён, чужой заказ не отменить | 35 мин |
| 6 | `save_menu_item`, `hide_menu_item`, `list_menu_for_manage`, валидация | кривая цена, отрицательный остаток, права клиента | 30 мин |
| 7 | пользователи, журнал, мониторинг, регистрация | дубль логина, самоблокировка админа, цифры дашборда | 40 мин |

Время для первого прохода. Цель к экзамену: этапы 1-6 за 1 час.

## Готово, когда (проверь все пункты)

- [ ] Все функции этапов 1-6 пройдены консольным скриптом.
- [ ] Ни в одном сервисе нет SQL, ни в одной функции репозитория нет `Session`.
- [ ] Ни одна функция не использует f-строки с пользовательским вводом в SQL (кроме `ORDER BY` из словаря).
- [ ] Каждая публичная функция сервиса, которая меняет данные, проверяет роль.
- [ ] Оформление заказа проверено при нехватке остатка: заказ не создался, корзина осталась.