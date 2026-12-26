# Architecture: AI-Powered Restaurant Recommendation System

Zomato-style recommender. One Python application reads a local restaurant catalog, filters it from the user's preferences, and asks Groq to rank and explain only those rows.

Groq never searches for restaurants. Name, cuisine, rating, and cost always come from the catalog. Groq supplies order, explanations, and an optional summary. The Groq API key is read from a `.env` file in the project root and is never committed.

## 1. What the system does

From the problem statement, the application must:

- Take preferences: a catalog location, a maximum cost in rupees, cuisine, minimum rating, and optional text such as family-friendly or quick service. The model receives up to 15 matches. If fewer than 5 match the minimum rating, lower-rated restaurants are included.
- Use the Hugging Face Zomato Restaurant Recommendation Dataset.
- Combine structured filtering with Groq so the recommendations read as reasoned choices, not a raw table sort.
- Show restaurant name, cuisine, rating, estimated cost, and an AI-generated explanation.

## 2. Shape

The recommendation work stays in Python. Four core modules plus a thin UI. The HTML page is served by `python -m app.main`. The Next.js screen in `web/` calls the same flow through JSON routes on that server.

| Module | Responsibility | Used on |
| --- | --- | --- |
| `catalog` | Load, clean, and query the dataset | Offline build, then every request |
| `preferences` | Validate the form into one object | Every request, before lookup |
| `retrieve` | Filter the catalog, build the prompt, and call Groq | Every request that has matches |
| `rank` | Check Groq's ids and fill display fields from the catalog | Only when Groq returns a ranking |
| UI | Form and result list | Every request |

```mermaid
flowchart LR
  subgraph offline [Offline]
    Dataset[HF dataset] --> Catalog[Catalog]
  end
  subgraph request [Request]
    Form[Preferences] --> Filter
    Catalog --> Filter
    Filter --> Prompt
    Prompt --> Groq
    Groq --> Screen[Results]
  end
```

A live request does not download the dataset. If the filter returns nothing, the request stops before Groq.

## 3. Runtime path

```mermaid
sequenceDiagram
  actor User
  participant UI
  participant Preferences
  participant Retrieve
  participant Catalog
  participant Rank
  participant Groq

  User->>UI: location, maximum cost, cuisine, min rating, notes
  UI->>Preferences: raw form
  Preferences-->>UI: field errors
  Preferences->>Retrieve: Preference
  Retrieve->>Catalog: filter query
  Catalog-->>Retrieve: matching rows
  alt no rows
    Retrieve-->>UI: empty match
    UI-->>User: nothing matched
  else shortlist
    Retrieve->>Groq: structured prompt, key from .env
    Groq-->>Retrieve: ordered ids, explanations, optional summary
    Retrieve->>Rank: shortlist plus Groq reply
    Rank->>Rank: drop ids not in the shortlist
    Rank-->>UI: recommendations filled from the catalog
    UI-->>User: name, cuisine, rating, cost, explanation
  end
```

## 4. Data contracts

These objects are the boundaries between modules. Later phases accept and return these shapes. They do not reach into another module's storage.

### 4.1 Restaurant

Stored in the catalog. One row per restaurant.

| Field | Source | Notes |
| --- | --- | --- |
| `id` | Assigned at ingest | Stable key. The model ranks ids, not free-text names. |
| `name` | Dataset | Shown on the result card. |
| `location` | Dataset | Normalized for matching (trim, consistent case). |
| `cuisine` | Dataset | Stored as a list when the source cell contains several cuisines. |
| `cost` | Dataset | Numeric. This is the estimated cost shown to the user. |
| `budget_band` | Derived | `low`, `medium`, or `high`, from cutoffs saved with the catalog. |
| `rating` | Dataset | Numeric, on the dataset's own scale. |
| `details` | Dataset | Other columns worth citing in an explanation (votes, address, and similar). Omit empty cells. |

Rows with no name or no location are not stored. They cannot be displayed.

### 4.2 Preference

Produced only by `preferences`. Invalid input never becomes this object.

