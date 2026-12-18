# 🎓 EduPlatform (QuizAI) — Заманауи Білім Беру және Тестілеу Платформасы

Заманауи микросервистік архитектураға негізделген, оқытушылар мен студенттерге арналған толық циклді (full-stack) білім беру жүйесі. Жобада жергілікті **Ollama AI**, **Keycloak OIDC** қауіпсіздік жүйесі, **PostgreSQL 18** және **Next.js** қолданылады.

---

## 🚀 Жылдам бастау (Python, Node.js, PostgreSQL орнатылмаған компьютерге)

### 1. Алдын ала талаптар
* **Docker Desktop** (Windows жүйесінде **WSL 2** қосылған болуы шарт)
* **Git**
* **Ресурстар:** кемінде **8 ГБ RAM** (жергілікті Ollama моделімен 12–16 ГБ ұсынылады) және **5 ГБ** бос диск орны

### 2. Іске қосу (3 команда)

```bash
# 1. Репозиторийді көшіріп алу
git clone https://github.com/mansur0xx/kursss.git
cd kursss

# 2. Орта айнымалыларын жасау
cp .env.example .env
# .env файлында <change-me-...> орнына өз мәндеріңізді жазыңыз:
# POSTGRES_PASSWORD, KEYCLOAK_ADMIN_PASSWORD, KEYCLOAK_CLIENT_SECRET
# (қажет болса HTTP_PORT портын өзгертіңіз, әдепкі: 8080)

# 3. Барлық сервистерді жинап іске қосу
docker compose up --build -d

# (Қосымша, 18-сабақ) Redis кэш + RabbitMQ + Worker-мен бірге көтеру:
docker compose --profile full up --build -d
```

Іске қосылғанын тексеру (`api: healthy`, `migrate: Exited (0)`):
```bash
docker compose ps -a
```

### 3. Ашылатын адрестер (`http://localhost:8080` немесе `.env`-тегі `HTTP_PORT`)

| Мекенжай | Сипаттамасы |
|---|---|
| `http://localhost:8080/` | Негізгі веб-қосымша (Next.js) |
| `http://localhost:8080/api/docs` | FastAPI Swagger API құжаттамасы |
| `http://localhost:8080/api/health` | Жүйе күйі (`database`, `llm`) |

* **Демо кіру (Keycloak `quizai` realm):** `teacher@demo.kz`, `student@demo.kz`, `admin@demo.kz` — **құпиясөздерді оқытушыдан алыңыз** (қауіпсіздік мақсатында README-ге жазылмайды).

### 4. Әлсіз компьютер және тоқтату

* **Әлсіз компьютер / Ollama жоқ кезде:** `.env` файлында `LLM_PROVIDER=fake` деп орнатыңыз — жүйе ауыр модельсіз жылдам жұмыс істейді.
* **Күнделікті командалар:**
  * `docker compose logs -f api migrate` — сервистердің логын қарау
  * `docker compose exec db psql -U quizai quizai` — дерекқорға кіру
  * `docker compose down` — контейнерлерді тоқтату (**деректер сақталады**)
  * `docker compose down -v` — ⚠️ **volume-ды да өшіреді, барлық дерек жоғалады!** Пайдаланушыдан сұрамай орындамаңыз.

### 5. 🤖 AI функциясы (13–14-сабақ)

* **Жергілікті модельді жүктеу:** `ollama pull qwen2.5-coder:3b` (немесе `.env`-те `LLM_PROVIDER=fake` арқылы модельсіз тексеру).
* **Эндпоинт:** `POST /api/ai/generate-questions` (`teacher` / `admin`) — мәтіннен (`50..6000` таңба, `count: 1..10`) тест сұрақтарын құрады және `source: "ai"` немесе LLM қолжетімсіз болса `source: "fallback"` + `warning` қайтарады.
* **Қауіпсіздік және бақылау:** AI қайтарған сұрақтар дерекқорға автоматты сақталмайды — оқытушы алдымен тексеріп, қолмен сақтайды; пайдаланушы мәтіні логқа жазылмайды.

### 6. 🌍 Интернетке шығару — Cloudflare Quick Tunnel (20-сабақ)

Жобаны роутерде порт ашпай HTTPS арқылы интернетке шығару үшін `tunnel` профилін қолданыңыз (толық нұсқаулық: [`docs/deploy.md`](docs/deploy.md)):

