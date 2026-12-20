"""Metadata-only search adapters for OpenAlex, Crossref, and arXiv."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TIMEOUT = 15
MAX_PER_SOURCE = 6
MAX_ABSTRACT_CHARS = 1800
_arxiv_lock = threading.Lock()
_crossref_lock = threading.Lock()
_arxiv_cache = {}
_last_arxiv_request = 0.0
_last_crossref_request = 0.0


def _request(url):
    global _last_arxiv_request, _last_crossref_request
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "export.arxiv.org":
        with _arxiv_lock:
            cached = _arxiv_cache.get(url)
            now = time.monotonic()
            if cached and now - cached[0] < 86_400:
                return cached[1]
            wait = 3.1 - (now - _last_arxiv_request)
            if wait > 0:
                time.sleep(wait)
            _last_arxiv_request = time.monotonic()
            data = _fetch(url)
            cached_at = time.monotonic()
            if len(_arxiv_cache) >= 100:
                _arxiv_cache.pop(next(iter(_arxiv_cache)))
            _arxiv_cache[url] = (cached_at, data)
            return data
    if host == "api.crossref.org":
        with _crossref_lock:
            wait = 1.05 - (time.monotonic() - _last_crossref_request)
            if wait > 0:
                time.sleep(wait)
            _last_crossref_request = time.monotonic()
            data = _fetch(url)
            return data
    return _fetch(url)


def _fetch(url):
    contact = os.environ.get("APP_CONTACT_EMAIL", "").strip()
    user_agent = "Dayboard/1.0 (student article finder)"
    if contact:
        user_agent += f" (mailto:{contact})"
    headers = {
        "User-Agent": user_agent,
        "Accept": "application/json, application/atom+xml",
    }
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def _json(url):
    return json.loads(_request(url).decode("utf-8"))


def _clean(value, limit=MAX_ABSTRACT_CHARS):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def _plain_abstract(value):
    """Strip markup without interpreting metadata as HTML."""
    from html.parser import HTMLParser

    class TextExtractor(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts = []

        def handle_data(self, data):
            self.parts.append(data)

    parser = TextExtractor()
    try:
        parser.feed(value or "")
        return _clean(" ".join(parser.parts))
    except Exception:
        return _clean(value)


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


def citation_for(paper):
    """Build a citation only from metadata returned by the source."""
    title = _clean(paper.get("title", ""), 500)
    authors = paper.get("authors") or []
    authors = [_clean(author, 200) for author in authors if _clean(author, 200)]
    year = str(paper.get("year", "") or "").strip()
    doi = _clean(paper.get("doi", ""), 200)
    missing = []
    if not authors:
        missing.append("author(s)")
    if not year:
        missing.append("publication year")
    if not title:
        missing.append("title")
    if not doi:
        missing.append("DOI")

    parts = []
    if authors:
        parts.append(", ".join(authors))
    if year:
        parts.append(f"({year})")
    if title:
        parts.append(title)
    if doi:
        parts.append("https://doi.org/" + doi)
    elif paper.get("url"):
        parts.append(_clean(paper["url"], 1000))
    return {
        "text": ". ".join(parts),
        "missing": missing,
    }


def _paper(source, title, authors, year, abstract, doi="", url="", work_type=""):
    doi = _clean(doi, 200).removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    safe_url = _clean(url, 1000)
    if not safe_url and doi:
        safe_url = "https://doi.org/" + doi
    authors = authors if isinstance(authors, (list, tuple)) else []
    paper = {
        "source": source,
        "title": _clean(title, 500),
        "authors": [_clean(author, 200) for author in authors if _clean(author, 200)][:20],
        "year": str(year or "")[:4],
        "abstract": _clean(abstract),
        "doi": doi,
        "url": safe_url,
        "type": _clean(work_type, 100),
    }
    paper["citation"] = citation_for(paper)
    return paper


def search_openalex(query, year=""):
    params = {
        "search": query[:300],
        "per-page": str(MAX_PER_SOURCE),
        "select": "id,doi,display_name,publication_year,abstract_inverted_index,primary_location,authorships,type",
    }
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if api_key:
        params["api_key"] = api_key
    email = os.environ.get("APP_CONTACT_EMAIL", "").strip()
    if email:
        params["mailto"] = email
    if year:
        params["filter"] = f"publication_year:{year}"
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    records = _json(url).get("results", [])
    output = []
    for record in records:
        if not isinstance(record, dict):
            continue
        location = record.get("primary_location") or {}
        if not isinstance(location, dict):
            location = {}
        landing = location.get("landing_page_url") or record.get("doi") or record.get("id") or ""
        authorships = record.get("authorships") or []
        names = []
        for entry in authorships:
            if not isinstance(entry, dict):
                continue
            author = entry.get("author")
            name = author.get("display_name", "") if isinstance(author, dict) else ""
            if isinstance(name, str) and name:
                names.append(name)
            if len(names) >= 20:
                break
        paper = _paper(
            "OpenAlex", record.get("display_name", ""), names,
            record.get("publication_year") or "", _abstract_from_index(record.get("abstract_inverted_index")),
            record.get("doi") or "", landing, record.get("type") or "",
        )
        if not year or paper["year"] == year:
            output.append(paper)
    return output


def search_crossref(query, year=""):
    params = {"query.bibliographic": query[:300], "rows": str(MAX_PER_SOURCE)}
    if year:
        params["filter"] = f"from-pub-date:{year}-01-01,until-pub-date:{year}-12-31"
    email = os.environ.get("APP_CONTACT_EMAIL", "").strip()
    if email:
        params["mailto"] = email
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    records = _json(url).get("message", {}).get("items", [])
    output = []
    for record in records:
        if not isinstance(record, dict):
            continue
        raw_title = record.get("title")
        title = raw_title[0] if isinstance(raw_title, list) and raw_title else (
            raw_title if isinstance(raw_title, str) else ""
        )
        authors = record.get("author") or []
        names = [
            " ".join(
                name for name in (person.get("family", ""), person.get("given", ""))
                if isinstance(name, str) and name
            )
            for person in authors
            if isinstance(person, dict)
        ][:20]
        published = (record.get("published-print") or record.get("published-online")
                     or record.get("published") or {}).get("date-parts", [[]])
        pub_year = str(published[0][0]) if published and published[0] else ""
        if year and pub_year != year:
            continue
        doi = record.get("DOI", "")
        url = record.get("URL") or (("https://doi.org/" + doi) if doi else "")
        output.append(_paper(
            "Crossref", title, names, pub_year,
            _plain_abstract(record.get("abstract", "")), doi, url, record.get("type", ""),
        ))
    return output


def _arxiv_query(query, year=""):
    terms = re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]*", query)[:8]
    query_text = " AND ".join("all:" + term for term in terms)
    if year:
        query_text += f" AND submittedDate:[{year}01010000 TO {year}12312359]"
    return query_text


def search_arxiv(query, year=""):
    search = _arxiv_query(query, year)
    if not search:
        return []
    params = {"search_query": search, "start": "0", "max_results": str(MAX_PER_SOURCE)}
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    root = ET.fromstring(_request(url))
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    output = []
    for entry in root.findall("atom:entry", ns):
        title = entry.findtext("atom:title", default="", namespaces=ns)
        abstract = entry.findtext("atom:summary", default="", namespaces=ns)
        link = next((node.get("href", "") for node in entry.findall("atom:link", ns)
                     if node.get("rel") == "alternate"), "")
        published = entry.findtext("atom:published", default="", namespaces=ns)
        pub_year = published[:4]
        if year and pub_year != year:
            continue
        authors = [
            " ".join((author.text or "").split())
            for author in entry.findall("atom:author/atom:name", ns)
            if author.text
        ][:20]
        output.append(_paper("arXiv", title, authors, pub_year, abstract, url=link, work_type="Preprint"))
    return output


def search_all(query, year="", source="all"):
    searches = {
        "OpenAlex": search_openalex,
        "Crossref": search_crossref,
        "arXiv": search_arxiv,
    }
    selected = searches if source == "all" else {source: searches[source]}
    papers, warnings = [], []
    with ThreadPoolExecutor(max_workers=len(selected)) as executor:
        futures = {
            executor.submit(search, query, year): name
            for name, search in selected.items()
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                papers.extend(future.result())
            except (urllib.error.URLError, TimeoutError, ValueError, ET.ParseError, KeyError) as exc:
                warnings.append(f"{name} was unavailable ({type(exc).__name__}).")
            except Exception:
                warnings.append(f"{name} search failed.")

    unique = []
    seen = set()
    for paper in papers:
        key = paper["doi"].casefold() or paper["title"].casefold()
        if key and key not in seen:
            seen.add(key)
            paper["citation"] = citation_for(paper)
            unique.append(paper)
        if len(unique) >= 12:
            break
    return unique, warnings
