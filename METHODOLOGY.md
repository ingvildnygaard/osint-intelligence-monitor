# Methodology

This document explains how items are collected, interpreted, scored and turned into a
brief. It is written so that a reader can audit or reproduce the reasoning without
trusting the tool.

## Principles

1. **Evidence first.** Every narrative statement must trace back to stored items and their
   original URLs.
2. **Separate fact from judgement.** Facts are attributed ("reported by …"); analytical
   judgements are labelled and carry confidence.
3. **State uncertainty.** Missing sources, thin corroboration and failed inference are
   recorded as gaps, not smoothed over.
4. **Deterministic where possible.** The default pipeline works without AI. Models are an
   add-on, not an authority.
5. **No fabrication.** If a model is unavailable or returns invalid output, the field is
   marked failed/skipped. The platform never substitutes invented text.

## 1. Collection

Sources are polled according to their type:

- **RSS/Atom** — parsed with `feedparser`; title, link, publication time, author and
  summary are extracted.
- **HTML listings** — bounded parsing of a source's news/analysis listing; item pages are
  not crawled recursively.
- **Academic APIs** — OpenAlex, Crossref and arXiv queried per topic with a 30-day default
  window and a limit per source.

Each source has a timeout, retry budget and per-host pacing. Collection runs in a bounded
thread pool (default 6 workers). A source failure is recorded but never aborts the run.

The catalog distinguishes **article sources** from **reference-data endpoints** (SDMX and
indicator APIs). The latter are registered for provenance but are not turned into news
items. See [DATA_SOURCES.md](DATA_SOURCES.md).

## 2. Normalisation

- **Canonical URL** — scheme/host lowercased, default ports removed, tracking parameters
  (`utm_*`, `fbclid`, …) stripped, fragments removed.
- **Deduplication** — stable id from canonical URL/title/date plus a content hash. Repeated
  collection does not create duplicates.
- **Text cleaning** — HTML removed with BeautifulSoup/lxml; scripts/styles/iframes dropped;
  control characters and whitespace collapsed; content length bounded.
- **Date validation** — timestamps more than **seven days in the future** are rejected as
  implausible. This was added after Crossref metadata produced years 2116, 2117, 2121 and
  2200, which distorted trends. Rejected items keep a null publication date and fall back
  to fetch time for ordering.
- **Topics** — weighted keyword rules from `config/topics.yaml`; the best three matches are
  stored. The primary topic becomes the article category.
- **Geography** — a curated country/region dictionary identifies countries in title,
  summary and content; the most frequent becomes the primary country.
- **Relevance** — `0.25 + 0.15 × matched_topics`, plus `0.1` when a country is identified,
  capped at `1.0`. Items with no topic match are `unclassified` with relevance `0.0`.

## 3. Classification and entities

### Topic classification

The default is a transparent keyword/weight classifier over the title, summary and first
2,500 characters of content. There is no hidden model and no external call. The output
includes the primary topic, up to two secondary topics, countries, a relevance score and a
rationale string that states the method.

Optional AI classification is only accepted if it returns a topic id present in the
configured taxonomy. Otherwise the rule-based result is kept and the attempt is marked
`failed`.

### Entity extraction

The deterministic extractor uses:

- a country/region dictionary;
- curated organisation names (NATO, UN, IMF, …);
- organisation suffix patterns (Ministry, Commission, Agency, …);
- acronym patterns and person-name patterns, filtered by stopwords.

Entities are stored in `article_entities` with a type (`person`, `organisation`,
`country`, `location`, `event`, `other`). Optional AI extraction is schema-validated and
stored as an analysis; it does not overwrite the rule-based baseline.

## 4. Event detection and clustering

Items are grouped greedily in time order. Two items can join the same cluster only when:

- they belong to the same family (news vs academic); and
- every pair is within a **96-hour** window; and
- the weighted similarity is at least **0.28**.

Similarity is:

```text
0.65 × title-token Jaccard
+ 0.25 × entity Jaccard
+ 0.10 × shared-country bonus
```

A cluster becomes an event when it contains at least **two items**, or a single item with
relevance ≥ 0.55. Events receive:

- the representative article with the richest title and highest relevance;
- first/last seen timestamps;
- article and distinct-source counts;
- a dominant category and country/region;
- significance and confidence (below).

Clustering is deliberately conservative. It favours precision over recall: unrelated
items with generic vocabulary should not be merged. The trade-off is that some real
multi-source developments may remain split across clusters.

## 5. Significance and confidence

### Significance

```text
0.35 × min(1, log2(1 + article_count) / 3)
+ 0.35 × min(1, distinct_sources / 4)
+ 0.30 × average_relevance
```

