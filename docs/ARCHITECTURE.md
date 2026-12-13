# Architecture

## High-level
```
Angular (PrimeNG)  --HTTPS/JSON-->  FastAPI
                                      |-- auth (JWT)
                                      |-- ingestion pipeline  --> extractors --> LLM (tags/title/tasks) --> embed --> store
                                      |-- query agent (tool-calling loop) --> tools --> stores
                                      |-- scheduler (reminders)
                                      v
                        SQL DB (SQLite -> Postgres)   VectorStore (local -> pgvector)
                        File storage (Supabase Storage, private bucket)
```

## Backend layout (planned)
One folder per feature; rules in `.claude/skills/backend-conventions/SKILL.md`.
```
backend/app/
  main.py            app factory, router registration only
  core/              config (pydantic-settings), security (JWT, hashing), logging, errors
  db/                base model, session, alembic migrations
  integrations/
    llm/             get_chat_model(), get_embeddings() via LangChain init_chat_model/init_embeddings
    vector/          get_vector_store() returning a LangChain VectorStore (Chroma -> PGVector)
    file_storage/    Supabase Storage behind a small FileStorage interface
  modules/           each has router, service, repository, models, schemas, errors
    auth/            signup, login, refresh
    memories/        dumps + ingestion extractors (text, image, pdf, excel, link, maps)
    chat/            LangGraph query agent, @tool definitions, prompts
    tasks/           tasks, timeline, APScheduler reminders
  tests/             mirrors modules/
```

## Frontend layout (planned)
Angular standalone components + PrimeNG; rules in `.claude/skills/frontend-conventions/SKILL.md`.
```
frontend/src/app/
  app.config.ts / app.routes.ts   providers and lazy-loaded feature routes
  core/                           auth (service, guards), http (interceptors), config
  layout/                         app shell (navbar, menu)
  shared/                         reusable UI used by 2+ features
  features/                       auth, home, timeline
    home-page/ ...                routed screens, one folder each (Angular CLI naming, no suffixes)
    components/                   small pieces used by that feature's screens
    memories-api.ts               only place that calls the backend
    memory.ts                     type mirroring a backend schema
```