| Field | Required | Values |
| --- | --- | --- |
| `location` | Yes | One catalog location. The form offers those names in a dropdown. Matching is case-insensitive, and the stored value is the catalog spelling. |
| `budget` | No | Maximum cost in rupees, greater than 0 and at most 100000. Empty uses 100000. A restaurant matches when `cost <= budget`. |
| `cuisine` | No | Text, for example Italian or Chinese. Empty matches any cuisine. |
| `min_rating` | No | Number inside the catalog rating scale. Empty uses 0. |
| `notes` | No | Free text, for example family-friendly or quick service. Distance, ambience, dietary, and service choices from the Next.js screen are sent here. |

Location is required. Cuisine, budget, and minimum rating are optional catalog filters. `notes` is not a filter. The catalog has no coordinates, dietary, ambience, or service columns, so those preferences cannot exclude restaurants. The shortlist is always at most 15 restaurants. If fewer than 5 match the requested rating, the rating floor drops by 0.5 at a time until at least 5 match or the floor reaches 0.

### 4.3 Shortlist

Produced by `retrieve`.

| Field | Meaning |
| --- | --- |
| `preference` | The validated preference. |
| `rows` | Catalog restaurants that passed the filter, at most 15, ordered by rating descending. |
| `empty` | True when nothing matched. `rows` is then empty and `rank` is not called. |
| `applied_min_rating` | The rating floor used for the rows. It is lower than `min_rating` when the wider search supplied the rows, or when that wider search still matched nothing. |
| `rating_relaxed` | True when the wider rating search supplied the rows sent to the model. |

### 4.4 Model output

What `rank` asks the model to return. Parsed before it is trusted.

| Field | Meaning |
| --- | --- |
| `ranking` | Ordered list of `{ id, explanation }`. |
| `summary` | Optional paragraph comparing the set. Omitted when the model has nothing useful to add. |

### 4.5 Recommendation

What the UI renders. Built by joining model output to catalog rows.

| Field | Comes from |
| --- | --- |
| Restaurant name | Catalog `name` |
| Cuisine | Catalog `cuisine` |
| Rating | Catalog `rating` |
| Estimated cost | Catalog `cost` |
| AI-generated explanation | Model `explanation` for that id |
| Summary | Model `summary`, shown only when present |

If the model fails, the same card fields are filled from the shortlist ordered by rating, each card gets a catalog-backed note, and the screen says the list was not ranked by the model.

## 5. Module boundaries

### 5.1 `catalog`

- Reads the Hugging Face dataset once.
- Writes a local table (SQLite or Parquet). Pick one and keep the query API the same.
- Exposes `locations() -> list[str]` for the form dropdown.
- Exposes `find(location, cuisine, budget_band, min_rating, limit, *, max_cost=None) -> list[Restaurant]`. The recommendation path passes `max_cost` and keeps rows with `cost <= max_cost`. `budget_band` remains available for catalog queries. Stored rows still have a band.
- Does not know about prompts or the model.

Budget bands are computed at ingest from the cost distribution (for example tertiles of numeric cost). The numeric cutoffs are stored next to the table and reused. They are not hardcoded before the data is seen.

Location and cuisine matching is case-insensitive. A cuisine matches if any cuisine token on the row contains the requested cuisine. Location matches the normalized location field.

### 5.2 `preferences`

- Accepts the raw form. The caller may pass the catalog location list; this module does not import the catalog.
- Returns either a `Preference` or a list of field errors.
- Checks location, maximum cost, cuisine, and minimum rating.
- Does not query the catalog and does not call the model.

### 5.3 `retrieve`

- Calls `catalog.find` with the numeric maximum cost.
- Sends at most 15 rows, ordered by rating descending.
- If fewer than 5 rows match, lowers the rating floor by 0.5 and searches again. Repeats until at least 5 rows match or the floor reaches 0. Uses the wider list only when it contains more rows. Cuisine, location, and maximum cost stay fixed.
- On an empty list, returns `empty` and stops. Groq is not called.
- On a non-empty list, builds the prompt described in section 7 from those rows only and sends it to Groq. The prompt states the maximum cost, the rating floor that was applied, and that the list is the full set.
- Reads the API key from `.env` (`GROQ_API_KEY`). The key is not hardcoded and the file is not committed.

### 5.4 `rank`

