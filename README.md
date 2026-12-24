# 🎣 Fisherman: your personal job board

Fisherman searches free job sources every morning and keeps only the jobs that fit you:

- **the right titles**: your title plus similar titles and one seniority level up and down (Claude suggests them, you tick the ones you want);
- **the right place**:
  - remote worldwide;
  - remote in your region (e.g. "Remote - EMEA");
  - remote in a neighbouring country;
  - any on-site, hybrid or remote job located in your country;
- **fresh**: posted in the last 30 days.

New matches land in the app and in a daily email. The app is a moonlit lake in pixel art, with a fishing name and a plain subtitle on every page:

| Page | What it is |
|---|---|
| **The Lake** | Dashboard: new jobs, your basket, interviews, catch per day, the application funnel, sources and work types |
| **Today's Catch** | New jobs as cards: *Save*, *I applied*, *Release* (hide for good) or *Open*. Changes save at once |
| **Fish Basket** | Your applications as a board (Saved → Applied → Interview → Offer / Rejected) with notes, plus a table of every job |
| **Tide Chart** | Search analytics: what each source found, why jobs were dropped, flags, quiet sources |
| **Bait & Line** | Search setup: title or CV, country, deal-breakers, sources, schedule |
| **Sonar** | Ready-to-click Google X-Ray searches |
| **Fishing Spots** | Company watchlist |
| **Tackle Box** | Settings |

**Cast the line** (top right) runs today's search right away, without the email.

> This repository is a **template**. Everyone, including the author, makes their **own private copy**, so your CV, job list and keys are never public.

---

## How it works

```
Setup wizard (once)
  1. Job title or CV  → Claude suggests related titles (−1 / same / +1 level)
  2. Country          → continent, sub-region, neighbours (built-in data) + main cities (Claude)
                        + deal-breakers: your languages, where you may work, relocation, clearance, lowest salary
  3. Sources          → free boards + niche boards Claude picks for your field + Google X-Ray searches
  4. Schedule & email

Every morning (GitHub Actions, free)
  collect → remove duplicates → title check → ≤30 days old → remote / hybrid / on-site + location check
          → deal-breaker flags → save to data/jobs.json in your private repo → email digest
```

**Deal-breaker flags.** Fisherman reads each kept ad for things that can rule you out and adds an orange flag with the sentence it found: a work permit or citizenship you don't have ("must be authorised to work in the EU"), a language you don't speak ("fluent German required", or an ad written in German), a security clearance, required relocation, or a salary below your floor. "Nice to have" wording (plus, bonus, ideally…) is ignored. Flags never hide a job; *Today's Catch* has a "Hide flagged" switch if you want them out of the way. The salary floor only compares jobs that state a salary in your own currency.

**Quiet sources sleep.** A job board that gave you nothing in 30 days is checked once a week instead of every day, and wakes up as soon as it finds a match. The same goes for watched companies with no matching job for 60 days. Tick *Keep daily* on the Tide Chart to stop that for any source or company.

**Tide Chart.** A search-analytics page: how many jobs each step found and dropped, each source's results over 30 days, flags, undated jobs, Serper credits, and suggestions (e.g. "You released 4 'Platform Engineer' jobs and saved none. Untick this title?").

**Rules first, AI second.** Keyword rules decide most jobs for free. Only unclear ones (e.g. an ad that just says "Remote") go to Claude's cheapest model in one batch. A typical month costs well under $1 in Claude API usage. If Claude isn't available, unclear jobs are kept and marked ⚠️ *needs review*.

### Where the jobs come from (all free)

