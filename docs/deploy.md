# Деплой, бақылау және кері қайтару нұсқаулығы (`docs/deploy.md`)

> 20-сабақ · MVP интернетте (Cloudflare Quick Tunnel, бірыңғай `PUBLIC_URL`, smoke-тексеру, лог оқу және ақаулар журналы)

---

## 1. Жергілікті режим vs Интернет (Cloudflare Quick Tunnel)

| Режим | `.env` ішіндегі `PUBLIC_URL` | Іске қосу командасы | Қолжетімді мекенжай |
| :--- | :--- | :--- | :--- |
| **Жергілікті (әдепкі)** | `PUBLIC_URL=` (бос) | `docker compose up --build -d` | `http://localhost:8080` |
| **Интернет (Quick Tunnel)** | `PUBLIC_URL=https://<random>.trycloudflare.com` | `docker compose --profile tunnel up --build -d` | `https://<random>.trycloudflare.com` |
| **Толық стек + Туннель** | `PUBLIC_URL=https://<random>.trycloudflare.com` | `docker compose --profile full --profile tunnel up --build -d` | `https://<random>.trycloudflare.com` |

> [!NOTE]
> `nginx` порты хостқа тек `127.0.0.1:${HTTP_PORT:-8080}:80` арқылы байланған — сыртқы трафик тек Cloudflare HTTPS туннелі арқылы келеді. Ал `nginx/default.conf` кіріс `X-Forwarded-Proto` тақырыбын сақтайды және `/.env` сияқты нүктелі файлдарға `404` қайтарады.

---

## 2. Интернетке шығару (5 қадам)

1. **Туннельді көтеру (`cloudflared`):**
   ```bash
   docker compose --profile tunnel up -d cloudflared
   ```
2. **Туннель адресін `.env` файлына автоматты жазу:**
   ```bash
   python3 scripts/tunnel_url.py
   ```
   Скрипт `cloudflared` логынан соңғы `https://*.trycloudflare.com` адресін алып (`api.trycloudflare.com`-ды елемей), `.env` ішіндегі `PUBLIC_URL` жолын жаңартады. Басқа құпия мәндерге тимейді және экранға шығармайды.
3. **Барлық сервистерді жаңа `PUBLIC_URL`-мен көтеру:**
   ```bash
   docker compose --profile tunnel up -d --build
   ```
   Бұл `api` (`KEYCLOAK_SERVER_URL=${PUBLIC_URL}/auth`) және `keycloak` (`KC_HOSTNAME=${PUBLIC_URL}/auth`) сервистерін жаңа HTTPS адреске баптайды.
4. **Keycloak клиентіне жаңа адресті қосу:**
   - `<PUBLIC_URL>/auth` → Admin Console → `quizai` realm → **Clients** → `quizai-web`:
     - **Valid redirect URIs:** `<PUBLIC_URL>/*`
     - **Web origins:** `<PUBLIC_URL>`
   - **Save** батырмасын басыңыз.
5. **Smoke-тексеруді іске қосу (тек `GET`, құпия кілтсіз):**
   ```bash
   python3 scripts/smoke.py https://<your-tunnel>.trycloudflare.com
   ```
   Барлық 4 тексеру (`web /`, `api /api/health`, `keycloak issuer`, `/.env жабық`) жасыл болуы тиіс (`smoke: бәрі жасыл`).

> [!IMPORTANT]
> Quick Tunnel адресі `cloudflared` контейнері қайта жасалғанда өзгереді. Ондай жағдайда 2–5 қадамдарды қайталаңыз. Тұрақты домен қажет болса, Cloudflare Zero Trust арқылы атаулы (named) туннельге өтуге болады.

---

## 3. Қайта іске қосу, жаңарту және кері қайтару (Rollback)

### Қайта іске қосу саясаты (`restart`)
- Ұзақ жұмыс істейтін сервистер (`db`, `api`, `keycloak`, `web`, `nginx`, `redis`, `rabbitmq`, `worker`, `cloudflared`): `restart: unless-stopped`.
- Бір реттік миграция сервисі (`migrate`): `restart: "no"`.

### Қауіпсіз тоқтату
```bash
# Контейнерлерді тоқтату (контейнерлер де, pgdata деректері де сақталады)
docker compose --profile full --profile tunnel stop
```
> [!CAUTION]
> Ешқашан `docker compose down -v` командасын сұрамай орындамаңыз — `-v` флагы `pgdata` volume-ын өшіріп, бүкіл PostgreSQL дерекқорын жояды!

### Жаңарту (Update)
```bash
git pull origin main
docker compose --profile tunnel up -d --build
python3 scripts/smoke.py "$PUBLIC_URL"
```

