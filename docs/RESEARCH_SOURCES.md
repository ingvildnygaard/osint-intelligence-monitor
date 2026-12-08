# Research Sources

The machine-readable catalog is [`config/sources.yaml`](../config/sources.yaml). This
document explains access methods, authentication, rate limits, verification status and
the recommended polling strategy.

**Verified:** 2026-12-06 from this machine (macOS 14.6.1, Apple M2, residential network).
Each URL was fetched with a browser-like User-Agent; feed URLs were additionally parsed
with `feedparser` to confirm they contain entries. HTTP status and entry counts are
recorded below.

Run `python scripts/check_sources.py --live` to re-verify the catalog at any time.

## Summary table

| Category | Sources | Access | Authentication |
|---|---|---|---|
| Scholarly | OpenAlex, Crossref, arXiv, Europe PMC, DOAJ, OpenAIRE, Semantic Scholar | REST / Atom | none or `mailto` (polite pool) |
| EU & multilateral | EC press corner, European Parliament, Council of the EU, EEAS, NATO, UN News, UN press, IAEA, WHO | RSS / HTML | none |
| National government | White House (2 feeds), GOV.UK (2 feeds), Federal Register, CISA | RSS / Atom / REST | none |
| Central banks | ECB press + data, Federal Reserve, Bank of England, BIS press + data | RSS / SDMX | none |
| Economy | IMF Data, World Bank (data + search), OECD (data + news), Eurostat, UN SDG | REST / SDMX | none |
| Think tanks | SIPRI, ECFR, CSIS, Bruegel, Carnegie, ISW, Chatham House*, RAND* | RSS / HTML / Atom | none |
| OSINT & media | Bellingcat, DFRLab, Meduza, Moscow Times, Kyiv Independent, Al Jazeera, BBC, Krebs, The Record, BleepingComputer, SANS ISC | RSS | none |
| Data APIs | GDELT, UNHCR, UN Comtrade, ReliefWeb* | REST | none / appname; Comtrade key optional |

\* documented but disabled in the catalog (see “Disabled or degraded sources”).

## Access methods

### RSS / Atom (polling)

- Use conditional requests: store and send `ETag` and `If-Modified-Since`; skip parsing
  on `304 Not Modified`.
- Respect each source's `poll_interval_minutes` (minimum 15 minutes globally).
- Never fetch the same feed concurrently; use one worker per host.
- On `429`/`503`, honour `Retry-After` and apply exponential backoff with jitter.

Verified feeds and entry counts at verification time:

| Source | Entries | Feed title |
|---|---:|---|
| EC press corner | 10 | Press releases - RSS |
| European Parliament | 20 | Press releases - European Parliament |
| UN News | 30 | UN News - Global perspective Human stories |
| UN press releases | 10 | UN Meetings Coverage and Press Releases |
| IAEA | 150 | Top Stories From the IAEA |
| WHO | 83 | News (English) - World Health Organization |
| US State Department | 10 | Press Releases – US Department of State |
| White House news | 30 | News – The White House |
| White House actions | 30 | Presidential Actions – The White House |
| GOV.UK news | 20 | News and communications |
| GOV.UK FCDO | 20 | Foreign, Commonwealth & Development Office |
| CISA | 30 | All CISA Advisories |
| ECB | 15 | ECB - European Central Bank |
| Federal Reserve | 20 | FRB: Press Release - All Releases |
| Bank of England | 50 | News |
| BIS | 4 | Media releases |
| SIPRI | 10 | RSS |
| ECFR | 25 | European Council on Foreign Relations |
| CSIS | 10 | CSIS |
| Bruegel | 10 | Bruegel |
| Bellingcat | 10 | bellingcat |
| DFRLab | 10 | DFRLab |
| Meduza | 30 | Meduza.io |
| Moscow Times | 50 | Latest Articles |
| Kyiv Independent | 15 | The Kyiv Independent |
| Al Jazeera | 25 | Al Jazeera |
| BBC World | 25 | BBC News |
| Krebs on Security | 10 | Krebs on Security |
| The Record | 5 | The Record |
| BleepingComputer | 15 | BleepingComputer |
| SANS ISC | 10 | SANS Internet Storm Center |

### REST / SDMX APIs

