-- Схема базы данных AcademIQ в третьей нормальной форме (PostgreSQL).
-- Скрипт идемпотентный: его можно выполнять повторно, существующие данные не удаляются.
--
-- users ─< tests ─< tickets ─< questions ─< options
--   │                  │            │           │
--   └──────< attempts >┘            │           │
--               └──< answers >──────┘           │
--                       └──< answer_options >───┘

-- Пользователи: преподаватели и студенты
CREATE TABLE IF NOT EXISTS users (
    id      INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email   VARCHAR(120) NOT NULL UNIQUE,
    nume    VARCHAR(100) NOT NULL,
    parola  VARCHAR(255) NOT NULL,                       -- хеш пароля (werkzeug)
    rol     VARCHAR(20)  NOT NULL CHECK (rol IN ('profesor', 'student'))
);

-- Тест (экзамен) преподавателя
CREATE TABLE IF NOT EXISTS tests (
    id               INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    profesor_id      INT          NOT NULL REFERENCES users (id),
    disciplina       VARCHAR(100) NOT NULL,
    grupa            VARCHAR(50),
    cod_acces        VARCHAR(20)  NOT NULL UNIQUE,
    data_deschidere  TIMESTAMP    NOT NULL,
    data_inchidere   TIMESTAMP    NOT NULL,
    timp_limita      INT          NOT NULL DEFAULT 60 CHECK (timp_limita > 0),          -- минуты
    incercari_max    INT          NOT NULL DEFAULT 1  CHECK (incercari_max BETWEEN 1 AND 10),
    limbi            VARCHAR(5)   CHECK (limbi IN ('ro', 'ru', 'ro,ru')),               -- NULL = язык файла
    fisier_sursa     VARCHAR(255),
    data_creare      TIMESTAMP    NOT NULL DEFAULT now(),
    CHECK (data_inchidere > data_deschidere)
);
CREATE INDEX IF NOT EXISTS ix_tests_profesor ON tests (profesor_id);

-- Билет (вариант) теста
CREATE TABLE IF NOT EXISTS tickets (
    id           INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    test_id      INT         NOT NULL REFERENCES tests (id) ON DELETE CASCADE,
    numar        INT         NOT NULL CHECK (numar >= 1),     -- «Biletul N»: название выводится из номера
    cod_acces    VARCHAR(20) NOT NULL DEFAULT '',
    avertisment  TEXT,                                        -- вопросы, заменённые запасными (без ИИ)
    UNIQUE (test_id, numar),
    UNIQUE (id, test_id)                                      -- цель составного внешнего ключа из attempts
);

-- Вопрос билета
CREATE TABLE IF NOT EXISTS questions (
    id           INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id    INT         NOT NULL REFERENCES tickets (id) ON DELETE CASCADE,
    pozitie      INT         NOT NULL CHECK (pozitie >= 0),
    tip          VARCHAR(20) NOT NULL CHECK (tip IN ('unul', 'multiplu', 'adevarat_fals', 'scurt', 'deschis')),
    text         TEXT        NOT NULL,
    explicatie   TEXT        NOT NULL DEFAULT '',
    corect_text  TEXT,          -- эталонный ответ открытого вопроса (deschis)
    corect_bool  BOOLEAN,       -- правильный ответ вопроса «верно / неверно» (adevarat_fals)
    UNIQUE (ticket_id, pozitie),
    CHECK (tip <> 'adevarat_fals' OR corect_bool IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_questions_ticket ON questions (ticket_id);

-- Варианты ответа (unul, multiplu) и допустимые краткие ответы (scurt)
CREATE TABLE IF NOT EXISTS options (
    id            INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id   INT     NOT NULL REFERENCES questions (id) ON DELETE CASCADE,
    pozitie       INT     NOT NULL CHECK (pozitie >= 0),
    text          TEXT    NOT NULL,
    este_corecta  BOOLEAN NOT NULL,
    UNIQUE (question_id, pozitie)
);
CREATE INDEX IF NOT EXISTS ix_options_question ON options (question_id);

-- Попытка студента. trimis_la IS NULL - попытка ещё идёт.
-- test_id повторяет tickets.test_id ради ограничения UNIQUE (test_id, student_id, nr);
-- это допустимо в 3НФ, т.к. test_id входит в возможный ключ (простой атрибут).
CREATE TABLE IF NOT EXISTS attempts (
    id                INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    test_id           INT       NOT NULL,
    ticket_id         INT       NOT NULL,
    student_id        INT       NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    nr                INT       NOT NULL CHECK (nr >= 1),
    inceput           TIMESTAMP NOT NULL,
    trimis_la         TIMESTAMP,
    feedback_general  TEXT      NOT NULL DEFAULT '',
    corectat_automat  BOOLEAN   NOT NULL DEFAULT TRUE,
    FOREIGN KEY (ticket_id, test_id) REFERENCES tickets (id, test_id) ON DELETE CASCADE,
    UNIQUE (test_id, student_id, nr),
    CHECK (trimis_la IS NULL OR trimis_la >= inceput)
);
CREATE INDEX IF NOT EXISTS ix_attempts_student ON attempts (student_id);
CREATE INDEX IF NOT EXISTS ix_attempts_ticket ON attempts (ticket_id, test_id);

-- Ответ на один вопрос в рамках попытки
CREATE TABLE IF NOT EXISTS answers (
    id                  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    attempt_id          INT     NOT NULL REFERENCES attempts (id) ON DELETE CASCADE,
    question_id         INT     NOT NULL REFERENCES questions (id) ON DELETE CASCADE,
    raspuns_text        TEXT,                -- scurt, deschis
    raspuns_bool        BOOLEAN,             -- adevarat_fals
    nota                NUMERIC(4, 2) CHECK (nota BETWEEN 0 AND 10),
    feedback            TEXT    NOT NULL DEFAULT '',
    verificare_manuala  BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (attempt_id, question_id)
);
CREATE INDEX IF NOT EXISTS ix_answers_question ON answers (question_id);

-- Выбранные студентом варианты (unul, multiplu): связь «многие-ко-многим» answers - options
CREATE TABLE IF NOT EXISTS answer_options (
    answer_id  INT NOT NULL REFERENCES answers (id) ON DELETE CASCADE,
    option_id  INT NOT NULL REFERENCES options (id) ON DELETE CASCADE,
    PRIMARY KEY (answer_id, option_id)
);
CREATE INDEX IF NOT EXISTS ix_answer_options_option ON answer_options (option_id);

-- Итог попытки: оценка не хранится, а вычисляется из оценок за вопросы
CREATE OR REPLACE VIEW v_rezultate AS
SELECT a.id                                         AS attempt_id,
       a.test_id,
       a.ticket_id,
       t.numar                                      AS numar_bilet,
       a.student_id,
       u.email                                      AS email_student,
       u.nume                                       AS nume_student,
       a.nr,
       a.inceput,
       a.trimis_la,
       ROUND(AVG(r.nota), 2)                        AS nota,
       COALESCE(bool_or(r.verificare_manuala), FALSE) AS verificare_manuala,
       a.feedback_general,
       a.corectat_automat
FROM attempts a
JOIN tickets t ON t.id = a.ticket_id
JOIN users u   ON u.id = a.student_id
LEFT JOIN answers r ON r.attempt_id = a.id
GROUP BY a.id, t.numar, u.email, u.nume;
