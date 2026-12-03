# Публикация по HTTPS с доменным именем

Каталог содержит всё для запуска сайта на домене: Caddy принимает запросы на портах
80/443, сам получает и продлевает сертификат Let's Encrypt, а сайт и API работают
на одном источнике (`https://домен/api`). Nginx и FastAPI наружу не публикуются.

```text
Интернет ── 80/443 ──► edge (Caddy, TLS) ──► web (Nginx: статика + прокси) ──► app (FastAPI) ──► db (PostgreSQL)
```

## Что нужно

- домен, которым вы управляете (например, `example.ru`);
- сервер с публичным IPv4 (и, по возможности, IPv6);
- открытые входящие порты `80/tcp`, `443/tcp`, `443/udp`;
- Docker Engine 24+ и Docker Compose v2.

Порты 80 и 443 обязательны: по 80 Caddy подтверждает владение доменом и перенаправляет
HTTP на HTTPS, по 443 отдаёт сайт.

## Шаг 1. Домен

Добавьте DNS-записи у регистратора или в панели DNS-провайдера:

| Тип | Имя | Значение | TTL |
|---|---|---|---|
| `A` | `assistant` (или `@` для корневого домена) | публичный IPv4 сервера | 300–3600 |
| `AAAA` | `assistant` | публичный IPv6, если есть | 300–3600 |

Для `assistant.example.ru` имя записи — `assistant`, для `example.ru` — `@` (или пусто).
Запись `CNAME` на другой домен тоже допустима, если её поддерживает провайдер.

Проверьте, что DNS уже обновился:

```bash
nslookup assistant.example.ru
# или
dig +short assistant.example.ru
```

Должен вернуться IP сервера. Сертификат выпускается только после того, как домен
указывает на этот сервер и порт 80 доступен из интернета.

## Шаг 2. Настройки

Создайте локальный `.env.production` в корне репозитория и впишите свои значения:

- `SITE_DOMAIN` — домен без схемы и слэша: `assistant.example.ru`;
- `ACME_EMAIL` — рабочая почта для Let's Encrypt;
- `POSTGRES_PASSWORD` — стойкий пароль (только URL-безопасные символы: он входит в
  `DATABASE_URL`);
- `JWT_SECRET` — случайная строка:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

```powershell
$bytes = New-Object byte[] 48
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
[Convert]::ToBase64String($bytes)
```

`AUTH_COOKIE_SECURE=true` уже выставлен: cookie сессии передаётся только по HTTPS.
Файл `.env.production` не коммитится (см. `.gitignore`).

## Шаг 3. Запуск

Из корня репозитория:

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

```powershell
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

Первый запуск занимает до минуты: Caddy выпускает сертификат, `app` применяет
миграции Alembic и только потом стартует `web`.

Логи выпуска сертификата:

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f edge
```

## Шаг 4. Проверка

```bash
curl -I https://assistant.example.ru
curl -s https://assistant.example.ru/health
curl -s https://assistant.example.ru/ready
```

Ожидается `HTTP/2 200`, ответ `{"status":"ok"}` (health) и `200` от `/ready`, когда
БД доступна. HTTP-запрос должен перенаправляться на HTTPS:

```bash
curl -I http://assistant.example.ru
# 308 Permanent Redirect → https://assistant.example.ru/
```

В браузере: сайт открывается по `https://`, в DevTools → Application → Cookies
у `access_token` стоит флаг `Secure`, а запросы идут на `https://домен/api/...`.
Swagger доступен на `https://assistant.example.ru/docs`.

## Сертификат и продление

Caddy хранит сертификаты и служебные данные в volume `caddy_data` и продлевает их
автоматически (обычно за 30 дней до истечения). Не удаляйте volumes `caddy_data` и
`caddy_config` при обновлениях, иначе сертификат будет выпущен заново.

Проверить срок действия:

```bash
echo | openssl s_client -connect assistant.example.ru:443 -servername assistant.example.ru 2>/dev/null \
  | openssl x509 -noout -dates -issuer
```

## Смена домена

1. Направьте DNS нового домена на тот же сервер (шаг 1).
2. Измените `SITE_DOMAIN` в `.env.production`.
3. Перезапустите Caddy:

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml up -d edge
```

Cookie привязана к домену, поэтому после смены домена пользователям нужно войти снова.

## Проверка без домена (локально)

Для локальной проверки HTTPS до появления домена:

1. В `.env.production` укажите `SITE_DOMAIN=localhost` и `AUTH_COOKIE_SECURE=true`.
2. В `deploy/Caddyfile` раскомментируйте `local_certs` в глобальном блоке.
3. Запустите compose и откройте `https://localhost` — браузер покажет предупреждение
   о самоподписанном сертификате (Caddy подпишет его своим локальным CA), его нужно
   принять вручную. `local_certs` нельзя использовать на публичном домене.

Обычный HTTP-стенд для разработки остаётся прежним:
`docker compose -f public/deploy/compose.frontend.yml up --build` → `http://localhost:8000`.

## Если входящие 80/443 недоступны: Cloudflare Tunnel

В некоторых сетях (NAT провайдера, университетская сеть) входящие соединения на 80/443
закрыты, и Let's Encrypt не может проверить домен. Тогда сайт публикуется через
исходящее соединение Cloudflare Tunnel: TLS завершается в Cloudflare, сертификат
Let's Encrypt не нужен, порты на роутере открывать не нужно.