| Source | What it is |
|---|---|
| Himalayas, Remotive, Jobicy, Remote OK, We Work Remotely, Working Nomads | Remote job boards with free public APIs / RSS |
| **Company watchlist** (*Fishing Spots*) | Company career boards on Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Teamtailor and Personio. These have free public job feeds (no key) with real posting dates, and most say whether a job is remote or hybrid. Usually the best source. Add a company by pasting a link to one of its job ads; companies on other systems (e.g. Workday, or a custom careers site) can't be watched this way. |
| **Weekly discovery** (optional) | Runs a few Google X-Ray searches through [Serper](https://serper.dev) (2,500 free searches at signup) to *find* hiring companies and add them to your watchlist. 40 searches a week makes the free credits last about a year. |
| Hacker News "Who is hiring?" | Monthly thread, good for tech/startups |
| Niche RSS boards | Picked for your field (e.g. Python.org jobs, design boards). Add your own in `sources/registry.yaml`. |
| Adzuna (optional) | Free API key, jobs located in ~19 countries |
| **Sonar page** (X-Ray searches) | Ready-to-click Google searches (with the *Past month* filter) for manual digging, including LinkedIn, Recruitee, Teamtailor, Personio, Wellfound |

**About "Past month" in Google:** the `tbs=qdr:m` filter (Tools → Any time → Past month) is used both by the clickable links and the weekly discovery. Google applies it to when it *last saw the page*, not when the job was posted. Fisherman therefore also reads the real posting date from the job page (`datePosted`). If a page has no date, the job is removed 30 days after Fisherman first saw it.

---

## Set up your own copy (about 20 minutes, no coding)

### 1. Make a private copy
1. On this repo's GitHub page, click **Use this template → Create a new repository**.
2. Leave **Include all branches** off, and under **Choose hash algorithm** pick **SHA-256** to match this template (otherwise GitHub says *"The repository hash algorithm must match the template's hash algorithm"*).
3. Choose **Private**, then click **Create repository**.

### 2. Get your keys
| Key | Where | Needed? |
|---|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) → API keys → Create key (when asked where it will run, pick *Somewhere else*) | Yes (setup + daily checks, cents per month) |
| `GMAIL_ADDRESS` + `GMAIL_APP_PASSWORD` | Google Account → Security → 2-Step Verification → **App passwords** | For the email digest |
| `SERPER_API_KEY` | [serper.dev](https://serper.dev) (free signup credits) | Optional: weekly company discovery |
| `ADZUNA_APP_ID` + `ADZUNA_APP_KEY` | [developer.adzuna.com](https://developer.adzuna.com) | Optional: country jobs |
| `GH_TOKEN` | GitHub → Settings → Developer settings → **Fine-grained tokens**. Pick *only your private Fisherman repo*, permission **Contents: Read and write** | For the hosted app (step 4) |

### 3. Add the keys for the daily search
In **your private repo**, go to **Settings → Secrets and variables → Actions → New repository secret**. Add `ANTHROPIC_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, and the optional ones if you have them.

### 4. Open the app (choose one)

**A) In the browser with Streamlit Community Cloud (recommended).** Nothing to install, and it works on your phone.
1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Click **Create app**, pick your private repo and branch, and set the main file to `app.py`.
3. Under **Advanced settings → Secrets**, paste in:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   GH_TOKEN = "github_pat_..."
   GH_REPO = "your-username/your-private-repo"
   ```
4. Deploy. Then, in the app's **Settings → Sharing**, make sure **only you** can view it.

   The app saves your changes (statuses, notes, settings) back to your private repo through `GH_TOKEN`. If your repo is ever public, the app shows a red warning.

**B) On your own computer (advanced).**
```bash
git clone https://github.com/your-username/your-private-repo.git
cd your-private-repo
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # fill in ANTHROPIC_API_KEY; leave GH_* empty
streamlit run app.py
```
When running locally, the app writes to the `data/` folder on your computer. Commit and push it (`git add data && git commit -m "my setup" && git push`) so the daily search sees your setup. Pull before you open the app to get the latest jobs.

### 5. Set up your search
Open the app, then go through **Bait & Line** → job title or CV → country → sources → schedule. Click **Save setup**.

### 6. First search
In GitHub, go to **Actions → Daily job search → Run workflow**. After that it runs every morning at the hour you picked. You can also press **Cast the line** at the top of the app.

---

## Good to know
- **GitHub Actions minutes:** the workflow wakes up every hour (GitHub can't schedule in your timezone) and only searches once a day, at your hour. That is about 720 minutes a month, within the 2,000 free minutes for private repos.
- **Hide forever:** *Release* a job (or set its status to `hidden` in the Fish Basket table) and it never comes back.
- **Broken source?** The *Tide Chart* page shows how many jobs each source returned, what you kept from it, and its last error.
- **Your data:** `data/profile.json`, `data/jobs.json`, `data/watchlist.json`, `data/state.json`. They are plain JSON in your private repo, so you can open them in GitHub.
- **Be a good citizen:** these sources are free. Fisherman makes a handful of requests a day and links back to the original job ad. Don't turn the schedule up to "every minute".

## For developers
```bash
pip install -r requirements.txt
pytest                                                   # unit tests
python -m fisherman.pipeline.run_daily --dry-run         # live run, prints matches, saves nothing
python -m fisherman.pipeline.run_daily --only himalayas,ats_watchlist --dry-run
```
Code map:
- `fisherman/setup/`: CV parsing, title suggestions, location, search strategy
- `fisherman/collectors/`: one parser per source
- `fisherman/pipeline/`: dedupe, freshness, title and location rules, deal-breaker flags and salary, source scheduling, feedback, and the daily orchestrator
- `views/`: Streamlit pages; `fisherman/theme.py`: the pixel-art look (CSS, header, cards); `.streamlit/config.toml`: colours and fonts
- `fisherman/scene.py`: the animated lake scene. After changing a sprite, run `python -m fisherman.scene` to rewrite `static/scene.svg`
- `static/fonts/`: Press Start 2P, Pixelify Sans and Nunito, bundled so the app makes no calls to Google Fonts (SIL Open Font License, see `static/fonts/LICENSE.txt`)
- `sources/registry.yaml`: the list of job boards

Models: setup uses `claude-opus-5-5` (a few calls, once) and daily checks use `claude-haiku-5-5`. Override them with the `FISHERMAN_SETUP_MODEL` / `FISHERMAN_DAILY_MODEL` environment variables.
