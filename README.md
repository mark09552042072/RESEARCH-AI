# Dayboard

Dayboard is a mobile-first student day planner with an AI-free Article Finder. It brings assignments, study sessions, exams, a weekly class timetable, and scholarly-source discovery into one calm workspace.

**Dayboard finds and organizes sources; students read them and write their own work.** It does not generate answers, summaries, or citations from an AI model. Citation text is assembled only from metadata returned by the source, with missing details clearly flagged.

## Run locally

Requires Python 3.10+ and a modern browser. The server and app use only Python and browser APIs; no package installation or API key is required.

```bash
python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The server binds to localhost by default. `PORT` can change the port; `HOST` can change the bind address. Only expose the server on a trusted network.

Optional server environment variables:

- `APP_CONTACT_EMAIL` — contact address sent in the API User-Agent and Crossref `mailto` parameter. This helps identify requests and use Crossref’s polite pool.
- `OPENALEX_API_KEY` — optional server-side OpenAlex key. Never put API keys in browser code or commit them.

The server reads environment variables from its process; it does not load `.env` files.

## Features

- Today dashboard with upcoming assignments, class schedule, and completed-today count.
- Add, edit, complete, and delete assignments, study sessions, and exams.
- Weekly timetable for classes and study blocks.
- Search OpenAlex, Crossref, and arXiv by keywords, with publication-year and source filters.
- Article records show available title, authors, year, type, abstract/excerpt, DOI, and a link to the original record.
- Copy citations assembled from returned metadata; incomplete citations list the missing details rather than inventing them.
- Save an article to an assignment or keep it in the reading list.
- Responsive layout, keyboard focus styles, and reduced-motion support.

## Data and privacy

Assignments, notes, timetable entries, and saved articles are stored in this browser’s local storage; they are not sent to Dayboard’s server. Clearing browser storage or site data can erase them. Use a device you trust and avoid entering sensitive personal information.

Article searches are sent from the server to the source API or APIs selected in the form. Search terms are therefore shared with those services. The server does not retain planner data or search history. It applies a small per-client search limit; arXiv search responses are cached in server memory for up to 24 hours to follow its API guidance.

## Source APIs and caveats

- [OpenAlex API documentation](https://openalex.org/rest-api) and [authentication/rate limits](https://help.openalex.org/api/authentication/). Keyless requests have a shared network budget; an optional key belongs in the server environment. OpenAlex recommends attribution when using its data.
- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) and [metadata license information](https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-metadata-license-information/). Dayboard identifies requests and optionally supplies `APP_CONTACT_EMAIL`. Some abstracts may be subject to copyright even where bibliographic metadata is reusable.
- [arXiv API User’s Manual](https://info.arxiv.org/help/api/user-manual.html) and [API Terms of Use](https://info.arxiv.org/help/api/tou.html). The API has strict request-rate limits; Dayboard serializes arXiv requests and caches results. Original records remain the authoritative source.

These catalogs may return incomplete, inaccurate, duplicated, or irrelevant metadata. Abstract availability varies, and a missing abstract is not generated. Filters are limited to what each source supports. Dayboard is a discovery and organization tool, not a guarantee of peer review, quality, availability, or correctness. Verify every source and citation at its original record, and follow the source’s current terms and the copyright/license terms for article content.

## Tests and checks

```bash
python -m unittest discover -s tests -v
node --test tests/test_planner.js
python -m py_compile app.py sources.py
```

All API tests use mocks; tests do not make real catalog requests.