### Кері қайтару (Rollback)
Әр тұрақты нұсқа алдында Git тегін қойып отырыңыз (`git tag lesson-20`):
```bash
# 1. Алдыңғы тұрақты тегке оралу
git checkout lesson-18

# 2. Қайта жинап көтеру
docker compose --profile tunnel up -d --build

# 3. Smoke-тексерумен растау
python3 scripts/smoke.py "$PUBLIC_URL"
```
> [!WARNING]
> Егер жаңа релизде Alembic миграциясы дерекқор схемасын өзгертсе (мысалы, баған өшіру/атын өзгерту), кодты артқа қайтару алдында миграцияны да артқа түсіру қажет: `docker compose run --rm migrate alembic downgrade -1` (немесе алдын ала `pg_dump` резервтік көшірмесін жасау).

---

## 4. Лог оқу баспалдағы және контейнер күйлері

Ақау шыққанда төменнен жоғары қарай ретімен тексеріңіз:

```bash
# 1. Барлық контейнерлердің күйі (тоқтағандарын қоса)
docker compose ps -a

# 2. Проблемалы сервистің соңғы 100 жол логы
docker compose logs --tail=100 api

# 3. Нақты уақыттағы лог (соңғы 10 минут)
docker compose logs -f --since 10m api nginx keycloak

# 4. Тек қателерді сүзу
docker compose logs --tail=200 api | grep -iE "error|traceback|exception"

# 5. Жад пен CPU жүктемесі
docker stats --no-stream
```

### Контейнердің 6 негізгі күйі

| Күй | Мағынасы | Не істеу керек |
| :--- | :--- | :--- |
| `Up (healthy)` | Қалыпты жұмыс істеп тұр, healthcheck жасыл | Ештеңе талап етілмейді |
| `Up (health: starting)` | Жаңа қосылды, тексеру жүріп жатыр | 10–30 секунд күту |
| `Up (unhealthy)` | Процесс бар, бірақ healthcheck өтпеді | `docker compose logs --tail=100 <service>` |
| `Exited (0)` | Сәтті аяқталды (`migrate` үшін қалыпты) | Басқа сервис болса — командасын тексеру |
| `Exited (1)` / `Exited (137)` | Қатемен құлады (`137` — жад жетпеді, OOMKilled) | Логты және `docker stats`-ты тексеру |
| `Restarting` | Циклдік құлау (crash loop) | `docker compose logs --tail=50 <service>` арқылы түпкі қатені табу |

---

## 5. Ақаулар журналы (Incident Log)

> Барлық лог үзінділеріндегі құпия кілттер мен токендер `<REDACTED>` түрінде жасырылған.

| # | Күні / Сабақ | Симптом және жасырылған лог | Түпкі себеп | Шешім | Қайталанбауы үшін |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | 15-сабақ | Браузер алғаш кіргенде React StrictMode екі параллель `GET /api/auth/me` жіберіп, біреуі `500` қайтарды:<br>`sqlalchemy.exc.IntegrityError: duplicate key value violates unique constraint "ix_users_email" DETAIL: Key (email)=(<REDACTED>) already exists.` | Екі сұраныс бір уақытта пайдаланушыны таппай, екеуі де `INSERT INTO users` жасауға тырысты. | `user_repository.py` ішінде `IntegrityError` ұсталып, `rollback()` кейін бар пайдаланушы қайта оқылатын идемпотентті upsert жазылды. | `tests/test_keycloak.py` ішіне `test_concurrent_first_login_does_not_fail` регрессиялық тесті қосылды. |
| **2** | 17-сабақ | Nginx арқылы кіргенде Keycloak OIDC `issuer` өрісі ішкі портқа немесе `localhost`-қа сілтеп, токен тексеруі `401` берді:<br>`jwt.exceptions.InvalidIssuerError: Invalid issuer (expected https://<TUNNEL>/auth/realms/quizai, got http://localhost:8080/auth/realms/quizai)` | `KC_HOSTNAME` бекітілген `localhost` мәнінде қалған және Nginx `X-Forwarded-Proto`-ны `$scheme`-мен (`http`) қайта жазып тастаған. | `docker-compose.yml` ішінде `PUBLIC_URL` бірыңғай айнымалысы енгізілді (`KC_HOSTNAME=${PUBLIC_URL:-...}/auth`, `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`), ал `nginx/default.conf`-та `map $http_x_forwarded_proto` қосылды. | `scripts/smoke.py` әр деплойдан кейін `.well-known/openid-configuration` ішіндегі `issuer`-ді автоматты тексереді (`test_localhost_issuer_is_caught`). |
| **3** | 16–18-сабақ | `api` контейнері `python:3.13-slim` образына ауысқан соң `Up (unhealthy)` күйінде қалды:<br>`/bin/sh: 1: curl: not found` | Минималды `python:3.13-slim` образында `curl` пакеті орнатылмаған, ал Compose healthcheck `curl`-ды шақырған. | Healthcheck Python стандартты кітапханасына ауыстырылды: `python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"`. | Барлық утилиталар мен healthcheck-тер қосымша ОС пакеттерінсіз тек Python stdlib қолданады (`smoke.py`, `tunnel_url.py`). |
