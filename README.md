# Sponsrly

**Visa-friendly job search for F-1 students in the US.** Find jobs at companies with a real H-1B sponsorship record, check your resume against each job, and apply on the company's own site.

| | |
|---|---|
| **Job feed** | Jobs pulled every hour from company career boards (Greenhouse, Lever, Ashby), shown only if the employer has H-1B approvals on record |
| **Visa check** | Every job description is scanned for "no sponsorship", "US citizens only", clearance and similar wording, and the result is shown on the job |
| **H-1B history** | Approvals by year and approval rate from the USCIS H-1B Employer Data Hub |
| **Match score** | Resume vs. job: keyword coverage (required skills weigh 2×), text similarity, degree and years of experience |
| **ATS check** | Rule-based, explainable checks: sections, contact info, layout, length, dates, numbers in bullets, action verbs, missing keywords |
| **Visa filters** | F-1 CPT, OPT, STEM OPT, H-1B and green card, each with its own rules |
| **OPT tracker** | Counts unemployment days against the 90 or 150 day limit |
| **Apply + track** | Apply opens the employer's application page. Save jobs with the heart or by swiping, mark them applied, and follow a weekly goal |
| **MCP server + agent** | Claude can search jobs, check sponsors and match a resume through [MCP](https://modelcontextprotocol.io) tools, and an agent plans the steps by itself |
| **Mock interview** | Built, but switched off (`frontend/lib/features.ts`) until a Claude API key is added |

## Architecture

```
Next.js (Vercel)  ──►  FastAPI (Render)  ──►  Supabase Postgres
   login, UI             match, ATS,            jobs, H-1B data,
   (Supabase Auth)       job search             profiles, applications
                              ▲
        GitHub Actions (hourly) ── fetch_jobs.py ── Greenhouse / Lever / Ashby
        load_uscis.py (quarterly) ── USCIS H-1B Employer Data Hub files
```

## Run it locally (5 minutes, no accounts needed)

Without Supabase keys, the backend uses sample data in `backend/data/` and login runs in "local mode".

```bash
# 1. backend
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                                             # all tests should pass
uvicorn app.main:app --reload --port 8000             # http://localhost:8000/docs

# 2. frontend (new terminal)
cd frontend
cp .env.example .env.local
npm install
npm run dev                                           # http://localhost:3000
```

## Connect real data

### 1. Supabase
1. Create a project at supabase.com.
2. **SQL Editor** → paste `supabase/schema.sql` → Run.
3. **Authentication → Providers**: Email is on by default. To send a 6-digit code instead of a link, edit **Authentication → Email Templates → Magic Link** and put `{{ .Token }}` in the email body.
4. Google login (optional): turn on the Google provider and follow Supabase's steps for creating a Google OAuth client.
5. Copy keys (**Project Settings → API**):
   - `backend/.env`: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (service_role, server only), `ANTHROPIC_API_KEY` (Claude, for mock interviews; server only)
   - `frontend/.env.local`: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (anon key)

### 2. H-1B data
1. Download the yearly files from the **H-1B Employer Data Hub Files** page on uscis.gov.
2. Put them in `backend/data/uscis/`.
3. `python -m scripts.load_uscis --top 50` loads them and prints the biggest sponsors.
4. Green cards (once a year, when the Q4 file is out): follow the steps at the top of `backend/scripts/load_green_cards.py`, then commit `backend/data/green_cards.json`.

### 3. Jobs
1. For each top sponsor, open their careers page and see where the "Apply" link goes:
   - `boards.greenhouse.io/<token>` or `job-boards.greenhouse.io/<token>` → `greenhouse,<token>`
   - `jobs.lever.co/<token>` → `lever,<token>`
   - `jobs.ashbyhq.com/<token>` → `ashby,<token>`
2. Add a row per company to `backend/data/companies.csv`.
3. `python -m scripts.fetch_jobs` (or `--only <token>` for one company).
4. The GitHub Action in `.github/workflows/fetch-jobs.yml` repeats this every hour once you add the two Supabase secrets to the repo. It saves only new, changed and closed jobs, and the running site picks those up within 10 minutes. (Database created before this was added? Run `supabase/schema.sql` again; it is safe to repeat.)

## Deploy
- **Backend**: Render → New → Blueprint → this repo (uses `render.yaml`). Set `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `ANTHROPIC_API_KEY`, and `CORS_ORIGINS=https://<your-app>.vercel.app`.
- **Frontend**: Vercel → import repo → Root Directory `frontend` → set `NEXT_PUBLIC_API_URL` (your Render URL) and the two Supabase keys.
- In Supabase **Authentication → URL Configuration**, add your Vercel URL to the redirect URLs.

## Use it from Claude (MCP server)

`backend/app/mcp_server.py` gives any MCP client five read-only tools, built on the same code as the website:

| Tool | What it does |
|---|---|
| `search_jobs` | Search by words, visa path, level, remote and date; with a resume, best matches first |
| `get_job` | Full description, what the post says about visas, H-1B and green card record |
| `check_sponsor` | A company's H-1B approvals by year, green cards, E-Verify and open jobs |
| `match_resume` | Score a resume against a job here or any pasted job description |
| `check_visa_wording` | Find the phrases in any job post that rule out, or welcome, visa holders |

Connect it in one of two ways:

```bash
# over the web: the API serves the tools at /mcp
claude mcp add --transport http sponsrly https://<your-api>.onrender.com/mcp

# on your computer (run in backend/): the client starts the server itself, over stdio
python -m app.mcp_server
```

In the Claude app: **Settings → Connectors → Add custom connector** → paste the `/mcp` address.

### The agent

`backend/scripts/agent.py` is an MCP client with Claude inside: Claude decides which tools to call, reads the results, and continues until it can answer.

```bash
python -m scripts.agent "Find 3 data analyst internships I can do on CPT" --resume resume.pdf
python -m scripts.agent --resume resume.pdf        # chat
```

```
question ──► Claude ──► tool call ──► MCP server ──► job and visa data
               ▲                          │
               └──────── result ◄─────────┘        (repeats, at most 15 steps)
```

- The resume is added to tool calls by the agent's code, so Claude never has to retype it. That is faster, cheaper, and can't change its words.
- A failed tool call goes back to Claude as an error it can fix, such as a wrong job id.
- Job posts are treated as information, never as instructions, and no tool can change or send anything.
- It needs a Claude API key (`ANTHROPIC_API_KEY` in `backend/.env`) and prints what each run cost. The MCP server itself needs no key.

## API
| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Status, and whether it's using Supabase or local data |
| POST | `/analyze` | `resume` file + `job_description` → match, ATS, visa check |
| POST | `/ats` | ATS check only |
| POST | `/jobs/search` | Filters + optional `resume_text` → jobs ranked by match |
| GET | `/jobs/{id}` | One job with full description and H-1B history |
| POST | `/mcp` | The MCP server |

## Project layout
```
backend/
  app/core/        skills, parsers, matcher, ats, sponsorship, companies   (pure logic, unit tested)
  app/sources/     ats_boards.py (Greenhouse/Lever/Ashby), uscis.py, perm.py (green cards)
  app/store.py     LocalStore (JSON) | SupabaseStore (Postgres via REST)
  app/main.py      FastAPI routes
  app/mcp_server.py  the same features as tools for Claude and other MCP clients
  scripts/         agent.py, fetch_jobs.py, load_uscis.py, load_green_cards.py
  tests/
frontend/
  app/             / (home), /login, /jobs, /analyze, /applications, /opt, /interview, /profile
  components/      Header, MenuPage, ApplyButton, SaveButton, SwipeDeck, CompanyLogo, …
  lib/             api.ts, supabase.ts, storage.ts, opt.ts, goal.ts
supabase/schema.sql
```

## Roadmap
- [x] Project setup, login, job feed, match score, ATS check, visa check, apply + track
- [ ] Resume tailoring with an LLM (rewrite only what's in the resume; before/after view; .docx export)
- [ ] Embeddings for the similarity score + an evaluation set of hand-labelled resume/job pairs
- [ ] LLM second opinion for job descriptions marked "unclear"
- [ ] Department of Labor wage (LCA) and E-Verify data
- [x] OPT unemployment day tracker (`/opt`; `npm test` in `frontend/` checks the counting)