- One function, `rank(shortlist, groq_reply) -> list[Recommendation] plus optional summary`.
- Phase 3 already called Groq. This function does not call Groq again and does not read `.env`.
- Parses structured output. Drops any id that is not in the shortlist.
- Fills display fields from the catalog row for that id.
- On timeout, malformed output, or zero surviving ids, returns the shortlist in rating order with catalog-backed notes and a flag that the model did not rank the list.

### 5.5 UI

- Location is a dropdown of catalog locations. Maximum cost is a number. There is no control for how many restaurants to rank.
- Shows field errors from `preferences` without calling `retrieve`.
- Shows an empty-match message that still displays the preferences the user sent, including when a wider rating was searched.
- When the wider rating supplied the list, says so above the cards.
- Shows the summary, then one block per recommendation: name, cuisine, rating, estimated cost, explanation.
- Does not assemble prompts and does not parse model JSON.

The Next.js screen in `web/` is a second view of the same path. It loads catalog locations from `GET /api/locations` and submits preferences to `POST /api/recommend`. Cards still show catalog name, cuisine, rating, cost, and the model explanation. Location, address, and restaurant type may also be shown when the catalog row has them. The photos on those cards are cuisine placeholders. The dataset has no restaurant images.

The Next.js screen keeps the current query, location, and selected filters in session storage, so navigation and a browser refresh restore the same search, including a direct visit to `/recommendations` after a search has started. Budget, cuisine, and rating are labeled as catalog filters. Distance, ambience, dietary, and service are labeled as informational preferences. Footer links open About, Privacy, Terms, and Help.

## 6. Phase plan

Each phase is runnable on its own. A later phase may call the previous phase's public function. It does not reopen that phase's internals.

```mermaid
flowchart TD
  P1[Phase 1 Catalog] --> P2[Phase 2 Preferences]
  P1 --> P3[Phase 3 Filter and prompt]
  P2 --> P3
  P3 --> P4[Phase 4 Ranker]
  P4 --> P5[Phase 5 Results]
  P4 --> P6[Phase 6 Failures]
  P5 --> P6
```

Phase 2 can be built in parallel with the later part of phase 1. Phase 3 needs both.

### Phase 1 — Catalog

**Problem statement:** 2.1 Data ingestion.

**Goal.** A local restaurant table that can answer "restaurants in this city, this cuisine, this budget band, at or above this rating."

**Build**

1. Load the Zomato Restaurant Recommendation Dataset from Hugging Face.
2. Inspect the real columns. Map them onto `Restaurant`. Keep extra columns that help an explanation (votes, address, online-order or book-table flags, and similar) inside `details`.
3. Drop rows missing name or location.
4. Coerce cost and rating to numbers. Drop rows where rating or cost cannot be parsed, and count how many were dropped.
5. Normalize location and cuisine text. Split multi-cuisine cells into a list.
6. Compute low, medium, and high cutoffs from the cost distribution. Assign `budget_band`. Write the cutoffs beside the table.
7. Assign a stable `id` per stored row.
8. Save the local table. Later runs read that file unless a rebuild is requested.

**Public result.** `catalog.find(...)` returns `Restaurant` rows.

**Done when.** A query for a known city returns rows that each have name, location, cuisine, numeric cost, budget band, and numeric rating, and a second run does not download the dataset again.

**Leave for later.** Prompts, the model, and the screen.

### Phase 2 — Preferences

**Problem statement:** 2.2 User input.

**Goal.** One validated preference object, or field errors. Nothing else runs.

**Build**

1. Inputs: location, maximum cost, cuisine, minimum rating, and additional preferences.
2. Location is required. When the catalog location list is supplied, the value must be one of those names. Do not hardcode only Delhi and Bangalore. Cuisine is optional. Empty cuisine matches any cuisine.
3. Maximum cost is optional. When present, it is a number greater than 0 and at most 100000. Empty uses 100000. It is not a low, medium, or high band.
4. Minimum rating is optional. When present, it must be a number on the scale observed in phase 1. Empty uses 0. Reject values outside that scale.
5. Additional preferences stay a single optional string (`notes`). They are passed through to the prompt in phase 3. They do not filter rows. Distance, ambience, dietary, and service stay in `notes` because the catalog has no columns for them. The number of restaurants sent to the model is fixed at 15.
6. The form can exist as a plain function plus a temporary input in this phase. The finished screen is phase 5.

