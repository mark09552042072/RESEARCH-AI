# Research AI

A standalone, mobile-friendly, source-grounded research chatbot. Ask a question to search OpenAlex, arXiv, and Crossref, or provide paper text and request a summary, citation, or specific details. Google Gemini composes the response, Groq selects candidate quotations and provides fallback generation, and an optional Cloudflare Workers AI stage is configured for the original claim-check flow.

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

## Chat workflow

1. Without supplied text, the backend searches OpenAlex, arXiv, and Crossref in parallel. With supplied text, it uses that text as the source.
2. The browser displays live pipeline stages such as searching, extracting text, selecting quotes, preparing an answer, and verifying quotations.
3. Groq selects candidate quotations. Gemini determines whether the user wants an answer, summary, extraction, or citation, and composes the requested response. Groq can be used if Gemini fails.
4. `backup.py` accepts displayed quotations only when they are exact substrings of the source text sent to the models. If no quotation can be verified, the assistant does not present the generated prose as a grounded answer.
5. References are assembled from source metadata. For user-provided papers, add title, author, year, and DOI when available; the app does not invent missing bibliographic details.

The paper input accepts pasted text and `.txt`/`.md` files. PDF text extraction is not supported yet; copy the relevant text into the paper field.

The system does not prove that a paper is correct or that an answer is objectively true. Abstracts can be incomplete, biased, outdated, or unrelated to the precise question. Generated explanations may still misinterpret a source; users should read the verified quotations in context and open the original papers.

When checking a claim, the claim and retrieved abstracts are sent to the configured AI providers. Review source API terms, provider terms, and privacy policies before public deployment. Do not submit personal or confidential information.

## Tests

```bash
python -m unittest discover -s tests -v
```
