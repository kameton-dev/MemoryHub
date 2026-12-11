# MemoryHub

MemoryHub — MCP-сервер для долговременной памяти ИИ-ассистентов. Он предоставляет инструменты для проектов и заметок, хранит данные в SQLite и принимает запросы по MCP Streamable HTTP.

## Возможности

- OAuth 2.1-аутентификация: авторизация выполняется у настроенного OAuth-провайдера, а access tokens проверяются через RFC 7662 introspection.
- OAuth Protected Resource Metadata для автоматического обнаружения провайдера MCP-клиентами.
- Scopes: `memory:read`, `memory:write` и `memory:admin`.
- Проекты, поиск и получение записей памяти, обновление и архивирование.
- Защита MCP транспорта от DNS rebinding.
- Uvicorn за Nginx; пример systemd unit и фрагмент Nginx находятся в `deploy/`.

## MCP-инструменты

| Инструмент | Scope | Назначение |
| --- | --- | --- |
| `server_status` | `memory:read` | Проверить доступность MemoryHub |
| `project_create` | `memory:write` | Создать проект |
| `project_list` | `memory:read` | Получить список проектов |
| `memory_save` | `memory:write` | Сохранить запись |
| `memory_search` | `memory:read` | Найти записи по тексту, проекту и категории |
| `memory_get` | `memory:read` | Получить запись по ID |
| `memory_update` | `memory:write` | Обновить запись |
| `memory_delete` | `memory:write` | Архивировать запись без физического удаления |

`memory:admin` разрешает операции чтения и записи. Поиск по категориям использует `instructions`, `technical`, `preferences`, `decisions`, `context` и `notes`.

## Конфигурация

Настройки задаются переменными окружения. Для systemd их читает файл `/etc/memoryhub/memoryhub.env`; шаблон находится в [.env.example](.env.example).

| Переменная | Значение по умолчанию | Назначение |
| --- | --- | --- |
| `MEMORYHUB_DATABASE_URL` | `sqlite:////var/lib/memoryhub/memory.db` | SQLAlchemy URL базы данных |
| `MEMORYHUB_HOST` | `127.0.0.1` | Адрес, на котором слушает Uvicorn |
| `MEMORYHUB_PORT` | `8765` | Порт Uvicorn |
| `MEMORYHUB_ALLOWED_HOSTS` | локальные адреса | Список разрешённых значений `Host`, через запятую |
| `MEMORYHUB_ALLOWED_ORIGINS` | локальные origins | Список разрешённых `Origin`, через запятую |
| `MEMORYHUB_PUBLIC_RESOURCE_URL` | `http://127.0.0.1:8765/mcp` | Публичный URL MCP-ресурса, который публикуется в OAuth metadata; не обязан совпадать с `aud` access token |
| `MEMORYHUB_OAUTH_ISSUER_URL` | — | Issuer URL OAuth authorization server |
| `MEMORYHUB_OAUTH_INTROSPECTION_URL` | — | RFC 7662 endpoint проверки access tokens |
| `MEMORYHUB_OAUTH_CLIENT_ID` | — | Client ID серверного клиента для introspection |
| `MEMORYHUB_OAUTH_CLIENT_SECRET` | — | Секрет серверного клиента для introspection |
| `MEMORYHUB_OAUTH_EXPECTED_AUDIENCES` | `MEMORYHUB_PUBLIC_RESOURCE_URL` | Отдельный allow-list допустимых значений `aud`, через запятую |
| `MEMORYHUB_OAUTH_ADDITIONAL_SCOPES` | пусто | Дополнительные OAuth scopes, через запятую; публикуются MCP и обязательны для каждого access token |
| `MEMORYHUB_OAUTH_CLAIM_MAPPER` | `scopes` | Mapper прав: `scopes` или `zitadel_project_roles` |
| `MEMORYHUB_ZITADEL_ROLES_PROJECT_ID` | — | ID проекта, из claim которого mapper читает ZITADEL-роли |
| `MEMORYHUB_ZITADEL_READ_ROLE` | `memory.read` | ZITADEL role key для `memory:read` |
| `MEMORYHUB_ZITADEL_WRITE_ROLE` | `memory.write` | ZITADEL role key для `memory:write` |
| `MEMORYHUB_ZITADEL_ADMIN_ROLE` | — | Необязательный role key для `memory:admin` |

OAuth issuer, endpoint introspection, client ID и secret обязательны. Сервер завершит запуск с ошибкой, если они не заданы. OAuth-провайдер должен поддерживать Authorization Code с PKCE и scopes `memory:read`, `memory:write`, `memory:admin`; MCP-клиенты должны быть зарегистрированы у него (или использовать его Dynamic Client Registration).