**Public result.** `preferences.parse(raw) -> Preference | errors`.

**Done when.** A valid submission returns a `Preference`, an empty location or a provided cost that is not a positive number returns errors, empty cuisine, budget, and rating are accepted, and no catalog or model code is imported by this module.

**Leave for later.** Filtering and ranking.

### Phase 3 — Filter and prompt

**Problem statement:** 2.3 Integration layer.

**Goal.** Either an empty match, or a shortlist sent to Groq. Groq is the only model, and it is called in this phase.

**Build**

1. Accept a `Preference`.
2. Call `catalog.find` with location, cuisine, maximum cost, `min_rating`, and a cap of 15.
3. If fewer than 5 rows match, call `find` again with the rating lowered by 0.5. Repeat until at least 5 rows match or the floor reaches 0. Keep a wider list only when it is longer.
4. If there are still no rows, return `empty`. Do not build a prompt and do not call Groq.
5. If there are rows, order by rating descending and keep at most 15.
6. Build the prompt in section 7 from the preference and those rows only.
7. Load `GROQ_API_KEY` from the project `.env` file and send the prompt to Groq.
8. Return the shortlist together with Groq's reply. Phase 4 checks that reply. It does not call Groq again.

**Filter rules**

| Preference field | Rule |
| --- | --- |
| Location | Case-insensitive match on normalized location. The form lists catalog locations. |
| Cuisine | Optional. Empty matches any cuisine. Otherwise a case-insensitive match on any cuisine token. |
| Maximum cost | Optional. Empty uses 100000. Otherwise `cost <= budget`. |
| Minimum rating | Optional. Empty uses 0. Otherwise `rating >= min_rating`. If that returns fewer than 5 rows, the floor drops by 0.5 until at least 5 match or the floor is 0. |
| Restaurant count | At most 15 rows are kept and sent to the model. |
| Notes | Not applied here. Distance, ambience, dietary, and service stay notes. |

Do not relax location, cuisine, or maximum cost. A wrong cuisine should look like "nothing matched," not like a silent switch to other cuisines. Rating widens only when fewer than 5 restaurants matched.

**Public result.** `retrieve.prepare(preference) -> Shortlist`. When the shortlist is not empty, it also includes the prompt and Groq's reply.

**Done when.** One preference that should hit calls Groq with a prompt whose restaurant ids all exist in that filter, and one preference that should miss returns empty without a prompt and without a Groq call. The key is read from `.env` only.

### Phase 4 — Recommendation engine

**Problem statement:** 2.4 Recommendation engine.

**Goal.** Rank the shortlist, explain each pick, and optionally summarize the set. Every displayed restaurant is a shortlist row.

**Build**

1. Take the Groq reply produced in phase 3. Do not send another request.
2. Require the output shape in section 4.4. Reject prose that is not that structure.
3. Walk `ranking` in order. Keep an id only when it is in the shortlist and has not already been kept.
4. For each kept id, copy name, cuisine, rating, and cost from the catalog row. Attach the model's explanation.
5. Attach `summary` when it is a non-empty string.
6. If the call fails or no ids survive, use the phase 6 fallback. Until phase 6 is built, surface the failure instead of inventing rows.

**Public result.** `rank.rank(shortlist) -> recommendations`.

**Done when.** A known non-empty shortlist yields an ordered list, every id is from that shortlist, each item has an explanation, and display fields match the catalog row rather than the model's wording of those fields.

**Leave for later.** Visual layout. A printed list is enough to prove this phase.

### Phase 5 — Results

**Problem statement:** 2.5 Output display.

**Goal.** A person can submit preferences and read recommendations without seeing JSON or the prompt.

**Build**

1. Form fields for location (dropdown), maximum cost, cuisine, minimum rating, and additional preferences.
2. On submit, call `preferences.parse`. Show field errors on the form.
3. Call `retrieve.prepare`. If empty, say that nothing matched and show the preferences so they can be edited.
4. Otherwise call `rank.rank` and render:
   - the optional summary once, above the list
   - for each recommendation: restaurant name, cuisine, rating, estimated cost, AI-generated explanation
5. Keep catalog facts and the explanation visually distinct so a reader can see which sentences came from the model.

**Done when.** The path form → errors, form → empty match, and form → ranked cards all work on real catalog data.

