"""Search OpenAlex, arXiv, and Crossref for papers with available abstracts."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TIMEOUT = 18
MAX_ABSTRACT_CHARS = 1800
MAX_PER_SOURCE = 4
USER_AGENT = "ResearchAI/1.0 (scholarly claim-check demo)"


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean_markup(value):
    parser = _TextExtractor()
    parser.feed(value or "")
    return " ".join(" ".join(parser.parts).split())


def _request(url):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, application/atom+xml"}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def _json(url):
    return json.loads(_request(url).decode("utf-8"))


def _abstract_from_index(index):
    if not isinstance(index, dict):
        return ""
    positions = {}
    highest = -1
    for word, offsets in index.items():
        if not isinstance(offsets, list):
            continue
        for offset in offsets:
            if isinstance(offset, int) and 0 <= offset < 10000:
                positions[offset] = word
                highest = max(highest, offset)
    if highest < 0:
        return ""
    return " ".join(positions.get(i, "") for i in range(highest + 1)).strip()


def _citation(title, year, venue, doi, authors=""):
    citation = authors.strip() or title.strip() or "Untitled work"
    if year:
        citation += f" ({year})"
    elif authors:
        citation += " (n.d.)"
    if authors:
        citation += f". {title.strip() or 'Untitled work'}"
    if venue:
        citation += f". {venue}"
    if doi:
        citation += f". https://doi.org/{doi}"
    elif citation and not citation.endswith("."):
        citation += "."
    return citation


def _paper(source, title, abstract, url, year="", venue="", doi="", authors=""):
    abstract = " ".join((abstract or "").split())[:MAX_ABSTRACT_CHARS]
    title = " ".join((title or "Untitled work").split())[:500]
    authors = " ".join((authors or "").split())[:1000]
    doi = (doi or "").strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    if not url and doi:
        url = "https://doi.org/" + doi
    return {
        "source": source,
        "title": title,
        "text": abstract,
        "url": url or "",
        "doi": doi,
        "authors": authors,
        "citation": _citation(title, year, venue, doi, authors),
    }


def paper_from_user_text(text, title="", authors="", year="", doi=""):
    """Create server-owned citation metadata around text supplied by the user."""
    doi = (doi or "").strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    title = " ".join((title or "User-provided paper").split())[:500]
    authors = " ".join((authors or "").split())[:500]
    year = str(year).strip()[:4] if year else ""
    citation = _citation(title, year, "", doi, authors)
    return {
        "id": "S1",
        "source": "Provided text",
        "title": title,
        "text": " ".join(text.split())[:55_000],
        "url": "https://doi.org/" + doi if doi else "",
        "doi": doi,
        "authors": authors,
        "citation": citation or title,
    }


def search_openalex(query):
    params = {"search": query[:500], "per-page": str(MAX_PER_SOURCE)}
    params["select"] = "id,doi,display_name,publication_year,abstract_inverted_index,primary_location,authorships"
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if api_key:
        params["api_key"] = api_key
    email = os.environ.get("APP_CONTACT_EMAIL", "").strip()
    if email:
        params["mailto"] = email
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    records = _json(url).get("results", [])
    output = []
    for record in records:
        location = record.get("primary_location") or {}
        landing = location.get("landing_page_url") or record.get("doi") or record.get("id") or ""
        venue = ((location.get("source") or {}).get("display_name")) or ""
        author_names = [
            (authorship.get("author") or {}).get("display_name", "")
            for authorship in record.get("authorships", [])
            if (authorship.get("author") or {}).get("display_name")
        ][:20]
        authors = ", ".join(author_names)
        output.append(_paper(
            "OpenAlex", record.get("display_name", ""),
            _abstract_from_index(record.get("abstract_inverted_index")),
            landing, record.get("publication_year") or "", venue, record.get("doi") or "", authors,
        ))
    return output


def _arxiv_query(query):
    terms = [term for term in query.split() if any(char.isalnum() for char in term)][:8]
    return " AND ".join("all:" + term for term in terms)


def search_arxiv(query):
    search = _arxiv_query(query)
    if not search:
        return []
    params = {"search_query": search, "start": "0", "max_results": str(MAX_PER_SOURCE)}
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    root = ET.fromstring(_request(url))
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    output = []
    for entry in root.findall("atom:entry", ns):
        title = " ".join((entry.findtext("atom:title", default="", namespaces=ns)).split())
        abstract = " ".join((entry.findtext("atom:summary", default="", namespaces=ns)).split())
        link = next((node.get("href", "") for node in entry.findall("atom:link", ns)
                     if node.get("rel") == "alternate"), "")
        published = entry.findtext("atom:published", default="", namespaces=ns)
        year = published[:4]
        author_names = [
            " ".join((author.text or "").split())
            for author in entry.findall("atom:author/atom:name", ns)
            if author.text
        ][:20]
        authors = ", ".join(author_names)
        output.append(_paper("arXiv", title, abstract, link, year, authors=authors))
    return output


def search_crossref(query):
    params = {"query.bibliographic": query[:500], "rows": str(MAX_PER_SOURCE)}
    email = os.environ.get("APP_CONTACT_EMAIL", "").strip()
    if email:
        params["mailto"] = email
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    records = _json(url).get("message", {}).get("items", [])
    output = []
    for record in records:
        title = (record.get("title") or [""])[0]
        abstract = clean_markup(record.get("abstract", ""))
        doi = record.get("DOI", "")
        link = record.get("URL") or (("https://doi.org/" + doi) if doi else "")
        year_parts = (record.get("published-print") or record.get("published-online") or {}).get("date-parts", [[]])
        year = year_parts[0][0] if year_parts and year_parts[0] else ""
        venue = (record.get("container-title") or [""])[0]
        author_names = [
            " ".join(filter(None, (person.get("family", ""), person.get("given", ""))))
            for person in record.get("author", [])
        ][:20]
        authors = ", ".join(author_names)
        output.append(_paper("Crossref", title, abstract, link, year, venue, doi, authors))
    return output


def search_all(query):
    providers = {
        "OpenAlex": search_openalex,
        "arXiv": search_arxiv,
        "Crossref": search_crossref,
    }
    papers, warnings = [], []
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(search, query): name for name, search in providers.items()}
        for future in as_completed(futures):
            name = futures[future]
            try:
                papers.extend(future.result())
            except (urllib.error.URLError, TimeoutError, ValueError, ET.ParseError, KeyError) as exc:
                warnings.append(f"{name} search was unavailable ({type(exc).__name__}).")
            except Exception:
                warnings.append(f"{name} search failed.")

    unique = []
    seen = set()
    for paper in papers:
        if not paper["text"]:
            continue
        key = paper["doi"].lower() or paper["title"].casefold()
        if key in seen:
            continue
        seen.add(key)
        paper["id"] = f"S{len(unique) + 1}"
        unique.append(paper)
        if len(unique) >= 10:
            break
    return unique, warnings
