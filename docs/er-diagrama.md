# ER-диаграмма базы данных AcademIQ (3НФ)

Схема описана в [`schema.sql`](../schema.sql). Картинки для текста работы: [`er-diagrama.png`](er-diagrama.png)
(2720×1640) и [`er-diagrama.svg`](er-diagrama.svg) (вектор); исходник вёрстки — [`er-diagrama.html`](er-diagrama.html).

![ER-диаграмма](er-diagrama.png)

```mermaid
erDiagram
    users ||--o{ tests : "создаёт (profesor_id)"
    tests ||--|{ tickets : "состоит из"
    tickets ||--|{ questions : "содержит"
    questions ||--o{ options : "имеет варианты"
    users ||--o{ attempts : "проходит (student_id)"
    tickets ||--o{ attempts : "выдан в (ticket_id, test_id)"
    attempts ||--|{ answers : "включает"
    questions ||--o{ answers : "отвечен в"
    answers ||--o{ answer_options : "выбраны"
    options ||--o{ answer_options : "выбран в"

    users {
        int id PK
        varchar email UK
        varchar nume
        varchar parola "хеш"
        varchar rol "CHECK profesor|student"
    }
    tests {
        int id PK
        int profesor_id FK
        varchar disciplina
        varchar grupa
        varchar cod_acces UK
        timestamp data_deschidere
        timestamp data_inchidere "CHECK > data_deschidere"
        int timp_limita "CHECK > 0"
        int incercari_max "CHECK 1..10"
        varchar limbi "ro | ru | ro,ru | NULL"
        varchar fisier_sursa
        timestamp data_creare
    }
    tickets {
        int id PK
        int test_id FK
        int numar "UNIQUE (test_id, numar)"
        varchar cod_acces
        text avertisment
    }
    questions {
        int id PK
        int ticket_id FK
        int pozitie "UNIQUE (ticket_id, pozitie)"
        varchar tip "CHECK 5 типов"
        text text
        text explicatie
        text corect_text "эталон (deschis)"
        boolean corect_bool "ответ (adevarat_fals)"
    }
    options {
        int id PK
        int question_id FK
        int pozitie
        text text
        boolean este_corecta
    }
    attempts {
        int id PK
        int test_id FK
        int ticket_id FK
        int student_id FK
        int nr "UNIQUE (test_id, student_id, nr)"
        timestamp inceput
        timestamp trimis_la "NULL = попытка идёт"
        text feedback_general
        boolean corectat_automat
    }
    answers {
        int id PK
        int attempt_id FK
        int question_id FK
        text raspuns_text
        boolean raspuns_bool
        numeric nota "0..10"
        text feedback
        boolean verificare_manuala
    }
    answer_options {
        int answer_id PK, FK
        int option_id PK, FK
    }
```

## Связи и правила удаления

| Связь | Кратность | При удалении родителя |
|---|---|---|
| users → tests (`profesor_id`) | 1 : N | запрещено (NO ACTION), пока у преподавателя есть тесты |
| tests → tickets | 1 : N | CASCADE |
| tickets → questions | 1 : N | CASCADE |
| questions → options | 1 : N | CASCADE |
| users → attempts (`student_id`) | 1 : N | CASCADE |
| tickets → attempts (`ticket_id`, `test_id`) | 1 : N | CASCADE (составной внешний ключ) |
| attempts → answers | 1 : N | CASCADE |
| questions → answers | 1 : N | CASCADE |
| answers ↔ options через `answer_options` | M : N | CASCADE |

Представление **`v_rezultate`** не является таблицей: оно вычисляет итоговую оценку попытки
`ROUND(AVG(answers.nota), 2)` и признак ручной проверки, поэтому оценка нигде не хранится дважды.

## Как схема приведена к 3НФ

| Было (две таблицы, JSONB) | Нарушение | Стало |
|---|---|---|
| `tests.bilete`, `tests.raspunsuri`, `tests.sesiuni` — списки внутри ячейки | 1НФ: повторяющиеся группы | таблицы `tickets`, `questions`, `options`, `attempts`, `answers`, `answer_options` |
| варианты ответа и выбранные варианты — массивы | 1НФ: неатомарные значения | строки `options` и связь M:N `answer_options` |
| `tests.profesor_nume` | 3НФ: `id → profesor → nume` (транзитивная зависимость) | только `profesor_id`, имя берётся из `users` |
| название билета «Biletul N» | производный атрибут | хранится только `numar` |
| `limbi` в каждом билете | факт уровня теста повторялся в каждом билете | `tests.limbi` |
| итоговая оценка попытки | производная от оценок за вопросы | вычисляется в `v_rezultate` |
| имя студента и название билета в записи ответа | копии атрибутов других сущностей | соединения (JOIN) |
| даты в `VARCHAR` | нет проверки домена | `TIMESTAMP` и `CHECK` |

**Сознательный компромисс в `attempts`.** Колонка `test_id` функционально зависит от `ticket_id`
(`ticket_id → test_id`), а `ticket_id` не является ключом. Это не нарушает 3НФ: `test_id` входит в возможный ключ
(`test_id`, `student_id`, `nr`), то есть является простым (первичным) атрибутом, а 3НФ допускает зависимости
неключевого детерминанта от простого атрибута. Однако НФБК здесь не выполняется. `test_id` оставлен ради ограничения
«номер попытки уникален в пределах теста и студента» (`UNIQUE (test_id, student_id, nr)`). Согласованность
`test_id` с билетом гарантирует составной внешний ключ `(ticket_id, test_id) → tickets(id, test_id)`.