Rounded to three decimals and capped at 1.0. This ranks developments for the brief; it is
not a probability.

### Confidence

Event confidence uses independent sources and volume:

| Condition | Label |
|---|---|
| ≥ 4 articles and ≥ 3 distinct sources | high |
| ≥ 2 articles and ≥ 2 distinct sources | medium |
| otherwise | low |

A separate evidence score (0–1) is computed for reports:

```text
0.30 × min(1, sources / 4)
+ 0.20 × min(1, articles / 6)
+ 0.20 × official_share
+ 0.20 × average_relevance
+ 0.10 × recency_share
```

Thresholds: **high ≥ 0.70**, **medium ≥ 0.40**, otherwise **low**.

**Interpretation:** confidence describes the strength of the *reporting base* — how many
independent and official sources support the item, how relevant and recent they are. It is
not a truth score, a probability, or an endorsement of any claim.

## 6. Optional AI enrichment

### Provider and model

- Default: local Ollama at `http://127.0.0.1:11434`.
- Default model: `qwen2.5-coder:3b` (about 1.9 GB, chosen for an 8 GB M2).
- Optional OpenAI-compatible endpoint can be configured, but is never required.

### What the model is asked to do

- Summarise an article (2–4 sentences, key points, caveats).
- Produce an event brief (what happened, who, where, when, why it matters, what changed,
  implications, what to monitor, verified facts, reported claims, analytical judgements,
  alternative explanations, gaps).
- Assess confidence and implications.

### Guardrails

- Source text is cleaned and wrapped in explicit untrusted-data delimiters.
- Prompt-injection indicators are detected and flagged.
- Generation uses JSON-schema constrained decoding where supported, then Pydantic
  validation with a single retry.
- Output that fails validation is recorded as `failed`; it is never shown as analysis.
- Every AI record stores the model name, status and timestamp.
- AI limits are bounded per run (default: 20 article summaries, 3 event briefs).
- Reports label AI-generated passages and add a methodology note.

### What the model is *not* asked to do

It is not asked to invent facts, fill missing sources, decide truth, or produce a
confidence score that is presented as objective truth. Deterministic sections do not depend
on it.

## 7. Report assembly

The daily window is the 24 hours ending at generation time; the weekly window is seven
days. Demo rows are excluded. The brief has 15 sections (see
[ARCHITECTURE.md](ARCHITECTURE.md)) and includes:

- the evidence base (item and source counts);
- ranked developments with source counts and confidence;
- thematic assessments (political, economic, security, geopolitical);
- academic research;
- regional assessments;
- trends, risks and implications;
- outlook and alternative scenarios;
- information gaps;
- a source list with original URLs.

If no items were collected, the report opens with an explicit **insufficient information**
notice and each section states the gap. Section text is generated from counts, categories,
entities, stored analyses and source metadata; it does not add outside facts.

## 8. Evaluation and known limitations

### Verified behaviour

- 798 real items from 38 sources; 105 events detected.
- 2 validated article summaries, 5 event briefs and 25 confidence/implications analyses
  persisted from local inference.
- 76/77 tests (now 77) cover configuration, collection, dedupe, date validation, search
  defences, classification, clustering, AI failure modes, reporting, dashboard, scheduler
  and CLI.
- Real report exports: Markdown, HTML and PDF, including an explicit AI-labelling note.

### Limitations

- **Rule-based classification** can miss sarcasm, metaphor and non-English text. The
  taxonomy is deliberately small.
- **Clustering** is lexical/entity-based; it can split one development across clusters or
  merge similar-sounding but distinct stories.
- **Confidence** is a reporting-strength heuristic, not a statistical estimate.
- **Small local model** outputs can be wrong, generic or incomplete. They are labelled and
  should be checked against the linked sources.
- **Reference data** (IMF, World Bank, OECD, Eurostat, BIS, UN Comtrade, UNHCR) is
  catalogued but not converted into article records.
- **Coverage** depends on public feeds. Paywalled, blocked or changed sources are recorded
  as failures, not worked around.
- **Language** is primarily English; non-English feeds are collected but classification
  quality is lower.

## 9. Reproducibility

```bash
# Deterministic run without AI
.venv/bin/python -m osint_monitor.cli collect --no-ai

# One AI-enriched run with explicit bounds
.venv/bin/python -m osint_monitor.cli collect --ai-max-articles 5 --ai-max-events 2

# Report from the stored evidence
.venv/bin/python -m osint_monitor.cli report
```

The database is the audit trail: articles, source health, events, analyses and pipeline
runs are all timestamped. A report can be regenerated without re-collecting, and the
Markdown/HTML/PDF bundle is archived by date.
