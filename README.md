# ClinicFlow

Appointment + patient intake for small clinics — the PLAIN-track build from a PoC
comparing BMAD-driven delivery with plain AI prompting. Synthetic data only. See
[docs/scheduling.md](docs/scheduling.md) for the scheduling rules, roles and API.

## Prerequisites

Node 22+, [uv](https://docs.astral.sh/uv/), PostgreSQL 16+.

## Setup

```sh
cp .env.example .env          # then fill DATABASE_URL and JWT_SECRET
npm install
uv --directory apps/api sync
npm run db:upgrade
npm run db:seed                # synthetic demo clinic: staff, hours, fake patients
npx -w @clinicflow/web playwright install chromium
```

## Everyday commands

| Command                        | What it does                                                 |
| ------------------------------ | ------------------------------------------------------------ |
| `npm run dev:api`              | FastAPI on http://localhost:8000 (docs at `/docs`)           |
| `npm run dev:web`              | React app on http://localhost:5173                           |
| `npm run lint`                 | ESLint + Prettier (web), ruff (api)                          |
| `npm run typecheck`            | tsc (web), mypy --strict (api)                               |
| `npm test`                     | pytest (api) against real Postgres                           |
| `npm run e2e`                  | Playwright; starts api + web itself                          |
| `npm run api-types`            | Regenerate `packages/api-types` from the API's OpenAPI spec  |
| `npm run db:revision -- "msg"` | New Alembic migration (autogenerate)                         |
| `npm run db:seed`              | Seed synthetic demo data (idempotent; refused in production) |

## Demo logins (synthetic, local only)

After `npm run db:seed`, every account below uses the password in `SEED_PASSWORD`
(default `clinicflow-demo`). These people are fictional.

| Role         | Email                                                                                  |
| ------------ | -------------------------------------------------------------------------------------- |
| ADMIN        | admin@maplegrove.test                                                                  |
| DOCTOR       | aisha.rahman@maplegrove.test, tom.becker@maplegrove.test, lucia.moreno@maplegrove.test |
| RECEPTIONIST | front1@maplegrove.test, front2@maplegrove.test                                         |

How scheduling works (rules, roles, API): [docs/scheduling.md](docs/scheduling.md).

## Layout

```
apps/api            Python 3.12 · FastAPI · SQLAlchemy 2 · Alembic · pytest (uv project)
apps/web            React · TypeScript · Vite · Playwright
packages/api-types  TS types generated from the API's OpenAPI spec (do not hand-edit)
docs/               scheduling rules, tickets, metrics.md
```