**Leave for later.** Accounts, maps, booking, and photos. They are not in the problem statement.

### Phase 6 — Failure behavior

**Problem statement.** This phase protects 2.4 and 2.5. The screen must stay useful when the model is unavailable, and it must stay truthful to the dataset.

**Goal.** A model timeout, a bad payload, or a list of invented ids still produces either catalog-backed cards or an explicit error. It never produces a restaurant the filter did not return.

**Build**

1. Timeout and transport errors: show the shortlist ordered by rating. Title the list so it is clear the model did not rank it. Fill each card with a catalog-backed note that uses only stored restaurant facts.
2. Unparseable output: same fallback.
3. Parseable output whose ids are all unknown or duplicated away: same fallback.
4. Partial output: show the valid ranked rows first. Do not backfill the rest with invented places. Leaving the list shorter than the shortlist is correct.
5. Catalog rebuild check: if a required source column disappears, ingest fails with a missing-field error instead of writing a table of blanks.

**Done when.** With the model disconnected, a matching preference still shows name, cuisine, rating, estimated cost, and a catalog note from the stored row, and a preference with no matches still shows the empty state from phase 5.

## 7. Prompt contract

The prompt is what phase 3 sends to Groq. The wording lives in `source/phase3/prompt.txt`. It has four parts.

1. **Role.** Rank only the restaurants in the list. Do not add restaurants, change their ratings, or change their prices.
2. **Preference.** Location, maximum cost, cuisine, the rating floor that was actually applied, and notes when present. Say how many restaurants are in the list and that this is the full set, at most 15. If fewer than 5 matched the requested rating, say the original floor and the applied floor. Tell the model that notes are soft preferences (family-friendly, quick service, and similar), that cost must be at most the maximum, and that the list is already filtered on the structured fields.
3. **Restaurants.** One block per shortlist row: `id`, name, location, cuisine, cost, rating, and non-empty `details`. Ids are the only identifiers the model may return.
4. **Output.** JSON with `ranking` (`id`, `explanation`) and optional `summary`. Explanations must say why that row fits the preference, using only facts in the block. The summary, when present, compares the top choices in a few sentences.

Temperature stays low. Ranking should be stable across two calls with the same shortlist.

## 8. Decisions that stay fixed

| Decision | Why |
| --- | --- |
| Filter before the model | The dataset, not the model, decides which restaurants exist and which match location, budget, cuisine, and rating. |
| Model returns ids only | Display fields cannot drift away from the catalog. |
| Empty filter skips the model | An empty prompt invites invented restaurants. |
| Notes are not filters | "Family-friendly" and "quick service" are not columns the statement says to filter on. They belong in the explanation. Distance, ambience, dietary, and service are the same kind of note. |
| Optional catalog filters | Location stays required. Cuisine, budget, and rating may be omitted. |
| Numeric maximum cost | The form asks for a price, not a low, medium, or high band. Bands stay on the stored catalog row. |
| Fixed shortlist size | The model receives at most 15 restaurants. The form does not ask for a count. |
| Thin results include a lower rating | Location, cuisine, and maximum cost never widen. If fewer than 5 restaurants match the requested rating, the rating floor drops by 0.5 until at least 5 match or the floor reaches 0. |
| Groq in phase 3 only | The recommendation call is one Groq request, made while building the shortlist. `GROQ_API_KEY` is loaded from `.env`. |
| Local catalog | A recommendation must not depend on re-downloading Hugging Face. |

## 9. Suggested layout

```text
app/                 # catalog, preferences, API, servers
source/phase3/       # filter, prompt, Groq call
source/phase4/       # rank and catalog fallback
web/                 # Next.js screens
data/                # generated catalog, gitignored
docs/                # architecture, problem statement, design, readiness
scripts/             # catalog init
tests/               # Python tests
.streamlit/          # Streamlit config and secrets example
streamlit_main.py    # Streamlit Cloud main file and JSON routes
streamlit_app.py     # Streamlit status and recommendation page
.env                 # GROQ_API_KEY, gitignored
```

Build in the phase order in section 6. After phase 1, `catalog.find` is enough to test. After phase 3, tests can assert on ids inside the prompt. After phase 4, tests can assert that an unknown id is dropped. The UI in phase 5 is the first time those calls need to be on one screen.

