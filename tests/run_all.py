"""Запускает все тесты проекта и показывает итог. Запуск: py tests/run_all.py
(нужны установленные зависимости из requirements.txt; база данных и интернет не нужны)"""
import os
import subprocess
import sys

ПАПКА = os.path.dirname(os.path.abspath(__file__))
ТЕСТЫ = [
    ("test_intrebari.py", "генерация вопросов и проверка ответов"),
    ("test_incercari.py", "время и попытки (логика)"),
    ("test_scenariu.py", "основной сценарий: преподаватель и студент"),
    ("test_limbi.py", "двуязычные тесты RO / RU"),
    ("test_fisiere.py", "загрузка файлов"),
    ("test_sesiuni.py", "время, попытки и редактирование вопросов"),
    ("test_securitate.py", "безопасность"),
]

rezultate = []
for fisier, descriere in ТЕСТЫ:
    r = subprocess.run([sys.executable, os.path.join(ПАПКА, fisier)], capture_output=True, text=True)
    ultima = [l for l in r.stdout.strip().splitlines() if "OK" in l][-1:] or [r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "нет вывода"]
    rezultate.append((r.returncode == 0, fisier, descriere, ultima[0]))

print()
for ok, fisier, descriere, linie in rezultate:
    print(("✅" if ok else "❌"), f"{fisier:22} {descriere:45} {linie}")
reusite = sum(1 for r in rezultate if r[0])
print(f"\nПройдено наборов: {reusite} из {len(rezultate)}")
sys.exit(0 if reusite == len(rezultate) else 1)
