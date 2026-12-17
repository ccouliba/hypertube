# Backend tests

The suite exercises the Flask API and service layer with an in-memory SQLite
database. Tests do not require a running PostgreSQL, Redis, qBittorrent, or
search-provider service; external clients are mocked.

## Run the suite

Install the backend dependencies from the repository root, then run:

```bash
python3 -m pip install -r app/requirements.txt
make test
```

Run a domain or API subset:

```bash
python3 -m pytest tests/ -m auth
python3 -m pytest tests/ -m search
python3 -m pytest tests/ -m "video and api"
python3 -m pytest tests/test_torrent_service.py
```

The default pytest configuration reports line and branch coverage in the
terminal and writes HTML/XML reports. The HTML report is available at
`htmlcov/index.html`.

## Test organization

| File | Focus |
|---|---|
| `conftest.py` | App/database fixtures, auth data, and external-client mocks |
| `test_auth_routes.py` | Authentication, refresh-cookie rotation, logout, and user routes |
| `test_auth_service.py` | Authentication and user-service behavior |
| `test_search_routes.py` | Search route validation, defaults, and response contract |
| `test_search_service.py` | Search aggregation, enrichment, and pagination |
| `test_torrent_service.py` | qBittorrent calls, status mapping, and file selection |
| `test_video_routes.py` | Video route authorization, validation, CRUD, and response contract |
| `test_video_service.py` | Video persistence, updates, status, and file metadata |

Database rows are cleared between tests. Authenticated requests use tokens
signed with the same test key that the application verifies. Search route
tests replace the route's service, so they do not depend on network access.

## Coverage

The suite currently has a **60% branch-inclusive coverage floor**. The latest
measured baseline was 166 passing cases at 62%; this floor is a regression
guard, not a claim that every backend area is adequately covered. Streaming,
Celery tasks, provider integrations, and some maintenance/auth paths still
need focused tests before the threshold should be raised.
