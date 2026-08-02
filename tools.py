import os
import time

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain.tools import tool
from requests.adapters import HTTPAdapter
from rich import print
from tavily import TavilyClient
from urllib3.util.retry import Retry

load_dotenv()

tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _requests_session_with_retries() -> requests.Session:
    """A requests session that automatically retries on connection drops
    and common transient server errors (429/500/502/503/504)."""
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=1,  # 1s, 2s, 4s between retries
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _tavily_search_with_retry(query: str, max_results: int = 5, retries: int = 3, backoff: float = 1.5):
    """Tavily's client can raise a raw connection error (RemoteDisconnected)
    on transient network hiccups. Retry a few times before giving up."""
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            return tavily.search(query=query, max_results=max_results)
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(backoff * attempt)
    raise last_err


@tool
def web_search(query: str) -> str:
    """Search the web for recent and reliable information on a topic. returns titles , URLs and Snippets."""
    try:
        results = _tavily_search_with_retry(query, max_results=5)
    except Exception as e:
        return f"Web search failed after retries: {str(e)}"

    out = []
    for r in results.get("results", []):
        out.append(
            f"Title: {r['title']}\nURL: {r['url']}\nSnippet: {r['content'][:300]}\n"
        )

    if not out:
        return "No search results found."

    return "\n----\n".join(out)


@tool
def scrape_url(url: str) -> str:
    """Scrape and return clean text content from a given URL for deeper reading."""
    try:
        session = _requests_session_with_retries()
        resp = session.get(url, timeout=8, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        return soup.get_text(separator=" ", strip=True)[:3000]
    except Exception as e:
        return f"Could not scrape URL: {str(e)}"