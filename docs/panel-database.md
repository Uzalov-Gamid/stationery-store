# Служебная база веб-панели

[ER-диаграмма для печати](screens/panel-database.png) · [Схема draw.io](screens/panel-database.drawio) · [База магазина](database.md)

В [настройках Django](../panel/settings.py) файл `panel.sqlite3` хранит учётные записи сотрудников, права и сеансы. [Панель](../panel/views.py) проверяет признаки `is_active` и `is_staff` во всех четырёх разделах. Для каталога, заказов, [покупателей и отзывов](../panel/management.py) она открывает общую базу магазина `store.sqlite3` [версии 6](screens/database-v6.png). Между файлами нет внешних ключей. Идентификаторы сотрудников Django и покупателей магазина независимы.

При первом запуске [web.py](../web.py) создаёт локальную учётную запись администратора `manager` в `auth_user`. После проверки сеанса панели для чтения и сборки заказов используется роль `staff` из таблицы `users` магазина. [Смена пароля](web-panel.md#запуск-и-вход) выполняется в терминале.

После миграций Django 6.0.11 в пустой базе созданы **9 таблиц Django с 36 полями и 7 внешними ключами**. Вместе с внутренней таблицей SQLite на схеме 10 таблиц и 38 полей. Структура сверена по `sqlite_master` и командам `PRAGMA table_info`, `foreign_key_list`, `index_list` и `index_info`.

Блокировка покупателя меняет `accounts.blocked` и `accounts.session_version` в базе магазина. Скрытие отзыва меняет `reviews.hidden` и `reviews.revision` там же. Оба действия сохраняют учётную запись сотрудника и его сеанс в Django. [Схема взаимодействия](screens/architecture.png) показывает назначение каждого файла.

## Поля и ограничения

В восьми таблицах Django ключ `id` объявлен как `INTEGER PRIMARY KEY AUTOINCREMENT`. У сеанса ключ строковый. Все внешние ключи имеют тип `INTEGER`. В таблицах Django только `auth_user.last_login` допускает `NULL`. В таблице ниже приведены объявленные типы SQLite. Длина в `VARCHAR(n)` сама по себе не задаёт проверку длины строки в SQLite.

| Таблица | Назначение, поля и ограничения |
|---|---|
| `auth_user` | Учётная запись. Уникальный `username`, имя `first_name` и фамилия `last_name` имеют тип `VARCHAR(150)`. Поле `password` хранит кодированное значение пароля в `VARCHAR(128)`, `email` имеет тип `VARCHAR(254)`. Флаги `is_active`, `is_staff` и `is_superuser` имеют тип `BOOL`, даты `last_login` и `date_joined` — `DATETIME` |
| `auth_group` | Группа сотрудников с уникальным названием `name VARCHAR(150)` |
| `django_content_type` | Модель Django. Пара `(app_label, model)` уникальна, оба поля имеют тип `VARCHAR(100)` |
| `auth_permission` | Право для модели. Поля `codename VARCHAR(100)` и `name VARCHAR(255)` задают код и название. Уникальна пара `(content_type_id, codename)` |
| `auth_user_groups` | Членство в группе. Уникальна пара `(user_id, group_id)` |
| `auth_group_permissions` | Назначение права группе. Уникальна пара `(group_id, permission_id)` |
| `auth_user_user_permissions` | Личное право сотрудника. Уникальна пара `(user_id, permission_id)` |
| `django_session` | Сеанс. Ключ `session_key VARCHAR(40)`, данные `session_data TEXT`, индексированное время окончания `expire_date DATETIME`. Отдельного поля пользователя и внешнего ключа на `auth_user` нет |
| `django_migrations` | Журнал миграций. Поля `app` и `name` имеют тип `VARCHAR(255)`, время применения `applied` — `DATETIME` |
| `sqlite_sequence` | SQLite ведёт счётчики `AUTOINCREMENT`. Имя таблицы `name` и счётчик `seq` не имеют объявленного типа. Первичного и внешних ключей нет |

## Связи

У всех семи связей кратность **1 → 0..***. Строка дочерней таблицы обязательно ссылается на одну родительскую запись по каждому внешнему ключу. У родительской записи может быть любое число дочерних строк, включая ноль.

| Родительский ключ | Дочерние поля |
|---|---|
| `auth_user.id` | `auth_user_groups.user_id`, `auth_user_user_permissions.user_id` |
| `auth_group.id` | `auth_user_groups.group_id`, `auth_group_permissions.group_id` |
| `auth_permission.id` | `auth_group_permissions.permission_id`, `auth_user_user_permissions.permission_id` |
| `django_content_type.id` | `auth_permission.content_type_id` |

Три таблицы назначений реализуют связи «многие ко многим». Проверка внешних ключей отложена до фиксации транзакции. Для обновления и удаления в SQLite указано `NO ACTION`. Таблицы сеансов, миграций и счётчиков не участвуют во внешних связях.
