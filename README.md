# E-Commerce Platform — Django REST API

A Django e-commerce application being upgraded with a versioned REST API. The existing server-rendered storefront remains available while API functionality is added incrementally.

## Backend stack

- Python 3.12+
- Django 5.2
- Django REST Framework
- PostgreSQL (via `DATABASE_URL`); SQLite for local development
- SimpleJWT with refresh-token rotation and blacklist support
- django-filter and DRF search/ordering
- drf-spectacular / Swagger UI
- WhiteNoise and Gunicorn

## API v1

Base URL: `/api/v1/`

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `auth/register/` | Public | Create an account |
| POST | `auth/token/` | Public | Obtain access and refresh JWTs |
| POST | `auth/token/refresh/` | Public | Rotate/refresh tokens |
| POST | `auth/token/blacklist/` | Authenticated | Blacklist a refresh token |
| GET | `auth/me/` | Authenticated | Current user |
| GET | `products/` | Public | Active products, paginated |
| GET | `products/{slug}/` | Public | Product detail |
| POST/PATCH/DELETE | `products/` | Staff | Product management |
| GET/POST | `addresses/` | Authenticated | List/create own addresses |
| GET/PATCH/DELETE | `addresses/{id}/` | Authenticated | Manage own address |
| GET | `orders/` | Authenticated | List own orders (staff can view all) |
| GET | `orders/{id}/` | Authenticated | Order detail with items |

Product list supports `?search=`, `?ordering=price`, `?ordering=-price`, and page-number pagination.

## Local setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set a unique `DJANGO_SECRET_KEY`. If using PostgreSQL, set `DATABASE_URL`; otherwise SQLite is used for local development.

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Swagger UI: `http://127.0.0.1:8000/api/docs/`

## Authentication

Send the access token in the request header:

```http
Authorization: Bearer <access_token>
```

Never commit real secrets, database files, media uploads, or environment files. Use environment variables for deployment credentials.

## Development status

This is the first API foundation milestone. Payment processing, persistent cart APIs, inventory reservation, idempotent checkout, audit events, and automated integration/CI deployment checks are follow-up milestones. Do not describe the project as fully production-ready until those workflows are implemented, tested, and deployed.
