# 15-сабақ · Тексеру журналы (`pytest` және Next.js клиент)

## 1. Автоматты тексерулер

- **`pytest -q` (backend):** барлық тесттер (`test_health.py`, `test_api_modules.py`, `test_boundaries.py`, `test_keycloak.py`, `test_llm_client.py`) бөлек `*_test` дерекқорында, сыртқы Keycloak/Ollama-сыз сәтті өтті.
- **Регрессиялық тесттер (27–28-слайдтар):**
  1. `test_concurrent_first_login_does_not_fail` — React StrictMode кезінде екі параллель `GET /api/auth/me` сұранысы `IntegrityError` → `500` бермейді (`UserRepository.sync()` ішінде `rollback()` + қайта оқу).
  2. `test_ai_questions_keep_their_source` — `questions.source` өрісі (`manual` / `ai` / `ollama` / `fallback`) жасау, AI генерациялау және «Тексердім, сақтау» (`PATCH`) кезінде жоғалмайды.
- **Токен қауіпсіздігі:** `web/src/` ішінде `localStorage` тек тақырып (`theme`) үшін қолданылады; JWT токен тек жадта (`keycloak-js` instance ішінде).
- **Next.js TypeScript & Build:** `npx tsc --noEmit` және `npm run build` қатесіз өтті.

---

## 2. Браузердегі 7 тексеру (32-слайд чеклисті)

> Docker Compose (`docker compose up -d`) іске қосылғанда `http://localhost:8080` (немесе `http://localhost:3000`) арқылы орындалады:

1. **Кіру (Keycloak OIDC + PKCE):** «Кіру» батырмасы Keycloak бетіне апарады, `teacher@demo.kz` арқылы кірген соң рөл мен аты-жөні көрінеді.
2. **Токен `localStorage`-та жоқ:** DevTools → Application → Local Storage ішінде JWT/access_token жоқ.
3. **Мұғалім сценарийі:** жаңа тест құру → AI сұрақ генерациясы (жүктелу индикаторы + `source` және `warning` көрсетілуі) → сұрақты өңдеп «Тексердім, сақтау» → «Жариялау».
4. **Студент сценарийі:** `student@demo.kz` болып кіру → жарияланған тестті тапсыру → ұпайды (`score/total`) көру.
5. **Шекаралық қатені UI-да көру:** бос тақырып немесе рұқсатсыз әрекет кезінде backend `detail` хабарламасы экранда түсінікті шығады (ақ экран емес).
6. **Параллель алғашқы кіру (StrictMode):** жаңа пайдаланушы алғаш рет кіргенде DevTools → Network ішінде `GET /api/auth/me` `500` бермейді.
7. **Шығу (`logout`):** «Шығу» басқаннан кейін сессия аяқталады, қорғалған деректер көрінбейді.
