"""Быстрая проверка подключения к ИИ. Запуск: py tests/test_ai.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # корень проекта
import os
import requests
import intrebari as I

baza = os.environ.get("AI_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
cheie = os.environ.get("AI_API_KEY", "").strip()
model = os.environ.get("AI_MODEL", "openai/gpt-oss-120b")
print("Сервис:", baza if cheie else "Pollinations (ключ AI_API_KEY не задан)")
print("Модель:", model if cheie else "openai")

raspuns = I.apel_ai("Răspunde doar cu cuvântul: OK", max_tokens=50, incercari=1)
print("Ответ ИИ:", repr(raspuns))
if raspuns:
    print("РАБОТАЕТ")
else:
    print("НЕ РАБОТАЕТ: причина в строке 'AI: status ...' выше.")
    if cheie:
        try:
            r = requests.get(baza + "/models", headers={"Authorization": f"Bearer {cheie}"}, timeout=20)
            if r.status_code == 200:
                ids = sorted(m.get("id", "") for m in r.json().get("data", []))
                print("Доступные модели (впишите одну в .env как AI_MODEL=...):")
                for i in ids:
                    print("  ", i)
            else:
                print("Список моделей недоступен, статус:", r.status_code)
        except Exception as e:
            print("Не удалось получить список моделей:", e)