```bash
# 1. Туннельді көтеру
docker compose --profile tunnel up -d cloudflared

# 2. Туннель адресін .env ішіндегі PUBLIC_URL өрісіне жазу
python3 scripts/tunnel_url.py

# 3. Сервистерді жаңа PUBLIC_URL-мен қайта көтеру
docker compose --profile tunnel up -d --build

# 4. Keycloak (quizai-web) ішіне Valid redirect URIs (<PUBLIC_URL>/*) және Web origins (<PUBLIC_URL>) қосып, smoke-тексеру жүргізу:
python3 scripts/smoke.py https://<your-tunnel>.trycloudflare.com
```

---

## 🛠️ Технологиялық Стек

| Қабат | Қолданылған технологиялар |
|---|---|
| **Frontend** | **Next.js 16** (React 19, App Router, TypeScript, Tailwind CSS, Lucide Icons) |
| **Backend** | **FastAPI** (Python 3.11+, Pydantic v2, Uvicorn, aiofiles) |
| **Деректер қоры** | **PostgreSQL 16**, **SQLAlchemy 2** (Async / `asyncpg`), **Alembic** (миграциялар) |
| **Аутентификация (IAM)** | **Keycloak 24** (OIDC, OAuth2, RBAC: `student`, `teacher`, `admin`) |
| **Жергілікті AI (LLM)** | **Ollama** (`llama3.2`, сұрақтар генерациясы, жауаптарды талдау) |
| **Асинхронды өңдеу** | **RabbitMQ** (AMQP брокері), **Worker** (`aio-pika`), **Redis 7** (кэштеу) |
| **Инфрақұрылым** | **Docker Compose**, **Nginx** (кері прокси), **Pytest** |

---

## 🏛️ Жүйенің Архитектуралық Диаграммасы

```mermaid
flowchart TD
    Client["Пайдаланушы Браузері (Next.js 16)"]
    Nginx["Nginx Кері Прокси (Port 80)"]
    Keycloak["Keycloak IAM (Port 8080: OIDC рөлдер)"]
    Backend["FastAPI Backend (Port 8000)"]
    DB[("PostgreSQL 16")]
    Redis[("Redis Кэш")]
    RabbitMQ["RabbitMQ Брокері"]
    Worker["Фондық Worker"]
    Ollama["Жергілікті Ollama AI"]

    Client -->|Барлық сұраныстар| Nginx
    Nginx -->|Frontend беттері| Client
    Nginx -->|Аутентификация| Keycloak
    Nginx -->|API маршруттары| Backend
    Backend -->|JWT токендерін тексеру| Keycloak
    Backend -->|Деректерді жазу/оқу| DB
    Backend -->|Кэш және сессиялар| Redis
    Backend -->|Ауыр AI сұраулар| RabbitMQ
    RabbitMQ --> Worker
    Worker -->|Сұрақ генерациясы| Ollama
    Worker -->|Нәтижені сақтау| DB
```

---

## 🌟 Жобаның Негізгі Мүмкіндіктері

### 1. 👨‍🏫 Мұғалім кабинеті (`/teacher`):
* **Тест конструкторы:** уақыт шегімен (таймер) онлайн тесттер құру.
* **Ollama AI көмекшісі:** кез келген тақырып бойынша 1 батырмамен тест сұрақтарын автоматты құрастыру.
* **Үй тапсырмалары:** дедлайн белгілеп, тапсырма беру және студент жұмыстарын бағалау.
* **Бағалар журналы және Экспорт:** барлық үлгерімді кестеден көру және **Excel/CSV** форматында ведомостіні жүктеп алу.

### 2. 👨‍🎓 Студент кабинеті (`/student`):
* **Онлайн тестілеу:** 25 минуттық кері санақ таймерімен тест тапсыру.
* **Авто-бағалау:** тест аяқталған бойда нәтижені бірден есептеу (мысалы, 100%).
* **Ollama AI Ментор:** қателер мен нәтиже бойынша қазақ тілінде түсініктеме мен кеңес алу.
* **Үй жұмысы:** жауап жазу және нақты файлдарды (**PDF**, суреттер, архивтер) тіркеп тапсыру.

### 3. 🛡️ Анти-списывание (Прокторинг қорғанысы):
* **Вкладкадан шығуды бақылау (`visibilitychange`):** студент тест кезінде басқа терезеге немесе сайтқа өтсе, экранға ескерту шығады (`1/3`, `2/3`). 3 рет ереже бұзылса — тест автоматты жабылады.
* **Сұрақтар мен нұсқаларды араластыру:** әр студент үшін сұрақтар мен нұсқалар кездейсоқ тәртіппен беріледі.
* **Мәтінді көшіруді бұғаттау:** сұрақты белгілеп, көшіруге (`Ctrl+C`) тыйым салынған.