### ZITADEL

Форматы claims, scopes и настройки DCR описаны в официальной документации: [claims](https://zitadel.com/docs/apis/openidoauth/claims), [scopes](https://zitadel.com/docs/apis/openidoauth/scopes), [Dynamic Client Registration](https://zitadel.com/docs/guides/integrate/dynamic-client-registration).

Для ZITADEL включите DCR, используемый MCP-клиентом, и зарегистрируйте у него OAuth-клиента MemoryHub для introspection. ZITADEL указывает `azp` как client ID в introspection response; MemoryHub принимает `azp` или стандартное поле `client_id`, но отклоняет ответ без client ID либо при несовпадении обоих полей.

Для project-role mapping задайте `MEMORYHUB_OAUTH_CLAIM_MAPPER=zitadel_project_roles` и `MEMORYHUB_ZITADEL_ROLES_PROJECT_ID=403371216548684906`. Mapper читает только claim `urn:zitadel:iam:org:project:403371216548684906:roles`; role keys `memory.read` и `memory.write` дают соответствующие права MemoryHub. `memory:admin` выдаётся только если задан отдельный `MEMORYHUB_ZITADEL_ADMIN_ROLE` и эта роль присутствует в claim. Обычные OAuth scopes `memory:read`, `memory:write` и `memory:admin` продолжают обрабатываться независимо от mapper-а.

Для ZITADEL настройте `MEMORYHUB_OAUTH_EXPECTED_AUDIENCES=403515560165504025` (или явный список ожидаемых audience значений вашего экземпляра). Это ID проекта **ZITADEL DCR**. ZITADEL игнорирует параметр OAuth `resource`, поэтому публичный `MEMORYHUB_PUBLIC_RESOURCE_URL` не задаёт `aud` выданного токена. Audience-проект DCR не задаёт имя claim и не заменяет ID проекта MemoryHub, используемый для role claim.

Чтобы MCP-клиент запросил claim для конкретного проекта, задайте `MEMORYHUB_OAUTH_ADDITIONAL_SCOPES=urn:zitadel:iam:org:project:id:403371216548684906:aud,urn:zitadel:iam:org:projects:roles`. MCP SDK публикует этот список в `scopes_supported` Protected Resource Metadata; согласно поведению SDK, все объявленные здесь scopes также обязательны в access token на каждом запросе. Сначала ZITADEL добавит проект MemoryHub в audience, затем `projects:roles` запросит project-specific role claims для проектов из audience. Mapper всё равно читает только claim проекта `403371216548684906`; audience token по-прежнему должен совпасть с отдельно настроенным allow-list, например с ID проекта ZITADEL DCR `403515560165504025`.

Не полагайтесь только на Assert Roles on Authentication: он может включить общие project roles, но для mapper-а нужен именно project-specific claim. Его scope и структура описаны в документации ZITADEL: [claims](https://zitadel.com/docs/apis/openidoauth/claims) и [scopes](https://zitadel.com/docs/apis/openidoauth/scopes).

В ZITADEL DCR отключён по умолчанию. Открытая регистрация, которую требуют MCP-клиенты до входа пользователя, должна быть включена и защищена настройками регистрации и ограничением запросов в ZITADEL.

## Развёртывание на Debian/Ubuntu

Пример использует `/opt/memoryhub` для приложения, `/var/lib/memoryhub` для данных и `/etc/memoryhub/memoryhub.env` для конфигурации.

1. Создайте пользователя и каталоги:

   ```bash
   sudo useradd --system --home /opt/memoryhub --shell /usr/sbin/nologin memoryhub
   sudo install -d -o memoryhub -g memoryhub -m 0750 /opt/memoryhub
   sudo install -d -o memoryhub -g memoryhub -m 0750 /var/lib/memoryhub
   sudo install -d -o root -g memoryhub -m 0750 /etc/memoryhub
   ```

2. Поместите код репозитория в `/opt/memoryhub`, создайте venv и установите зависимости:

   ```bash
   cd /opt/memoryhub
   sudo -u memoryhub python3 -m venv venv
   sudo -u memoryhub venv/bin/pip install -r requirements.txt
   ```

3. Создайте системный env-файл и укажите ваш публичный MCP-домен в `MEMORYHUB_ALLOWED_HOSTS` и `MEMORYHUB_ALLOWED_ORIGINS`:

   ```bash
   sudo install -o root -g memoryhub -m 0640 .env.example /etc/memoryhub/memoryhub.env
   sudoedit /etc/memoryhub/memoryhub.env
   ```

   Например, для `https://mcp.example.com/mcp` укажите `mcp.example.com,mcp.example.com:*` в `MEMORYHUB_ALLOWED_HOSTS` и `https://mcp.example.com` в `MEMORYHUB_ALLOWED_ORIGINS`. При изменении пути к SQLite обновите `MEMORYHUB_DATABASE_URL`; каталог базы должен быть доступен пользователю `memoryhub`.

4. Установите systemd unit. Он загружает настройки из `/etc/memoryhub/memoryhub.env`:

   ```bash
   sudo install -o root -g root -m 0644 deploy/systemd/memoryhub.service /etc/systemd/system/memoryhub.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now memoryhub
   sudo systemctl status memoryhub --no-pager
   ```

   При старте приложение создаёт отсутствующие таблицы через SQLAlchemy `create_all`; существующая база не удаляется и не пересоздаётся.

5. Настройте HTTPS reverse proxy в существующем виртуальном хосте. Фрагмент для `/mcp` приведён в [deploy/nginx/memoryhub-location.conf](deploy/nginx/memoryhub-location.conf). Добавьте его в нужный `server` block, сохранив остальные сайты и маршруты, затем проверьте и перечитайте Nginx:

   ```bash
   sudo nginx -t
   sudo systemctl reload nginx
   ```

   Прокси должен передавать `Host` и `Authorization`, не буферизовать SSE и допускать длительные ответы.

## Подключение MCP-клиента

Настройте OAuth-провайдера и секрет introspection-клиента в `/etc/memoryhub/memoryhub.env`, затем перезапустите MemoryHub. Укажите MCP endpoint, например `https://memoryhub.example.com/mcp`, в настройках MCP-клиента и выберите OAuth. Клиент обнаружит OAuth endpoints через Protected Resource Metadata и authorization server metadata. В провайдере выдавайте только необходимые scopes: `memory:read`, `memory:write` либо `memory:admin`.

Внешний OAuth-провайдер отвечает за экран входа и согласие пользователя. MemoryHub проверяет access token сервер-сервером: обязательны `active`, точный `iss`, хотя бы одно совпадение `aud` с настроенным allow-list, непрошедший срок `exp`, непустой `sub` и client ID (`client_id` или ZITADEL `azp`). Вручную создавать API-токены или вставлять секрет в настройки MCP-клиента больше не нужно. OAuth протокол передаёт access token в `Authorization: Bearer` заголовке автоматически.

Проверьте сервис и журнал после подключения:

```bash
sudo systemctl status memoryhub --no-pager
sudo journalctl -u memoryhub -n 100 --no-pager
```

Чтобы проверить discovery, получите Protected Resource Metadata:

```bash
curl -i https://memoryhub.example.com/.well-known/oauth-protected-resource/mcp
```

Метаданные должны указывать настроенный `MEMORYHUB_OAUTH_ISSUER_URL`. Запросы к `/mcp` без OAuth access token получают `401` и ссылку на эти метаданные.

## Локальный запуск

Установите Python 3.11+ и зависимости. Перед запуском задайте `MEMORYHUB_DATABASE_URL` на локальный файл SQLite и добавьте loopback значения в `MEMORYHUB_ALLOWED_HOSTS` и `MEMORYHUB_ALLOWED_ORIGINS`. Для нового окружения приложение создаёт таблицы при прямом запуске:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export MEMORYHUB_DATABASE_URL='sqlite:///./memoryhub.db'
export MEMORYHUB_HOST='127.0.0.1'
export MEMORYHUB_PORT='8765'
export MEMORYHUB_ALLOWED_HOSTS='127.0.0.1,127.0.0.1:*,localhost,localhost:*'
export MEMORYHUB_ALLOWED_ORIGINS='http://127.0.0.1:8765,http://localhost:8765'
export MEMORYHUB_PUBLIC_RESOURCE_URL='http://127.0.0.1:8765/mcp'
export MEMORYHUB_OAUTH_ISSUER_URL='https://auth.example.com'
export MEMORYHUB_OAUTH_INTROSPECTION_URL='https://auth.example.com/oauth/introspect'
export MEMORYHUB_OAUTH_CLIENT_ID='memoryhub-resource-server'
export MEMORYHUB_OAUTH_CLIENT_SECRET='replace-with-a-secret'
python main.py
```

## Лицензия

Этот проект распространяется под лицензией [**GNU Affero General Public License v3.0**](LICENSE)
