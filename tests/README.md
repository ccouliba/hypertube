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
python3 -m pytest tests/ -m streaming
python3 -m pytest tests/ -m celery
python3 -m pytest tests/ -m maintenance
python3 -m pytest tests/test_torrent_service.py
```

The default pytest configuration reports line and branch coverage in the
terminal and writes HTML/XML reports. The HTML report is available at
`htmlcov/index.html`.

## Test organization

| File | Focus |
|---|---|
| `test_app_bootstrap.py` | Loads dotenv values before importing application configuration |
| `conftest.py` | App/database fixtures, auth data, and external-client mocks |
| `test_auth_routes.py` | Authentication, refresh-cookie rotation, logout, and user routes |
| `test_auth_service.py` | Authentication and user-service behavior |
| `test_auth_dao_models.py` | Auth persistence failures and user/refresh-token model contracts |
| `test_celery_tasks.py` | Download monitoring, post-processing, conversion, and maintenance tasks |
| `test_celery_context.py` | Flask app lifecycle, task context, and Beat schedule |
| `test_maintenance_service.py` | Retention delegation, deletion counts, and DAO failure propagation |
| `test_search_routes.py` | Search route validation, defaults, and response contract |
| `test_search_providers.py` | Provider HTTP contracts, metadata enrichment, and aggregation |
| `test_search_service.py` | Search aggregation, enrichment, and pagination |
| `test_streaming_routes.py` | Stream cookie authentication, range forwarding, and nginx handoff |
| `test_streaming_service.py` | File confinement, range responses, availability, and FFmpeg remux |
| `test_torrent_service.py` | qBittorrent calls, status mapping, and file selection |
| `test_video_routes.py` | Video route authorization, validation, CRUD, and response contract |
| `test_video_dao_models.py` | Batch DAO queries, cleanup persistence, and video model serialization |
| `test_video_service.py` | Video persistence, updates, status, and file metadata |

Database rows are cleared between tests. Authenticated requests use tokens
signed with the same test key that the application verifies. Search route
tests replace the route's service, so they do not depend on network access.

## Coverage

The suite currently has a **60% branch-inclusive coverage floor**. The latest
measured run passed 247 cases at 85.41%; this floor is a regression guard, not
a claim that every backend area is adequately covered. Video DAO persistence
and serialization paths are covered; remaining unused auth DAO methods,
model representation/polymorphic mapping branches, and provider branches need
review before the threshold should be raised.
