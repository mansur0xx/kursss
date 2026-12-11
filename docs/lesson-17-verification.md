# 17-сабақ · Тексеру журналы (Docker Compose және «Таза компьютер»)

## 1. Файлдар мен конфигурация аудиті

- [docker-compose.yml](../docker-compose.yml):
  - 6 негізгі сервис: `db` (`postgres:18-alpine`, `pgdata`, `127.0.0.1:5432`, `pg_isready` healthcheck), `migrate` (`alembic upgrade head`, `db: service_healthy`), `api` (`migrate: service_completed_successfully`, Python `urllib.request` healthcheck `/api/health`, сыртқа порт ашылмаған), `keycloak` (`/auth`, `KC_HOSTNAME`, `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`, realm импорт, сыртқа порт ашылмаған), `web` (Next.js standalone), `nginx` (жалғыз ашық порт `${HTTP_PORT:-8080}:80`).
  - Құпия парольдер файлда жоқ — тек `${...}` интерполяциясы.
  - Барлық образдар нақты тегпен (`:latest` жоқ).
  - Қосымша сервистер (`redis`, `rabbitmq`, `worker`) `profiles: ["full"]` астында.
- [nginx/default.conf](../nginx/default.conf): `/` → `web:3000`, `/api/` → `api:8000` (`proxy_read_timeout 120s`), `/auth/` → `keycloak:8080`.
- [backend/Dockerfile](../backend/Dockerfile): `--reload` жоқ (production CMD).
- [web/Dockerfile](../web/Dockerfile) және [web/.dockerignore](../web/.dockerignore): 3 кезеңді `standalone` сборка, `node_modules` пен `.next` контекстен алынып тасталған.
- [docs/stack.md](stack.md): **Docker Compose** және **Nginx** бөлімдері қосылды.

---

## 2. Таза компьютер тесті — 6 қадам (23-слайд чеклисті)

> Python, Node.js, PostgreSQL орнатылмаған компьютерде (тек **Git** және **Docker Desktop**):

1. **Клондау:** `git clone <репо> && cd <репо>`
2. **`.env` дайындау:** `cp .env.example .env` және `<change-me-...>` орнына мәндерді жазу.
3. **Көтеру:** `docker compose up --build -d` → `docker compose ps -a` (`api: healthy`, `migrate: Exited (0)`).
4. **Браузер:** `http://localhost:8080` → «Кіру» → Keycloak беті → қайта оралу (`/api/auth/me` → `200`, `docker compose logs api` ішінде JWKS қатесі жоқ).
5. **Негізгі сценарий:** AI ұсынысы → тексеру → сақтау → жариялау → студент тапсыруы.
6. **Тұрақтылық:** `docker compose down` → `docker compose up -d` → құрылған тест орнында (деректер `pgdata` volume-ында сақталған).

### Жұпта тексеру нәтижесі (толтыру үшін)
- **Қай қадамда тоқтады:** _Docker Desktop іске қосылған соң тексеру_.
- **Не түзетілді:** `web/.dockerignore` қосылды, `backend/Dockerfile`-дан `--reload` алынды, `keycloak` сервисіне `KC_HOSTNAME` және `KC_HOSTNAME_BACKCHANNEL_DYNAMIC` қосылды.