1. Добавьте домен в Cloudflare (бесплатный план) и замените NS у регистратора
   (`ns1.reg.ru`, `ns2.reg.ru`) на NS, которые выдаст Cloudflare. Дождитесь активации зоны.
2. В Cloudflare Zero Trust → Networks → Tunnels создайте туннель и добавьте
   маршрут: **Add route → Published application** (в старом интерфейсе —
   Public Hostname). Поля: Subdomain — пусто (`@` для корня), Domain —
   `dsaassistant.ru`, Path — пусто, Service Type — `HTTP`, URL — **`web:80`**.
   Не указывайте `localhost:8000`: внутри контейнера `cloudflared` сайта нет,
   сайт доступен по имени сервиса `web` на порту 80.

   В DNS домена не должно остаться парковочных `A`-записей: удалите
   `A @` и `A www` на IP регистратора. Cloudflare создаст proxied CNAME на
   `<tunnel-id>.cfargotunnel.com`; при необходимости добавьте его вручную
   (Type `CNAME`, Name `@`, Proxy status — Proxied).

   Для маршрута туннеля тип сервиса должен быть `HTTP`: Nginx слушает HTTP
   внутри сети Docker, а Cloudflare обеспечивает публичный HTTPS. Если появляется
   **525**, проверьте, что DNS направляет домен в туннель, а не на старый сервер.

3. Создайте локальный `.env.production` по [инструкции в основном README](../README.md).
   Укажите `SITE_DOMAIN=dsaassistant.ru`, `ACME_EMAIL`, `POSTGRES_PASSWORD`, `JWT_SECRET`,
   `AUTH_COOKIE_SECURE=true` и `CLOUDFLARE_TUNNEL_TOKEN`. Файл хранится в Git:
   доступ к репозиторию даёт доступ к токену туннеля и секретам БД.

4. Запустите сайт вместе с туннелем:

   На Windows с Docker Desktop:

   ```powershell
   docker compose -f compose.desktop.yml -f deploy/compose.model.yml up -d --build --wait --wait-timeout 900
   ```

   Compose создаёт проект `dsa-assistant-site`. Для запуска и остановки существующих
   контейнеров используйте Docker Desktop. После первого запуска проверьте `/ready` по HTTPS.

   Если этот туннель уже запущен из другой копии проекта, успешный ответ
   `/ready` не показывает, какой коннектор его обслужил. При переносе сначала
   перенесите нужные данные БД и согласуйте переключение: не оставляйте одновременно
   две копии с разными БД на одном туннеле.

   Альтернативная команда для базового запуска **без локальных весов**:

   ```bash
   docker compose --env-file .env.production \
     -f docker-compose.prod.yml -f deploy/compose.tunnel.yml up -d --build
   ```

5. Caddy (`edge`) в этом режиме не запускается, порты 80/443 не публикуются.
   Проверьте `https://dsaassistant.ru`: сертификат Cloudflare, вход работает,
   cookie сессии остаётся `Secure`.

SSE проходит через туннель без изменений: `proxy_buffering off` в Nginx сохраняется.
Токен туннеля — секрет: он лежит только в `.env.production`, который не коммитится.

## Обновление и эксплуатация

### Публичный запуск с локальной Qwen

Для проекта `dsa-assistant-site` положите подготовленный снимок Transformers
(объединённые веса Qwen и LoRA, конфигурация модели и токенизатор) в `models/qwen`
относительно корня репозитория. Этот каталог не входит в Git или Docker-образ.
При запуске он монтируется только для чтения, загрузка весов из сети не требуется.
Для преобразования полного PEFT-чекпойнта используется `scripts/prepare_qwen.py`.

Если публичный проект уже запущен, из корня репозитория выполните:

```powershell
docker compose -f compose.desktop.yml -f deploy/compose.model.yml build app
docker compose -f compose.desktop.yml -f deploy/compose.model.yml up -d --no-deps --wait --wait-timeout 180 app
```

Команды меняют только `app`; текущие PostgreSQL, веб-сервис и туннель остаются
в том же проекте. Первый запуск всего стека требует `up -d --build --wait`
без `--no-deps` и без имени сервиса. Если предыдущий образ сохранён с тегом
`rollback`, для отката на заглушку выполните из корня репозитория:

```powershell
docker tag dsa-assistant-site-app:rollback dsa-assistant-site-app:latest
$env:ASSISTANT_BACKEND = 'stub'
docker compose -f compose.desktop.yml up -d --no-deps --no-build --pull never --wait app
Remove-Item Env:ASSISTANT_BACKEND
```

Проверка `/ready` подтверждает доступность PostgreSQL; для проверки модели отправьте
сообщение в чат и убедитесь, что ответ приходит потоком.

```bash
git pull
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

Резервная копия БД:

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml \
  exec -T db pg_dump -U postgres dsa_assistant > backup.sql
```

## Ограничения

- Ограничения частоты попыток входа нет ни в приложении, ни в Caddy: перед публичным
  запуском добавьте rate limiting (например, `limit_req` в Nginx или на внешнем
  балансировщике).
- Ассистент отвечает детерминированной заглушкой; интерфейс помечает это как
  «демо-ответ».
- Одна реплика `app`: миграции выполняются при старте. При горизонтальном
  масштабировании вынесите миграции в отдельный job и общую очередь.
