# Образ приложения AcademIQ (Flask). База данных - отдельный сервис в docker-compose.yml.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt gunicorn==23.0.0

COPY . .
RUN mkdir -p uploads

EXPOSE 5000

# Один процесс с потоками: таблицы создаются один раз при старте (init_db),
# долгий таймаут - генерация вопросов через ИИ может занимать минуты.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", "--timeout", "600", "app:app"]