### 4. 📚 Пәндер каталогы (`/courses`):
* Мұғалім үшін жаңа курс ашу (`CS101`, `CS102`, т.б.).
* Студент үшін қалаған курсына бір батырмамен жазылу (**Enroll**) және «Менің пәндерім» қойындысын қарау.

### 5. 🔔 Жедел Хабарламалар (Notifications):
* Жоғарғы мәзірде жаңа бағалар мен жарияланған тесттер туралы қалқымалы интерактивті қоңырауша.

### 6. 👤 Жеке Профиль және Марапаттар (`/profile`):
* Пайдаланушының жеке ақпараты, GPA орташа үлгерім балы және цифрлық жетістік белгілері (**Badges**).

---

## 🛠️ Жергілікті дамыту режимінде (Local Dev, Docker-сіз)

Docker Compose арқылы іске қосу жоғарыдағы **«Жылдам бастау»** бөлімінде берілген. Ал сервистерді бөлек дамыту режимінде қосу үшін:

```bash
# 1. Frontend-ті қосу (Next.js):
cd web
npm install
npm run dev

# 2. Backend-ті қосу (FastAPI):
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

---

## 🧪 Тестілеу (`pytest`)

Backend тесттері бөлек `*_test` дерекқорында (`conftest.py` ішіндегі `clean_state` фикстурасы арқылы) оқшауланып орындалады және сыртқы Keycloak не Ollama серверлерін талап етпейді.

```bash
cd backend

# Барлық тесттерді қысқаша іске қосу
pytest -q

# Шекаралық мәндер мен 401 қорғаныс торын толық көру
pytest -v tests/test_boundaries.py

# Атауы бойынша сүзу
pytest -q -k boundaries

# Алғашқы қатеде тоқтау
pytest -x

# Тек соңғы рет құлаған тесттерді қайта іске қосу
pytest --lf
```

Негізгі тест файлдары:
* `tests/conftest.py` — `*_test` дерекқоры және әр тест алдында кестелерді тазалайтын `clean_state` фикстурасы.
* `tests/test_boundaries.py` — `@pytest.mark.parametrize` арқылы кіріс шекаралары (`422` + `loc` тексеруі) және барлық қорғалған маршруттардың `401` торы.
* `tests/test_keycloak.py` — OIDC/JWKS тексеруі және параллель алғашқы кіру регрессиялық тесті (`test_concurrent_first_login_does_not_fail`).
* `tests/test_api_modules.py` — толық API циклі және AI сұрақтарының `source` өрісін сақтау регрессиялық тесті (`test_ai_questions_keep_their_source`).
* `tests/test_llm_client.py` — Ollama / fallback және `LLMError` тесттері.
* `tests/test_ai.py` — `POST /api/ai/generate-questions` (`FakeLLMClient`, `BrokenLLM` → fallback, жарамсыз JSON → fallback, `403`, `422`, `fallback_questions` инварианты).
* `scripts/tests/` — `scripts/tunnel_url.py` және `scripts/smoke.py` утилиталарының тесттері (`pytest -v scripts/tests`).

---

## 🌐 Қолжетімді Порттар мен Сілтемелер

| Сервис | Мекенжай | Сипаттамасы |
|---|---|---|
| **Frontend қолданбасы** | [http://localhost:3000](http://localhost:3000) | Негізгі пайдаланушы интерфейсі |
| **Backend API Swagger** | [http://localhost:8000/docs](http://localhost:8000/docs) | Интерактивті API құжаттамасы |
| **Keycloak IAM** | [http://localhost:8080](http://localhost:8080) | Пайдаланушыларды басқару және OIDC |
| **RabbitMQ Management** | [http://localhost:15672](http://localhost:15672) | Хабарламалар кезегінің басқару панелі |
| **Nginx Кері Прокси** | [http://localhost](http://localhost) | Барлық сервистерді біріктіретін жалпы нүкте |

---

## 🔒 Қауіпсіздік және Құпия Деректерді Қорғау

* Нақты парольдер мен кілттер **`.env`** файлында оқшауланған.
* **`.gitignore`** файлдары `.env`, `.venv/`, `node_modules/`, `*.log` файлдарының GitHub-қа өтуіне қатаң тыйым салады.
* Репозиторийде тек үлгі ретінде [`.env.example`](.env.example) файлы сақталады.
* **`agent_cmd`** скрипті Git-ке жіберілетін әрбір коммитті тексеріп, құпия кілттердің кетуіне жол бермейді.

---
EduPlatform © 2026. Барлық құқықтар қорғалған.