| Source | Endpoint | Notes |
|---|---|---|
| OpenAlex | `https://api.openalex.org` | Add `mailto=`; cursor paging (`cursor=*`) |
| Crossref | `https://api.crossref.org/works` | Add `mailto=`; `rows`, `filter` |
| arXiv | `https://export.arxiv.org/api/query` | Atom; 1 request / 3 s |
| Europe PMC | `.../europepmc/webservices/rest/search` | `format=json` |
| DOAJ | `https://doaj.org/api/search/articles` | `pageSize` |
| OpenAIRE | `https://api.openaire.eu/search/publications` | `format=json` |
| Semantic Scholar | `https://api.semanticscholar.org/graph/v1` | 1 rps unauthenticated |
| Federal Register | `https://www.federalregister.gov/api/v1/documents.json` | 1,000 req/h |
| World Bank | `https://api.worldbank.org/v2` | `format=json` |
| World Bank search | `https://search.worldbank.org/api/v2/news` | returns JSON as `text/plain` |
| IMF | `https://api.imf.org/external/sdmx/2.1/dataflow` | SDMX 2.1 JSON |
| OECD | `https://sdmx.oecd.org/public/rest/v1` | structure: `format=json-structure-2.0.0`; data: `format=jsondata` |
| Eurostat | `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data` | dataset-specific filters |
| ECB | `https://data-api.ecb.europa.eu/service` | SDMX 2.1 |
| BIS | `https://stats.bis.org/api/v1/data` | send SDMX-JSON Accept header |
| UN SDG | `https://unstats.un.org/SDGAPI/v1` | JSON |
| GDELT | `https://api.gdeltproject.org/api/v2/doc/doc` | 15-minute index; `format=json` |
| UNHCR | `https://api.unhcr.org/population/v1` | JSON |
| UN Comtrade | `https://comtradeapi.un.org/public/v1/preview` | preview has no key |

### HTML (no working feed)

Four required institutions no longer expose a usable public RSS endpoint. The catalog
marks them `type: html`; they need an HTML extraction step (headline, date, link) rather
than a feed parser:

| Source | Page | Reason |
|---|---|---|
| Council of the EU | `https://www.consilium.europa.eu/en/press/press-releases/` | `/rss/` and `?format=rss` return 404/HTML |
| EEAS | `https://www.eeas.europa.eu/eeas/press-material_en` | `/eeas/rss_en` and `?format=rss` return 404/HTML |
| NATO | `https://www.nato.int/cps/en/natohq/news.htm` | RSS URLs return 404 |
| OECD newsroom | `https://www.oecd.org/en/about/news.html` | `?format=rss` returns the HTML page |
| Carnegie | `https://carnegieendowment.org/` | feed URLs return HTML |
| ISW | `https://www.understandingwar.org/` | `/feed` and `rss.xml` return 403/HTML |

These pages are good candidates for a headless browser only if static HTML parsing
proves insufficient; prefer static parsing to avoid load.

## Authentication and environment variables

All enabled sources work **without paid keys**. Optional settings:

```dotenv
# Polite-pool identification (OpenAlex, Crossref, user agent)
OSINT_CONTACT_EMAIL=you@example.com
OSINT_HTTP_USER_AGENT=OSINT-Intel-Platform/0.1 (research; contact: you@example.com)

# Optional, only if moving beyond the free tiers
# FRED_API_KEY=          # Federal Reserve economic data
# GOVINFO_API_KEY=       # US Government Publishing Office
# OSINT_COMTRADE_KEY=    # full UN Comtrade API
```

Never commit `.env`. The repository ignores it, and `.env.example` documents the shape.

## Rate-limit policy for the platform

1. Global minimum poll interval: 15 minutes (`defaults.min_poll_interval_minutes`).
2. One in-flight request per host; a per-host token bucket capped at 1 req/s by default.
3. Conditional GETs for feeds; store ETag/Last-Modified in the state store.
4. Exponential backoff (1, 2, 4, 8, 16, 32 s) with jitter on 429/5xx; honour `Retry-After`.
5. Identify the client with a descriptive User-Agent and contact email.
6. Cache raw responses under `data/raw/` and never re-fetch unchanged content.

## Disabled or degraded sources

| Source | Status | Action required |
|---|---|---|
| Chatham House | HTTP 403 to automated clients | Use an allowlisted/browser-like fetcher or leave disabled |
| RAND | Feed valid but zero entries | Re-check later; enable when entries appear |
| ReliefWeb | “Blocked due to bot activity” | Contact `hdx@un.org` for allowlisting or use official bulk data |
| US State Department | HTTP 403 to non-browser clients | Disabled to respect bot protection; use browser-based collection only if site terms allow |

## Known endpoint changes (2026)

- `dataservices.imf.org` no longer resolves; use `api.imf.org/external/sdmx/2.1`.
- OECD SDMX rejects `format=jsondata` on *structure* requests; use
  `format=json-structure-2.0.0` for structure and `format=jsondata` for data.
- Several institutions (EEAS, NATO, Council, OECD) removed or broke public RSS;
  HTML endpoints are documented instead.
- ReliefWeb now blocks some automated networks; the API itself is unchanged.

## Re-verification

```bash
source .venv/bin/activate
python scripts/check_sources.py            # validate catalog structure/URLs
python scripts/check_sources.py --live     # also fetch every enabled source
```