## 10. Acceptance against the statement

| Statement | Satisfied when |
| --- | --- |
| 2.1 Data ingestion | Local catalog with name, location, cuisine, cost, rating, and other kept details. |
| 2.2 User input | Form captures location, budget, cuisine, minimum rating, and additional preferences. |
| 2.3 Integration layer | Filter output is the only data inside the prompt. |
| 2.4 Recommendation engine | The model orders that list, explains each row, and may summarize. |
| 2.5 Output display | Each card shows name, cuisine, rating, estimated cost, and the explanation. |
| Objective | A user submits preferences and reads a short, explained list drawn from the real dataset. |

## 11. Deployment

The hosted split is fixed. Vercel serves the Next.js screens. Streamlit serves the Python recommendation service. The browser talks only to Vercel. Groq is called only from Streamlit.

```mermaid
flowchart LR
  User[Browser] --> Vercel[Vercel Next.js]
  Vercel -->|"/backend rewrite"| Streamlit[Streamlit Python]
  Streamlit --> Catalog[(restaurants.db)]
  Streamlit --> Groq
```

| Host | What it runs | What it does not run |
| --- | --- | --- |
| Vercel | `web/`: search, filters, recommendations, and the footer pages | Catalog queries, ranking, or Groq |
| Streamlit | `catalog`, `preferences`, `retrieve`, `rank`, and the JSON routes | The Next.js screens |

Local development stays on this machine: `python -m app.serve` for the API and `npm run dev` in `web/` for the screens. Those processes are not the hosted deployment.

### 11.1 Vercel

The Vercel project root is `web/`. The production build is `npm run build`, then the standalone Next.js server.

`BACKEND_URL` is the Streamlit app origin, with no trailing slash. Next.js writes the `/backend/:path*` rewrite from that variable at build time, so the value must be set in the Vercel project before the build. A later change of the Streamlit URL needs a new Vercel build.

The screens keep calling `/backend/api/locations` and `/backend/api/recommend`. They do not call the Streamlit host directly and they do not receive `GROQ_API_KEY`.

### 11.2 Streamlit

Streamlit Community Cloud starts `streamlit_main.py` from the repository root on branch `master`. The Community Cloud app settings are repository `luvyamalik/zomato-ai`, main file `streamlit_main.py`, and Python 3.13. That process serves the Streamlit status page and the same recommendation path as the local Python server. It must answer the routes the Vercel rewrite already uses:

| Route | Use |
| --- | --- |
| `GET /api/locations` | Catalog location names for the search screen |
| `POST /api/recommend` | Filtered shortlist, Groq ranking when it succeeds, catalog fallback when it does not |
| `GET /health` | Process is up and the catalog can be read |

`GROQ_API_KEY` and `GROQ_MODEL` are Streamlit secrets. They are not Vercel environment variables and they are not committed. On startup the Streamlit process copies those secrets into the process environment when the variables are empty. Locally, the same names still come from the process environment first and from `.env` only as a fallback. A local Streamlit run can also read `.streamlit/secrets.toml`, which stays gitignored.

The catalog database is not part of the git checkout. Streamlit initializes it on that host after the process is up. If the first build fails, the process stays up and `/health` returns 503 so Community Cloud can show the failure. A valid catalog is 9,492 restaurants across 92 locations, including Banashankari, BTM, Indiranagar, Koramangala 5th Block, and Whitefield. The first start needs network access to the pinned Hugging Face dataset. Community Cloud storage is ephemeral, so a reboot rebuilds the catalog. Later starts in the same container reuse the built database.

JSON responses include `Access-Control-Allow-Origin: *`. `POST /api/recommend` does not require a Streamlit XSRF token, matching Community Cloud's forced `enableXsrfProtection = false`.

### 11.3 What stays the same after hosting

- Location is required. Cuisine, budget, and rating stay optional catalog filters. Distance, ambience, dietary, and service stay notes.
- Groq ranks only the filtered shortlist. Cards still use catalog name, cuisine, rating, cost, and location.
- A missing key, timeout, or bad Groq reply still returns the shortlist in rating order with catalog notes.
- The Groq key never appears in the browser, in Vercel, or in logs.
