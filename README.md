# Research AI

A standalone, mobile-friendly scholarly claim-checking web app. It searches OpenAlex, arXiv, and Crossref, then asks Google Gemini to assess available abstracts. Groq organizes candidate quotations and is the assessment fallback. An optional Cloudflare Workers AI stage can format the result.

The app does not import or depend on Sturch. It independently calls the three scholarly APIs and uses the same provider APIs for the AI pipeline.

## Run locally

Requires Python 3.10+ and has no third-party Python dependencies.

```bash
cp .env.example .env
```

Set `GEMINI_API_KEY` and `GROQ_API_KEY` in your shell environment before starting the server. Do not commit keys or place them in frontend code.

```bash
export GEMINI_API_KEY="your-key"
export GROQ_API_KEY="your-key"
python app.py
```

Open `http://localhost:8000`. The app reads `PORT` automatically, which is useful when deploying to Render. `OPENALEX_API_KEY` and `APP_CONTACT_EMAIL` are optional. Cloudflare’s `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` are optional.

## Deploy on Render

Create a **Web Service** from this repository, select **Python**, set the build command to `python -m py_compile app.py sources.py providers.py backup.py`, and the start command to `python app.py`. In the service’s Environment settings add the required Gemini and Groq keys, plus optional Cloudflare credentials. Keep all keys server-side.

## Pipeline and safeguards

1. The backend searches OpenAlex, arXiv, and Crossref in parallel and keeps results with an abstract.
2. Groq selects candidate excerpts. Gemini assesses the claim against the retrieved abstracts; if Gemini fails, Groq is tried as the assessor.
3. `backup.py` accepts a quote only when it is an exact substring of the abstract sent to the model. Verdicts are downgraded if evidence is missing or its support/contradiction labels do not match.
4. If Cloudflare is configured, its output is accepted only if it preserves the verified verdict and every verified quote.
5. Citations, titles, and links are built from source API metadata, not model output.

The system does not prove that a paper is correct or that a verdict is objectively true. Abstracts can be incomplete, biased, outdated, or unrelated to the precise claim. Users should open sources and evaluate their methods and context.

When checking a claim, the claim and retrieved abstracts are sent to the configured AI providers. Review source API terms, provider terms, and privacy policies before public deployment. Do not submit personal or confidential information.

## Tests

```bash
python -m unittest discover -s tests -v
```