## Data model (v1)
- `users`: id, name (display name chosen at signup, not unique, 1-50 characters), email (unique, lowercase, used to log in), password_hash, created_at, updated_at
- `memories`: id, user_id, type (text|image|pdf|excel|link|map), title (editable), raw_text, extracted_text, summary,
  link_title, link_description, source_url, source_memory_id (a saved answer's original memory), tags(json), created_at. One memory = everything in the add box when
  Remember is pressed (text and/or files). `summary` is a 1-3 line AI summary, null when it adds nothing.
- `attachments`: id, memory_id, user_id, kind (image|pdf|excel), file_name, file_path, file_size, content_type,
  extracted_text, preview_rows(json, spreadsheets only), created_at. A memory has zero or more attachments.
- `chunks`: id, memory_id, user_id, content, embedding (stored via LangChain VectorStore; metadata carries user_id, memory_id, created_at for filtering), created_at
- `tasks`: id, user_id, memory_id?, title, due_at, status (open|done), remind_at, created_at

All user-owned rows carry `user_id`; every query filters on it.

## Ingestion pipeline
1. Receive one memory: optional text plus zero or more files (multipart), saved together.
2. Detect type per part -> pick extractor: text as-is; image -> vision LLM (caption + OCR); PDF -> pypdf; Excel -> openpyxl/pandas;
   link -> fetch + readability clean; maps link -> parse place/coords from URL (no Maps API).
3. LLM enrichment (structured output): title, tags, summary, detected tasks/dates (relative dates resolved using user "now"/timezone).
   Links also store the page's title and description; spreadsheets store their first rows for the preview table.
4. Chunk -> embed -> `VectorStore.upsert`.
5. Persist memory + tasks.

## Query agent
LangGraph prebuilt ReAct tool-calling agent (LLM picks tools, tools run, results fed back, until final answer). Tools are LangChain `@tool` functions:
- `search_memories(query, date_from?, date_to?, type?)` — semantic search + metadata filter
- `list_tasks(range, status?)`
- `create_task(title, due_at)`
- `summarize(memory_ids)`
Date phrases ("yesterday", "few days back") are resolved by the LLM into date ranges given the current date in the system prompt.
Answers must cite the memory they came from.

## Swappability
- LangChain chat models, embeddings and `VectorStore` are the interfaces; thin factories in `app/integrations/llm` and `app/integrations/vector` pick the implementation from config.
- DB via `DATABASE_URL` (sqlite+aiosqlite -> postgresql+asyncpg). Avoid DB-specific SQL outside the vector layer.

## Auth
Email+password (argon2/bcrypt), short-lived JWT access token + refresh token. Angular uses an HTTP interceptor and route guards.

## Decisions
- 2026-10-31: Python/FastAPI backend; Angular + PrimeNG frontend.
- 2026-10-31: Gemini/Groq free tiers; model chosen by env.
- 2026-10-31: LangChain + LangGraph for all agentic/LLM plumbing (replaces earlier LiteLLM and custom VectorStore interface idea).
- 2026-10-31: SQLite + local vector in dev; design for pgvector swap.
- 2026-10-31: Google Maps handled by parsing pasted links only (no Maps API / billing).
- 2026-10-31: Feature-based module layout (router/service/repository per module); see backend-conventions skill.
- 2026-10-31: Frontend mirrors backend: feature folders, one api service per feature, no cross-feature imports; file names follow Angular's official style guide (CLI defaults, no .component/.service suffixes). See frontend-conventions skill.
- 2026-10-31: Reminders are in-app for the demo; email/push is a later option.
- 2026-11-01: One main screen, `home`, replaces the separate Dump, Memories and Chat screens: a multi-format add box in the middle and a Memories side panel with a plain search box. Adding and searching stay separate actions (no AI guessing which one you meant).
- 2026-11-01: Home UI built before the backend against an in-browser stand-in `memories-api.ts`; only that file changes when the real endpoints exist. Each file becomes its own memory (matches one `file_path` per memory row).
- 2026-11-01: App header lives in `layout/` and knows nothing about memories; screens drop their own content (the home search box) into its slot. Light/dark is a `core/theme` service toggling PrimeNG's `darkModeSelector` class, remembered in localStorage, defaulting to the OS setting. Username is a placeholder ("Guest") until auth exists.
- 2026-11-01: Asking is now a conversation, replacing the plain search box: the header ask bar turns the main area into a chat thread with follow-ups; "New memory" returns to the add box. The client sends the conversation so far with each question (`askQuestion(question, history)`), so follow-ups keep context without server-side chat storage. Answers may add the model's general knowledge, always flagged (`uses_general_knowledge` -> "Not from your memories" label); web search is a possible later tool. Until the agent exists, a keyword-matching stand-in answers and the chat shows a "Preview" badge.
- 2026-11-01: Memories can be opened into the chat (from the sidebar or an answer's memory card) as a full preview: text, image (PrimeNG Image lightbox), inline PDF, link, or file with Download. The API returns `file_url` and `file_size` per memory; the backend will serve uploads from a download endpoint (the stand-in uses browser `blob:` URLs). An opened memory is a user message whose `sources` hold it, so follow-up questions have it as context. Memories can be deleted from the sidebar after a confirm popup; their cards leave the chat too.
- 2026-11-01: One memory = everything typed and attached before pressing Remember. Files become `attachments` rows linked to the memory (replaces the earlier "each file becomes its own memory" decision). Memory `type` comes from the typed text when present (note/link/map), otherwise from the first file; titles fall back to "<first file> + N more". The preview shows the text, then each attachment with its own preview and Download.
- 2026-11-01: Look: Aura preset with an indigo primary (`core/theme/app-preset.ts`), Inter font from Google Fonts, app colour roles as `--ra-*` CSS variables built from PrimeNG tokens. Component restyling goes in the preset too (e.g. toasts are neutral cards in every severity; only the icon is coloured).
- 2026-11-01: Memories, not conversations, are the main objects (UI spec "Global Search & Memory Detail"). Each memory has its own page, `/home/memories/:memoryId`, with one layout for every format: header (Back, editable title, type, date, actions menu), original content exactly as saved, a short AI summary (hidden when null), then "Ask this memory" (next step). No permanent chat history; only an answer the user explicitly saves becomes a memory. The header ask bar becomes Global Search (`/home/search`), replacing the chat thread. This supersedes the chat-thread and "open into the chat" decisions above.
- 2026-11-01: `home` is a frame (sidebar + header) with child routes for its pages; route params arrive as component inputs (`withComponentInputBinding`). The sidebar list lives in a small `MemoryLibrary` service provided by the home page, so any page can refresh it after a save, rename or delete (the first shared state, justified by three pages sharing one list).
- 2026-11-01: Previews need no extra libraries: PDFs use the browser's built-in viewer (it has page navigation), spreadsheets show `preview_rows` read by the backend in a PrimeNG table, links show the page title/description read by the backend. The stand-in API starts with realistic sample memories whose files live in `frontend/public/samples/`; both go away with the stand-in.
- 2026-11-01: The initial-bundle warning budget is 550 kB (Angular default 500 kB): the first download is Angular, the router and the PrimeNG theme engine (about 115 kB compressed); feature code is lazy-loaded.
- 2026-11-01: "Ask this memory" (`askMemory(memoryId, question)`) answers only from the open memory and says so when the memory doesn't contain the answer (`found: false`) instead of guessing. Nothing is stored and only the latest answer is shown. "Save answer" (`saveAnswer(memoryId, answer)`) creates a new text memory titled by the question, with `source_memory` pointing back to the original; its page links to it ("Answer saved from ...").
- 2026-11-01: The detail page's original content is one viewer with a stage of fixed height (`--ra-stage-height`) for every format, so notes, images, PDFs, sheets and links look consistent: a bar on top (name, type and size, Open/Download/Copy), the preview fitted inside, and a part switcher when a memory has text and files. On wide screens the AI summary and "Ask this memory" sit beside it as cards (CSS container query); on narrow screens they stack below.
- 2026-11-01: Global Search (`/home/search?q=`) replaces the chat; the chat thread, `ChatMessage` and `askQuestion(question, history)` are removed. `searchMemories(query)` returns a short answer drawn only from memories (`answer.sources` points to them) plus up to five matching memories; when several match equally well, the answer has no sources and asks the user to pick from "Possible matches". The header search bar shows the current search, × clears it, and the query lives in the URL so Back returns to the results. Result cards show a thumbnail (photos) or a coloured type tile, title, type, a two-line snippet and the date; each memory type has its own colour (`MEMORY_TYPE_COLORS`), also used on the detail page.
- 2026-11-02: The header's centre slot and the search results share one width rule (`--ra-center-width`, `--ra-center-side` in `styles.scss`): equal side columns in the header grid and a matching width on the search page keep the bar and the results the same width and centre. Below 44rem of page width both switch to filling the space. On phones the root font size is 15px so all rem-based text shrinks evenly; text boxes stay at 16px because iPhone Safari zooms into smaller ones.
- 2026-11-02: Uploaded files go to a private Supabase Storage bucket (free tier), reached only from the backend with Supabase's new secret key (`SUPABASE_SECRET_KEY`, `sb_secret_...`; the legacy `service_role` key is deprecated). The browser never gets the key; files are shown through short-lived signed links. One `.env` at the repo root serves the backend, Compose and docs.
- 2026-11-02: Until auth exists, the memories endpoints use a stand-in dev user that only works when `ENVIRONMENT=development`. All memory code still takes `user_id`, so real login replaces one dependency.
- 2026-11-02: Database plumbing (`app/db/`): async SQLAlchemy 2 with one session per request (`get_session` dependency); the engine is created in the app factory and closed on shutdown. Every table inherits `Base`: UUID `id`, `created_at`, `updated_at` stored as UTC (`UtcDateTime` re-marks SQLite's zone-less values as UTC so the API never sends ambiguous times). Constraint names follow a fixed naming convention so migrations work on SQLite and Postgres. SQLite foreign keys are switched on per connection (off by default). Alembic reads `DATABASE_URL` from settings and uses batch mode for SQLite's limited ALTER TABLE. Tests each get a throwaway SQLite file.
- 2026-11-09: Auth is built in small steps, signup first. Passwords are hashed with Argon2 (`argon2-cffi`, `core/security.py`); only the hash is stored. Emails are lowercased by the signup schema and are unique in the database. A duplicate signup is detected by the database's unique rule on save (not by a check beforehand, which two simultaneous signups could both pass), and the repository turns it into `EmailAlreadyRegisteredError`. Refresh tokens will be stateless JWTs at first (logout only forgets them in the browser); storing them in a table is a later upgrade if revocation is needed. Email verification, forgot-password and social login are out of scope for now. Signing up reveals whether an email is taken (409), the usual trade-off for a simple demo.
- 2026-11-09: Error handling: every expected business error subclasses `DomainError` (`core/errors.py`), which carries its HTTP status, code and message; one handler turns them into `{"error": {"code", "message"}}`. This way `core/` never imports from `modules/`. Migrations use plain SQLAlchemy types, not app types such as `UtcDateTime`, so they stay frozen snapshots (autogenerate writes `app.db.base.UtcDateTime`; replace it with `sa.DateTime(timezone=True)` by hand).
- 2026-11-11: Frontend auth. The browser calls the API at a relative `/api/v1` (`core/config/api-config.ts`, from `src/environments`); in development `ng serve` proxies `/api` to the backend on port 8000 (`proxy.conf.json`), so no CORS is needed. For a deployment with the frontend and API on different addresses, set the production `apiBaseUrl` to the full URL and add a CORS setting to the backend; with one reverse proxy in front of both, nothing changes. The Angular dev server runs on port 4600 here.
- 2026-11-11: Tokens are kept in `localStorage` (one place: `core/auth/auth-session.ts`), alongside the email typed at login, which gives the greeting and header name (first word of the email, capitalised) without a `/auth/me` call. A cookie-based login would be safer against script injection but needs backend and CSRF work; revisit if needed. `core/` never imports from `features/`, which is why the session stores the email instead of fetching the user through the auth feature's API.
- 2026-11-11: Signup currently makes two calls in a row (signup, then login with the same details) because the backend's signup returns no tokens. Weakness: if login fails after signup succeeds, the account exists but the user sees an error. Planned fix, in its own round: signup returns tokens.
- 2026-11-11: Routes: `/home` sits behind `authGuard` (logged-out visitors go to `/login`); `/login` and `/signup` sit behind `guestGuard` (logged-in users go home). Form errors: "required" messages show only after the button is pressed; format messages (bad email, short password) show after the user has typed something and left the field, or after the button is pressed.
- 2026-11-11: Users have a `name`, asked for at signup, instead of a name guessed from the email (guessing gave odd results for emails like `info@` or `john123@`). It is a display name only: not unique, not used to log in (the email still is). Rules: required, spaces trimmed, 1-50 characters (a name of only spaces is refused). Accounts that existed before the column were migrated with the name "Guest"; the migration adds the column with that default and drops the default in a second step, so new accounts must always supply a name (two steps because SQLite's table rebuild would otherwise copy old rows into a column that has no default yet).
- 2026-11-11: `POST /auth/signup` (201) and `POST /auth/login` (200) now both return `AuthResponse`: access token, refresh token and the user (id, name, email, created_at). This supersedes the earlier "signup then login" two-call flow: signing up logs the user in with one request, so there is no state where the account exists but the login failed, and the frontend learns the name without a `/auth/me` call. The session stores only the tokens and the name. `POST /auth/refresh` still returns just a new access token.
- 2026-11-17: `POST /memories` saves a text memory for the logged-in user (201: id, content, created_at). First slice is text only: content is trimmed, 1-10,000 characters. The `memories` table has `user_id` (foreign key to users, indexed), and `content` as `Text`. Title, format (text/image/pdf/link), files and embeddings come later. The memories router imports `get_current_user` and the `User` type from the auth module: a small, deliberate exception to "no importing another module's models", because the type is only used in a hint.
- 2026-11-17: `GET /memories?limit=&offset=` returns `{items, total, limit, offset}`, the user's own memories newest first (default 20 per page, max 100). Ties on time are broken by id so paging never repeats or skips a row.
- 2026-11-17: `GET` and `DELETE /memories/{memory_id}`. A memory that does not exist and a memory owned by someone else both give the same 404 (`memory_not_found`), so ids cannot be probed. Delete is one scoped query (`WHERE id AND user_id`); "nothing deleted" means not found.
- 2026-11-17: `authInterceptor` (`core/http/`) adds `Authorization: Bearer` to requests to our API only. On a 401 it calls `/auth/refresh` once, saves the new access token and repeats the request; if the refresh fails it clears the session and goes to `/login`. Login, signup and refresh are skipped (a 401 there is just a wrong password). It calls `HttpClient` itself instead of `AuthApi` because `core/` never imports from `features/`. Several requests failing at once each refresh separately: harmless because refresh only returns a new access token, so a shared queue was not added.
- 2026-11-17: The memory response now has its final shape, matching the frontend `Memory`: id, type, title, raw_text, attachments, summary, link_preview, source_memory, created_at. `content` became `raw_text` (nullable, for file-only memories); the create body is `{text}`. `type` (text|link|map from the text; image|pdf|excel will come from files) and `title` (first line, max 60 characters) are worked out by the service, and `PATCH /memories/{id}` renames (1-200 characters). `summary`, `link_title/description`, `source_url` and `source_memory_id` are columns now but stay null until the AI parts exist; `attachments` is an empty list until the attachments table is added (next). Reason: shape it once so the frontend and later features never need a reshape. `type` is stored as plain text, not a database enum, so SQLite and Postgres behave the same. The create route will change from JSON to multipart when files arrive.
- 2026-11-17: Files. `POST /memories` is now a form (`text` and/or `files`), not JSON; with neither it answers 400 `empty_memory`. One `attachments` table (memory_id, user_id, kind, file_name, file_path, file_size, content_type, preview_rows, extracted_text); `user_id` is on the row too so every file query can filter by owner. Files live behind `FileStorage` (`integrations/file_storage/`: `save`, `read`, `delete`), chosen by `FILE_STORAGE` (only `local`, folder `LOCAL_STORAGE_DIR`, exists so far; a Supabase adapter plugs in later with no change to the memories code). Files are stored under `user_id/memory_id/attachment_id`, never under the user's file name. Rules: at most `MAX_FILES_PER_MEMORY` (5) files of `MAX_FILE_SIZE_MB` (10) each; only PNG, JPEG, GIF, WebP, PDF, XLSX, XLS and CSV (SVG is refused because it can carry scripts, and the type is checked against an allow-list, not guessed). The service stores the files first and the rows second, and removes the files again if the database save fails. Deleting a memory deletes its rows (relationship cascade) and then its files. `file_url` is a backend path that needs the login token, so the browser cannot use it directly in an `<img src>`: the frontend will fetch the file with the token and show it from a blob (the interceptor already adds the token). `preview_rows` and `extracted_text` are columns but stay empty until spreadsheets/OCR are read.
- 2026-12-13: Pins. `memories.is_pinned` (boolean, NOT NULL, default false, so old rows start unpinned; the migration is reversible, downgrade loses only the pins). `GET /memories` orders by `is_pinned desc, created_at desc, id`, so paging stays stable; `type` (repeatable, OR) and `pinned` (AND with `type`) filter it, and `total` uses the same filter conditions as the page. An unknown `type` is a 422 from the enum query parameter. A user may pin at most 10 (`PIN_LIMIT`); the 11th gives 409 `pin_limit_reached` (409 because the request is valid but clashes with the pins already used). The repository first locks the user's memory rows (`SELECT ... FOR UPDATE`, ignored by SQLite) and then does the count and the pin in one conditional UPDATE, so two simultaneous pins by the same user are serialised on Postgres and cannot both pass; the SQLite tests only cover the sequential case, so the Postgres locking is not tested. Re-pinning a pinned memory is a no-op. `PATCH` takes `title` and/or `is_pinned`; an empty body is a 422. Inside the pinned group the order is newest created first (there is no `pinned_at`).
