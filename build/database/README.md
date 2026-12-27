# Day 3 — Database (PostgreSQL + TimescaleDB)

One sentence: this is where all the project data lives, so the
backend (Day 4) and the dashboard (Day 5) can ask it questions
instead of reading CSV files every time.

## What is in this folder

| File | What it does |
|---|---|
| `schema.sql` | Creates 5 empty tables: `cases_weekly`, `forecasts`, `model_runs`, `hospitals`, `alerts` |
| `seed_forecasts.sql` | Puts the real Day 1 / Day 2 test scores into `model_runs` (4 rows) |
| `load_data.py` | Loads the two CSVs into the tables |
| `docker-compose.yml` | Starts the database in Docker, so you do not install Postgres yourself |
| `test_queries.sql` | 4 checks. Each one says what it should return |

## Step by step — Windows laptop, VS Code

### Step 1. Install Docker Desktop
1. Go to https://www.docker.com/products/docker-desktop/ and install it.
2. Open Docker Desktop once and wait until it says it is running.
3. In VS Code, open a terminal (Terminal menu > New Terminal) and type:
   ```
   docker --version
   ```
   You should see a version number. If it says "not found", close VS Code, open it again, and try once more.

### Step 2. Put the files in place
Copy this whole `database` folder onto your laptop, and put the two data files where the script expects them:
- `epiclim_clean.csv` in the `data` folder (two folders up from here: `iomp-project/data/`)
- `hmis-item-rpt-ind-for-2010-11.csv` in the `user/files` folder

Or simpler: put both CSVs in this `database` folder and use `--cases` and `--hmis` in Step 5, for example:
```
python load_data.py --cases epiclim_clean.csv --hmis hmis-item-rpt-ind-for-2010-11.csv
```

### Step 3. Start the database
In the VS Code terminal, in this `database` folder:
```
docker compose up -d
```
Wait about 30 seconds, then check it is healthy:
```
docker ps
```
You should see a container called `epidemic_db` with "(healthy)" next to it. If it is not healthy yet, wait a bit and run `docker ps` again.

The database is called `epidemic_tracker`, the user is `epidemic`, and the password is the one you set in `.env` (setup_native generates a random one — never use `changeme`). To use your own password, make a file called `.env` in this folder with this line in it:
```
POSTGRES_PASSWORD=pick-your-own-password
```

### Step 4. Create the tables
In the same terminal:
```
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < schema.sql
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < seed_forecasts.sql
```
No errors should appear. (`CREATE EXTENSION` and `create_hypertable` lines are supposed to print a few NOTICE lines — that is normal.)

### Step 5. Load the data
First install the two Python pieces the script needs (once only):
```
pip install pandas psycopg2-binary
```
Then set the database address. In PowerShell (the usual VS Code terminal on Windows):
```
$env:DATABASE_URL="postgresql://epidemic:changeme@localhost:5432/epidemic_tracker"
```
Check what it would load first (loads nothing):
```
python load_data.py --dry-run
```
Expected output:
```
cases file:    8,984 rows ready to load
  of which Maharashtra dengue: 378 rows, 10,548 cases
hospitals file: 133,464 rows ready to load (months with a number; empty cells skipped)
```
Then load it for real:
```
python load_data.py
```
Expected output at the end:
```
Loaded into database: cases_weekly 8,984 rows, 796,427 total cases
  Maharashtra dengue rows in database: 378
  hospitals rows in database: 133,464
```

### Step 6. Test it — the 4 checks
```
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < test_queries.sql
```

| Check | What it asks | Expected result |
|---|---|---|
| Q1 | Maharashtra dengue, all years | **378 rows, 10,548 cases** |
| Q2 | Maharashtra dengue, last 52 weeks (weekly rows) | **23 rows, 459 cases** |
| Q3 | Model comparison | **4 rows**: Prophet 2021 MAE 14.1, Prophet 2022 MAE 5.9, XGBoost 2021 MAE 14.6, XGBoost 2022 MAE 17.4 |
| Q4 | Weekly Maharashtra dengue, all of 2021 | **52 rows** (one per Monday), **465 cases** in total |

If a number is different, re-run Step 5 and read its output — the load prints the counts it loaded.

## The 5 tables, in plain words

- **cases_weekly** — the cleaned EpiClim data, 8,984 rows. One row per district, per week, per disease.
- **forecasts** — empty for now. Day 4 fills it with Prophet/XGBoost predictions.
- **model_runs** — 4 rows, the real Day 1 / Day 2 scores, so a reviewer can see Prophet vs XGBoost in the database.
- **hospitals** — HMIS state-level service numbers, 133,464 rows. See the honest limits below.
- **alerts** — empty for now. Day 4 fills it when a forecast crosses its limit.

## Honest limits (say these openly if asked)

1. **The HMIS file has no bed counts and no districts.** It has state-level service numbers (OPD attendance, deliveries, and so on) for 2010-11. So `hospitals` is a baseline of how busy hospitals were — it is NOT a bed count. "Beds needed" in the app is estimated from forecast cases, never pretended to be measured. A real bed-count source is still missing. One more quirk, handled in `load_data.py`: a single cell (Madhya Pradesh, "Stock position of JE vaccines", November 2010) holds the note "Data for this item can not be cumulated" instead of a number, so it is skipped — that is why hospitals loads 133,464 rows, not 133,465. A few stock values in the file are also negative (e.g. -70, -20,153); they are loaded exactly as written, not fixed up.
2. **The EpiClim file has duplicate reports.** 1,096 rows share the same date + state + district + disease (separate outbreak reports from the same week). That is why the table has its own `id` number instead of a unique key, and why loading empties the table first and loads everything again. Re-running `load_data.py` never creates duplicates.
3. **2020 is thin.** Only 151 rows in the whole file are from 2020 (COVID disrupted routine reporting). The models were trained on 2009–2021 anyway, and the error is reported honestly.
4. **TimescaleDB needs Docker or a local install.** On your laptop, Docker Desktop is the easy way (Step 1). Without Docker you would have to install PostgreSQL + TimescaleDB by hand.
5. **This was verified in the sandbox without a live Postgres.** There is no Postgres or Docker in the sandbox, so the loading logic and all 4 test queries were run against SQLite with the same data, and the SQL files were parse-checked. The expected numbers above are the real numbers from the CSVs. Run Step 6 on your laptop to confirm them against the real database.

## Stop the database
When you are done for the day:
```
docker compose stop
```
Your data stays saved. Next time, `docker compose start` brings it back.
