# pakinggan

pakinggan is a music tracking and discovery platform that helps users organize their personal music library, track listening activity, and discover their listening preferences. It also provides a space for users to share their music taste through personalized profiles, allowing others to explore their collections and discover new music.

Inspired by my interest in music, the project aims to make it easier for people to express their musical identity, share the music they love, and connect with others through music discovery.

_Pakinggan mo na!_

## Features

- User account creation and management
- Dashboard with an overview of listening statistics
- Personal music library for artists, albums, and tracks
- Shared music catalogue for discovering and saving music
- Listening history and now playing functionality
- Last.fm integration for tracking listening activity and fetching music metadata
- Public profiles for sharing music preferences

## Tech Stack

- **Frontend:** React, TypeScript, Vite
- **Backend:** Python, FastAPI
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy
- **Migrations:** Alembic
- **Music Integration:** Last.fm API

## Project Structure

```text
pakinggan/
├── client/    # React frontend
└── server/    # FastAPI backend
```

## Getting Started

### Prerequisites

- Node.js (22 or later)
- npm
- Python (3.12 or later)
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop

### 1. Clone the Repository

```bash
git clone https://github.com/BitPingu/pakinggan.git
cd pakinggan
```

### 2. Configure the Backend

Create a `server/.env` file using `server/.env.example` as a template.

Configure the required environment variables, including your database URL, JWT secret, and Last.fm API credentials.

Install dependencies:

```bash
cd server
uv sync
```

### 3. Configure the Frontend

Create a `client/.env` file using `client/.env.example` as a template.

Install dependencies:

```bash
cd ../client
npm install
```

### 4. Start PostgreSQL and Mailpit

From the project root:

```bash
docker compose up -d
```

This starts PostgreSQL and Mailpit.

Mailpit captures outgoing emails during local development, allowing you to test password-reset emails without sending messages to real inboxes.

The Mailpit web interface is available at:

[http://localhost:8025](http://localhost:8025)

### 5. Configure Email Delivery

The backend supports Mailpit for local development and Resend for production email delivery.

The following settings can be configured in `server/.env`:

| Variable            | Default                   | Description                                        |
| ------------------- | ------------------------- | -------------------------------------------------- |
| `EMAIL_PROVIDER`    | `mailpit`                 | Email provider (`mailpit` or `resend`)             |
| `FRONTEND_URL`      | `http://localhost:5173`   | Frontend URL used to generate password-reset links |
| `SMTP_HOST`         | `localhost`               | SMTP server hostname                               |
| `SMTP_PORT`         | `1025`                    | SMTP server port                                   |
| `SMTP_FROM_EMAIL`   | `noreply@pakinggan.local` | Sender email address for SMTP                      |
| `SMTP_USE_TLS`      | `false`                   | Whether to use STARTTLS                            |
| `RESEND_API_KEY`    | None                      | API key used for Resend                            |
| `RESEND_FROM_EMAIL` | `onboarding@resend.dev`   | Sender email address for Resend                    |

For local development, use the default Mailpit configuration.

For production, set `EMAIL_PROVIDER=resend` and configure the Resend API key and sender email address. Do not use Mailpit as a production email service.

### 6. Run Database Migrations

From the `server/` directory:

```bash
uv run alembic upgrade head
```

This applies any pending database migrations.

When making database schema changes, create and review a new Alembic migration, then commit the migration file alongside the corresponding backend changes.

Production database migrations are automated through GitHub Actions when changes are pushed to `main`. See the deployment workflow below.

### 7. Access the Database

PostgreSQL runs in Docker. To access the database interactively, run the following command from the project root:

```bash
docker exec -it pakinggan-db psql -U pakinggan -d pakinggan
```

Once connected, you can execute SQL queries directly. For example, to view registered users:

```sql
SELECT id, username, email FROM users;
```

To exit the PostgreSQL terminal:

```text
\q
```

### 8. Start the Backend

From the project root:

```bash
npm run server:dev
```

The API will be available at:

- API: [http://localhost:8000](http://localhost:8000)
- API documentation: [http://localhost:8000/docs](http://localhost:8000/docs)

### 9. Start the Frontend

Open a separate terminal from the project root:

```bash
npm run client:dev
```

The frontend will be available at:

[http://localhost:5173](http://localhost:5173)

## Scripts

All commands can be run from the project root using the root `package.json`.

| Command                | Description                                      |
| ---------------------- | ------------------------------------------------ |
| `npm run dev`          | Start the frontend development server            |
| `npm run format`       | Format project files with Prettier and Ruff      |
| `npm run format:check` | Check formatting without modifying files         |
| `npm run lint`         | Run ESLint and Ruff                              |
| `npm run build`        | Build the frontend for production                |
| `npm run test`         | Run backend tests                                |
| `npm run check`        | Run formatting checks, linting, build, and tests |

### Recommended Workflow

Run `npm run format` to format files when needed.

Run `npm run check` before committing changes to verify formatting, linting, tests, and the production build.

Make sure PostgreSQL is running and the `pakinggan_test` database has been created before running the checks.

## Deployment

### Database Migrations

Production database migrations are automated using GitHub Actions and Alembic.

When changes are pushed to the `main` branch:

1. GitHub Actions checks out the repository and installs backend dependencies using `uv.lock`.
2. Alembic runs `uv run alembic upgrade head` against the production Neon PostgreSQL database.
3. Render deploys the backend after the GitHub Actions CI check passes.

The workflow is defined in `.github/workflows/database-migrations.yml`.

The following repository secret must be configured under **GitHub → Settings → Secrets and variables → Actions**:

| Secret         | Description                                                |
| -------------- | ---------------------------------------------------------- |
| `DATABASE_URL` | Connection URL for the production Neon PostgreSQL database |

Render's backend service should use **After CI Checks Pass** for its Auto-Deploy setting so the deployment waits for the migration workflow to succeed.

For local development, database migrations must still be applied manually using the command in the Getting Started section.
