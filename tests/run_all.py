"""Запускает все тесты проекта и показывает итог. Запуск: py tests/run_all.py
Нужны зависимости из requirements.txt. Наборы, отмеченные «БД», работают с тестовой базой
edu_platform_test в PostgreSQL (docker compose up -d); рабочая база не затрагивается. Интернет не нужен."""
import os
import subprocess
import sys

ПАПКА = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ПАПКА)
import baza_test  # noqa: E402

# (файл, описание, нужна ли база данных)
ТЕСТЫ = [
    ("test_intrebari.py", "генерация вопросов и проверка ответов", False),
    ("test_incercari.py", "время и попытки (логика)", False),
    ("test_schema.py", "ограничения схемы БД (3НФ)", True),
    ("test_repo.py", "слой доступа к данным (repo.py)", True),
    ("test_scenariu.py", "основной сценарий: преподаватель и студент", True),
    ("test_limbi.py", "двуязычные тесты RO / RU", True),
    ("test_fisiere.py", "загрузка файлов", True),
    ("test_sesiuni.py", "время, попытки и редактирование вопросов", True),
    ("test_securitate.py", "безопасность", True),
    ("test_migrare.py", "перенос данных из старой схемы", True),
]

есть_бд = baza_test.disponibila()
rezultate = []
for fisier, descriere, нужна_бд in ТЕСТЫ:
    if нужна_бд and not есть_бд:
        rezultate.append((None, fisier, descriere, "пропущен: PostgreSQL недоступен (docker compose up -d)"))
        continue
    r = subprocess.run([sys.executable, os.path.join(ПАПКА, fisier)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})
    ultima = [l for l in r.stdout.strip().splitlines() if "OK" in l][-1:] or [r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "нет вывода"]
    rezultate.append((r.returncode == 0, fisier, descriere, ultima[0]))

print()
for ok, fisier, descriere, linie in rezultate:
    semn = "⏭️" if ok is None else ("✅" if ok else "❌")
    print(semn, f"{fisier:22} {descriere:45} {linie}")
reusite = sum(1 for r in rezultate if r[0])
print(f"\nПройдено наборов: {reusite} из {len(rezultate)}")
sys.exit(0 if reusite == len(rezultate) else 1)
