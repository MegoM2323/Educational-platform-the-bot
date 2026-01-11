# Миграции и модели - Backup

## Дата создания backup
**2026-01-11 13:09:27** (UTC)

## Git состояние
**Commit hash:** `b1bdd0f89c5c129b582eaa3543377014d0b428ee`

**Branch:** main

## Содержание backup

### Миграции (162 файла)
Структура директории `migrations/`:
```
backup/migrations/
├── accounts/        (20 миграций)
├── assignments/     (18 миграций)
├── chat/            (19 миграций)
├── core/            (6 миграций)
├── invoices/        (7 миграций)
├── knowledge_graph/ (4 миграций)
├── materials/       (16 миграций)
├── notifications/   (18 миграций)
├── payments/        (7 миграций)
├── reports/         (16 миграций)
├── scheduling/      (16 миграций)
└── applications/    (3 миграций)
```

Все миграции скопированы как есть, включая:
- Начальные миграции (0001_initial.py)
- Изменения моделей (alter_*.py)
- Оптимизация индексов (add_optimization_indexes.py)
- Миграции слияния (merge_*.py)

### Модели (12 файлов)
Структура директории `models/`:
```
backup/models/
├── accounts.py
├── applications.py
├── assignments.py
├── chat.py
├── core.py
├── invoices.py
├── knowledge_graph.py
├── materials.py
├── notifications.py
├── payments.py
├── reports.py
├── scheduling.py
```

## Как использовать restore скрипт

### 1. Вручную просмотреть файлы
```bash
ls -la backup/migrations/
ls -la backup/models/
```

### 2. Восстановить все миграции и модели
```bash
chmod +x backup/restore_migrations.sh
./backup/restore_migrations.sh
```

Скрипт:
- Копирует все миграции в их оригинальные местоположения
- Копирует все models.py в их оригинальные местоположения
- Выводит информацию о каждом восстановленном файле
- Показит статистику в конце

### 3. Проверить результаты
```bash
cd backend
python manage.py showmigrations
git status
```

### 4. Если есть конфликты
```bash
# Проверить изменения
git diff

# Отменить изменения если нужно
git checkout backend/*/migrations/
git checkout backend/*/models.py
```

## Когда использовать restore

### Сценарий 1: Случайное удаление миграций
```bash
# Если вы случайно удалили миграции
./backup/restore_migrations.sh

# Проверьте git diff перед apply
python manage.py migrate
```

### Сценарий 2: Конфликты при merge
```bash
# Если конфликты при git merge
./backup/restore_migrations.sh

# Получите чистое состояние, потом разберитесь с конфликтами
```

### Сценарий 3: Откат структуры БД
```bash
# Если нужно откатить структуру БД на это состояние
./backup/restore_migrations.sh

# Затем откатите миграции (если нужно)
cd backend
python manage.py migrate accounts 0019  # или нужный номер
```

## Важные замечания

- **BACKUP НЕ СОДЕРЖИТ ДАННЫЕ** - это только миграции и определения моделей, не сами данные БД
- **Для восстановления данных** используйте БД бэкапы
- **RESTORE ПЕРЕЗАПИШЕТ ФАЙЛЫ** - если у вас есть несохраненные изменения, сделайте `git commit` перед запуском
- **Git tracking** - все файлы отслеживаются git, поэтому `git status` покажет любые изменения

## Структура backup

```
backup/
├── README.md                    # Этот файл
├── MIGRATIONS_LIST.txt         # Список всех скопированных файлов
├── restore_migrations.sh       # Скрипт восстановления
├── migrations/                 # Все миграции из backend/*/migrations/
│   ├── accounts/
│   ├── assignments/
│   └── ... (10 других приложений)
└── models/                     # Все models.py из backend/*/
    ├── accounts.py
    ├── assignments.py
    └── ... (10 других моделей)
```

## Команды для проверки

### Проверить что скопировалось
```bash
find backup/migrations -name "*.py" | wc -l  # Должно быть 162
find backup/models -name "*.py" | wc -l      # Должно быть 12
```

### Сравнить backup с текущим состоянием
```bash
# Миграции
diff <(find backend/accounts/migrations -name "*.py" | sort) \
     <(find backup/migrations/accounts -name "*.py" | sort)

# Модели
diff backend/accounts/models.py backup/models/accounts.py
```

### Список файлов в backup
```bash
cat backup/MIGRATIONS_LIST.txt
```

## История версий бэкапов

| Дата | Commit | Приложения | Миграции | Статус |
|------|--------|-----------|----------|--------|
| 2026-01-11 | b1bdd0f | 12 apps | 162 файлов | текущий |

## Контакты

При вопросах о restore процессе см. git log:
```bash
git log --oneline | head
```
