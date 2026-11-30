#!/usr/bin/env python3
"""Offline tests for the unified paper search: switches, parsers, and merging."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import paper_search as ps

ALPHAXIV = [{
    "paperId": "2601.18005",
    "title": "Flow-based Extremal Mathematical Structure Discovery",
    "abstract": "We introduce FlowBoost.",
    "publicationDate": "2026-01-25T21:41:47.000Z",
    "votes": 3,
    "snippets": [{"pageNumber": 1, "snippet": "Flow\nBoost   packs circles"}],
}]

HUGGINGFACE = [{
    "paper": {
        "id": "2601.18005",
        "title": "Flow-based Extremal Mathematical Structure Discovery",
        "publishedAt": "2026-01-25T21:41:47.000Z",
        "upvotes": 2,
        "githubRepo": "https://github.com/berczig/FlowBoost",
        "authors": [{"name": "Gergely Bérczi", "hidden": False}, {"name": "Hidden", "hidden": True}],
    },
    "summary": "The discovery of extremal structures.",
}, {
    "paper": {"id": "2509.19349", "title": "ShinkaEvolve: Open-Ended Program Evolution", "publishedAt": "2025-09-17"},
    "summary": "Evolution.",
}]

OPENALEX = {"results": [{
    "id": "https://openalex.org/W1",
    "doi": "https://doi.org/10.48550/arXiv.1706.03762",
    "title": "Attention Is All You Need",
    "publication_date": "2017-06-12",
    "cited_by_count": 100000,
    "abstract_inverted_index": {"sequence": [1], "The": [0], "models": [2]},
    "authorships": [{"author": {"display_name": "Ashish Vaswani"}}],
}, {"id": "https://openalex.org/W2", "doi": None, "title": "No DOI Work", "publication_date": None}]}

PUBMED = b"""<?xml version="1.0"?>
<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>111</PMID><Article>
<Journal><JournalIssue><PubDate><Year>2024</Year><Month>Jun</Month></PubDate></JournalIssue><Title>Nature reviews</Title></Journal>
<ArticleTitle>CRISPR in <i>E. coli</i>.</ArticleTitle>
<Abstract><AbstractText Label="BACKGROUND">Why.</AbstractText><AbstractText>What.</AbstractText></Abstract>
<AuthorList><Author><LastName>Doe</LastName><Initials>J</Initials></Author><Author><CollectiveName>CRISPR Group</CollectiveName></Author></AuthorList>
<ArticleDate DateType="Electronic"><Year>2024</Year><Month>02</Month><Day>02</Day></ArticleDate>
</Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pubmed">111</ArticleId><ArticleId IdType="doi">10.1/own</ArticleId></ArticleIdList>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1/ref</ArticleId></ArticleIdList></Reference></ReferenceList></PubmedData>
</PubmedArticle><PubmedArticle><MedlineCitation><PMID>222</PMID><Article>
<Journal><JournalIssue><PubDate><MedlineDate>1998 Jan-Feb</MedlineDate></PubDate></JournalIssue><Title>J</Title></Journal>
<ArticleTitle>Old</ArticleTitle></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""

PWC = {"items": [{
    "id": "123", "arxiv_id": "1706.03762", "title": "Attention Is All You Need", "authors": ["A. Vaswani"],
    "published": "2017-06-12", "citation_count": 90000, "url": "https://paperswithcode.co/paper/1706.03762",
    "has_official_implementation": True, "code_repository_count": 42,
}, {"id": "456", "arxiv_id": None, "title": "Catalog-only paper", "has_official_implementation": False,
    "code_repository_count": 0}]}


ARXIV = b"""<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry>
<id>http://arxiv.org/abs/2609.37725v1</id><title>Context Language
  Models</title><summary>  We introduce CLMs.
</summary><published>2026-09-29T14:50:08Z</published>
<author><name>Rulin Shao</name></author><author><name>Pang Wei Koh</name></author>
<arxiv:doi>10.1/clm</arxiv:doi><arxiv:journal_ref>Preprint 2026</arxiv:journal_ref>
</entry><entry><id>http://arxiv.org/abs/hep-th/9711200v3</id><title>Old style</title></entry></feed>"""

ARXIV_ERROR = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/api/errors</id>
<title>Error</title><summary>incorrect id format for 1234.12345</summary></entry></feed>"""


class ParserTests(unittest.TestCase):
    def test_alphaxiv_keeps_votes_and_flattened_snippets(self) -> None:
        [hit] = ps.parse_alphaxiv(ALPHAXIV)
        self.assertEqual(hit["id"], "2601.18005")
        self.assertEqual(hit["publication_date"], "2026-01-25")
        self.assertEqual(hit["votes"], 3)
        self.assertEqual(hit["snippets"], ["Flow Boost packs circles"])
        self.assertEqual(hit["url"], "https://www.alphaxiv.org/abs/2601.18005")

    def test_huggingface_drops_hidden_authors_and_keeps_code(self) -> None:
        hit = ps.parse_huggingface(HUGGINGFACE)[0]
        self.assertEqual(hit["authors"], ["Gergely Bérczi"])
        self.assertEqual(hit["code"], "https://github.com/berczig/FlowBoost")
        self.assertEqual(hit["votes"], 2)
        self.assertEqual(hit["abstract"], "The discovery of extremal structures.")

    def test_openalex_rebuilds_abstract_and_prefers_the_doi(self) -> None:
        first, second = ps.parse_openalex(OPENALEX, "openalex")
        self.assertEqual(first["id"], "10.48550/arXiv.1706.03762")
        self.assertEqual(first["abstract"], "The sequence models")
        self.assertEqual(first["citations"], 100000)
        self.assertEqual(first["url"], "https://doi.org/10.48550/arXiv.1706.03762")
        self.assertEqual(second["id"], "W2")
        self.assertNotIn("abstract", second)  # absent fields are left out, not null

    def test_pubmed_reads_labels_dates_authors_and_own_doi(self) -> None:
        first, second = ps.parse_pubmed(PUBMED)
        self.assertEqual(first["title"], "CRISPR in E. coli.")
        self.assertEqual(first["abstract"], "BACKGROUND: Why. What.")
        self.assertEqual(first["authors"], ["Doe J", "CRISPR Group"])
        self.assertEqual(first["publication_date"], "2024-02-02")
        self.assertEqual(first["doi"], "10.1/own")
        self.assertEqual(first["venue"], "Nature reviews")
        self.assertEqual(second["publication_date"], "1998")

    def test_pwc_uses_the_arxiv_id_and_code_counts(self) -> None:
        first, second = ps.parse_pwc(PWC)
        self.assertEqual(first["id"], "1706.03762")
        self.assertEqual((first["citations"], first["code_repos"], first["official_code"]), (90000, 42, True))
        self.assertEqual(second["id"], "456")
        self.assertNotIn("official_code", second)

    def test_arxiv_drops_versions_and_keeps_official_fields(self) -> None:
        first, second = ps.parse_arxiv(ARXIV)
        self.assertEqual((first["id"], first["title"]), ("2609.37725", "Context Language Models"))
        self.assertEqual(first["abstract"], "We introduce CLMs.")
        self.assertEqual(first["authors"], ["Rulin Shao", "Pang Wei Koh"])
        self.assertEqual((first["doi"], first["venue"]), ("10.1/clm", "Preprint 2026"))
        self.assertEqual(first["url"], "https://arxiv.org/abs/2609.37725")
        self.assertEqual(second["id"], "hep-th/9711200")

    def test_arxiv_error_entry_is_a_source_error(self) -> None:
        with self.assertRaisesRegex(ps.SourceError, "incorrect id format"):
            ps.parse_arxiv(ARXIV_ERROR)
        self.assertEqual(ps.error_message(ARXIV_ERROR.decode()), "incorrect id format for 1234.12345")

    def test_arxiv_query_forms(self) -> None:
        self.assertEqual(ps.arxiv_query("context language models", ps.Options()),
                         "all:context AND all:language AND all:models")  # plain words would be OR-ed
        self.assertEqual(ps.arxiv_query('a "b"', ps.Options(mode="keyword")), 'all:"a b"')
        self.assertEqual(ps.arxiv_query("au:koh AND ti:context", ps.Options()), "au:koh AND ti:context")
        self.assertEqual(ps.arxiv_query("ti:x", ps.Options(after="2026-09-01")),
                         "(ti:x) AND submittedDate:[202609010000 TO 299912312359]")

    def test_long_author_lists_are_cut(self) -> None:
        hit = ps.make_hit("x", "1", "t", authors=[f"A{i}" for i in range(20)])
        self.assertEqual(len(hit["authors"]), ps.MAX_AUTHORS + 1)
        self.assertEqual(hit["authors"][-1], "et al.")


class McpTests(unittest.TestCase):
    def test_plain_json_and_sse_responses(self) -> None:
        message = {"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": PWC}}
        self.assertEqual(ps.parse_mcp_message(json.dumps(message)), message)
        sse = f"event: message\ndata: {json.dumps(message)}\n\n"
        self.assertEqual(ps.parse_mcp_message(sse), message)

    def test_tool_errors_become_source_errors(self) -> None:
        body = {"jsonrpc": "2.0", "id": 1, "result": {"isError": True, "content": [{"type": "text", "text": "upstream_error"}]}}
        with mock.patch.object(ps, "http", return_value=json.dumps(body).encode()):
            with self.assertRaisesRegex(ps.SourceError, "upstream_error"):
                ps.mcp_call("https://example/mcp", "search_papers", {"query": "q"})

    def test_search_pwc_sends_the_documented_arguments(self) -> None:
        with mock.patch.object(ps, "mcp_call", return_value=PWC) as call:
            hits = ps.search_pwc("q", ps.Options(limit=50, mode="keyword", after="2020-01-01"))
        self.assertEqual(len(hits), 2)
        self.assertEqual(call.call_args.args[2], {"query": "q", "limit": 25, "mode": "keyword", "published_after": "2020-01-01"})


class MergeTests(unittest.TestCase):
    def test_same_arxiv_paper_is_one_record_with_the_gaps_filled(self) -> None:
        merged = ps.merge([ps.parse_alphaxiv(ALPHAXIV), ps.parse_huggingface(HUGGINGFACE)])
        self.assertEqual([h["id"] for h in merged], ["2601.18005", "2509.19349"])
        first = merged[0]
        self.assertEqual(first["source"], "alphaxiv")
        self.assertEqual(first["also_in"], ["huggingface"])
        self.assertEqual(first["votes"], 3)  # the first source keeps its own value
        self.assertEqual(first["code"], "https://github.com/berczig/FlowBoost")  # a gap it lacked

    def test_arxiv_doi_matches_the_bare_arxiv_id(self) -> None:
        merged = ps.merge([ps.parse_openalex(OPENALEX, "openalex"), ps.parse_pwc(PWC)])
        attention = [h for h in merged if h["title"] == "Attention Is All You Need"]
        self.assertEqual(len(attention), 1)
        self.assertEqual(attention[0]["also_in"], ["pwc"])
        self.assertEqual(attention[0]["code_repos"], 42)

    def test_sources_interleave_rank_by_rank(self) -> None:
        a = [ps.make_hit("a", f"a{i}", f"Paper number {i} from source alpha") for i in range(2)]
        b = [ps.make_hit("b", f"b{i}", f"Paper number {i} from source beta") for i in range(2)]
        self.assertEqual([h["id"] for h in ps.merge([a, b])], ["a0", "b0", "a1", "b1"])


class SwitchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "paper-sources.json"
        self.config.write_text(json.dumps({"pubmed": False, "note": "kept"}), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main(["--config", str(self.config), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_missing_keys_take_the_defaults(self) -> None:
        self.config.write_text(json.dumps({"pubmed": True, "openalex": False}), encoding="utf-8")
        switches = ps.load_switches(self.config)
        self.assertEqual((switches["pubmed"], switches["openalex"], switches["biorxiv"]), (True, False, False))
        defaults = ps.load_switches(None)
        self.assertEqual({s for s, on in defaults.items() if not on}, {"biorxiv", "pubmed"})

    def test_sources_command_flips_switches_and_keeps_other_keys(self) -> None:
        code, out, _ = self.run_cli("sources", "--enable", "pubmed", "--disable", "pwc", "--json")
        self.assertEqual(code, 0)
        rows = {row["id"]: row["enabled"] for row in json.loads(out)["sources"]}
        self.assertEqual((rows["pubmed"], rows["pwc"]), (True, False))
        saved = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(list(saved)[: len(ps.SOURCES)], list(ps.SOURCES))
        self.assertEqual(saved["note"], "kept")

    def test_asking_for_a_disabled_source_is_refused(self) -> None:
        with mock.patch.object(ps, "run_search") as run:
            code, _, err = self.run_cli("search", "q", "--source", "pubmed")
        self.assertEqual(code, 2)
        self.assertIn("PubMed is switched off", err)
        run.assert_not_called()

    def test_default_search_skips_disabled_sources_and_reports_failures(self) -> None:
        def fake(source: str):
            def search(query: str, opts: ps.Options) -> list:
                if source == "pwc":
                    raise ps.SourceError("upstream down")
                return [ps.make_hit(source, f"{source}-1", f"A paper found through {source}")]
            return search

        searchers = {source: fake(source) for source in ps.SOURCES}
        with mock.patch.dict(ps.SEARCHERS, searchers):
            code, out, _ = self.run_cli("search", "q", "--limit", "1")
        report = json.loads(out)
        self.assertEqual(code, 0)
        self.assertNotIn("pubmed", report["searched"])
        self.assertEqual(report["disabled"], ["biorxiv", "pubmed"])  # pubmed by the file, biorxiv by default
        self.assertEqual(report["errors"], {"pwc": "upstream down"})
        self.assertEqual(len(report["results"]), len(ps.SOURCES) - 3)

    def test_every_searched_source_failing_exits_1(self) -> None:
        def down(query: str, opts: ps.Options) -> list:
            raise ps.SourceError("down")

        with mock.patch.dict(ps.SEARCHERS, {"alphaxiv": down}):
            code, out, _ = self.run_cli("search", "q", "--source", "alphaxiv")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["errors"], {"alphaxiv": "down"})

    def test_bad_date_window_is_a_usage_error(self) -> None:
        code, _, err = self.run_cli("search", "q", "--published-after", "2025-02-01", "--published-before", "2025-01-01")
        self.assertEqual(code, 2)
        self.assertIn("later than", err)

    def test_huggingface_window_filters_after_retrieval(self) -> None:
        with mock.patch.object(ps, "get_json", return_value=HUGGINGFACE):
            hits = ps.search_huggingface("q", ps.Options(limit=5, after="2026-01-01"))
        self.assertEqual([h["id"] for h in hits], ["2601.18005"])


PAPER = "Title\n\n1Introduction\n" + "Body text. " * 600  # Hugging Face's heading style


class ReadingTests(unittest.TestCase):
    def test_classify_routes_each_id_shape(self) -> None:
        cases = {
            "2609.37725": ("arxiv", "2609.37725"),
            "https://arxiv.org/abs/2609.37725v2": ("arxiv", "2609.37725"),
            "https://www.alphaxiv.org/overview/2401.12345": ("arxiv", "2401.12345"),
            "https://arxiv.org/abs/hep-th/9711200v3": ("arxiv", "hep-th/9711200"),
            "10.48550/arXiv.1706.03762": ("arxiv", "1706.03762"),
            "https://doi.org/10.1101/2020.04.19.049254": ("biorxiv", "doi:10.1101/2020.04.19.049254"),
            "10.1038/nature14539": ("openalex", "doi:10.1038/nature14539"),
            "https://openalex.org/W2100837269": ("openalex", "W2100837269"),
            "pmid:38308006": ("pubmed", "38308006"),
            "https://pubmed.ncbi.nlm.nih.gov/38308006/": ("pubmed", "38308006"),
        }
        for raw, expected in cases.items():
            self.assertEqual(ps.classify(raw), expected, raw)
        with self.assertRaises(ps.UsageError):
            ps.classify("attention is all you need")

    def test_incomplete_catches_short_and_headless_texts(self) -> None:
        self.assertIsNone(ps.incomplete(PAPER))
        self.assertIsNone(ps.incomplete("## 2 Method\n" + "x " * 3000))
        self.assertEqual(ps.incomplete("Title: fig.svg\n\nMarkdown Content:\na bar graph"), "only 45 characters")
        self.assertIn("no section heading", ps.incomplete("word " * 2000))

    def test_html_text_keeps_headings_and_tex(self) -> None:
        html = ('<header>arXiv chrome</header><script>x()</script><h2>1 Introduction</h2>'
                '<p>Let <math alttext="c_{t}"><mi>c</mi></math> be&nbsp;the context.</p>')
        self.assertEqual(ps.html_text(html), "## 1 Introduction\n\nLet $c_{t}$ be the context.\n")


class FetchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "paper-sources.json"
        self.config.write_text("{}", encoding="utf-8")
        self.out = Path(self.tmp.name) / "paper.md"
        self.calls: list[str] = []
        meta = mock.patch.object(ps, "arxiv_metadata", return_value={"source": "arxiv", "title": "T"})
        meta.start()
        self.addCleanup(meta.stop)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def readers(self, **answers: object) -> mock._patch:
        def reader(name: str):
            def read(paper_id: str, report: bool) -> str | None:
                self.calls.append(f"{name}:{'report' if report else 'full'}")
                answer = answers.get(name)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return read
        return mock.patch.dict(ps.READ, {name: reader(name) for name in ps.READERS})

    def fetch(self, *argv: str) -> tuple[int, dict, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main(["--config", str(self.config), "fetch", *argv, "--out", str(self.out)])
        return code, json.loads(out.getvalue()) if out.getvalue() else {}, err.getvalue()

    def test_a_cut_short_text_falls_through_to_the_next_reader(self) -> None:
        with self.readers(huggingface="Title: fig.svg", alphaxiv=PAPER):
            code, report, _ = self.fetch("2609.37725")
        self.assertEqual(code, 0)
        self.assertEqual(report["tried"], [{"source": "huggingface", "outcome": "incomplete: only 14 characters"},
                                           {"source": "alphaxiv", "outcome": "ok"}])
        self.assertEqual((report["source"], report["url"]), ("alphaxiv", "https://www.alphaxiv.org/abs/2609.37725"))
        self.assertEqual(self.out.read_text(encoding="utf-8"), PAPER)
        self.assertEqual(report["metadata"]["title"], "T")

    def test_the_configured_order_is_followed_and_switched_off_readers_skipped(self) -> None:
        self.config.write_text(json.dumps({"arxiv": False, "read_order": ["arxiv", "alphaxiv", "huggingface"]}))
        with self.readers(alphaxiv=None, huggingface=PAPER):
            code, report, _ = self.fetch("2609.37725")
        self.assertEqual(code, 0)
        self.assertEqual([t["outcome"] for t in report["tried"]], ["switched off", "not found", "ok"])
        self.assertEqual(self.calls, ["alphaxiv:full", "huggingface:full"])

    def test_via_a_switched_off_source_is_refused(self) -> None:
        self.config.write_text(json.dumps({"alphaxiv": False}))
        with self.readers(alphaxiv=PAPER, huggingface=PAPER):
            code, _, err = self.fetch("2609.37725", "--via", "alphaxiv")
            self.assertEqual(code, 2)
            self.assertIn("alphaXiv is switched off", err)
            code, _, err = self.fetch("2609.37725", "--report")
            self.assertEqual(code, 2)
        self.assertEqual(self.calls, [])

    def test_report_reads_the_alphaxiv_overview_as_is(self) -> None:
        with self.readers(alphaxiv="# Report\nshort"):
            code, report, _ = self.fetch("2609.37725", "--report")
        self.assertEqual((code, report["source"]), (0, "alphaxiv"))
        self.assertEqual(self.calls, ["alphaxiv:report"])

    def test_every_reader_failing_exits_1_with_the_pdf_link(self) -> None:
        with self.readers(huggingface=ps.SourceError("HTTP 429: slow down"), alphaxiv=None, arxiv="short"):
            code, report, _ = self.fetch("2609.37725")
        self.assertEqual(code, 1)
        self.assertIn("HF_TOKEN", report["tried"][0]["outcome"])  # the rate-limit hint
        self.assertEqual(report["pdf"], "https://arxiv.org/pdf/2609.37725")
        self.assertFalse(self.out.exists())

    def test_metadata_failure_does_not_lose_the_text(self) -> None:
        with self.readers(huggingface=PAPER), \
                mock.patch.object(ps, "arxiv_metadata", side_effect=ps.SourceError("HTTP 503: busy")):
            code, report, _ = self.fetch("2609.37725")
        self.assertEqual((code, report["metadata"], report["metadata_error"]), (0, None, "HTTP 503: busy"))

    def test_a_doi_returns_its_record_only(self) -> None:
        record = ps.make_hit("openalex", "10.1038/nature14539", "Deep learning")
        with mock.patch.object(ps, "lookup", return_value=record) as lookup:
            code, report, _ = self.fetch("10.1038/nature14539")
            self.assertEqual((code, report["metadata"]["title"]), (0, "Deep learning"))
            lookup.assert_called_once_with("openalex", "doi:10.1038/nature14539")
            self.assertEqual(self.fetch("10.1038/nature14539", "--via", "arxiv")[0], 2)
        self.config.write_text(json.dumps({"pubmed": False}))
        self.assertEqual(self.fetch("pmid:38308006")[0], 2)

    def test_read_order_is_set_validated_and_reported(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ps.main(["--config", str(self.config), "sources", "--read-order", "alphaxiv, arxiv", "--json"])
        self.assertEqual((code, json.loads(out.getvalue())["read_order"]), (0, ["alphaxiv", "arxiv"]))
        self.assertEqual(json.loads(self.config.read_text())["read_order"], ["alphaxiv", "arxiv"])
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = ps.main(["--config", str(self.config), "sources", "--read-order", "pubmed"])
        self.assertEqual(code, 2)
        self.assertIn("read_order takes distinct readers", err.getvalue())


class CredentialTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "memory").mkdir()
        self.config = self.root / "memory" / "paper-sources.json"
        self.config.write_text("{}", encoding="utf-8")
        self.env = self.root / ".env"
        self.env.write_text(
            "# comment\n"
            "export OPENALEX_API_KEY='oa-secret'\n"
            "NCBI_API_KEY=ncbi-secret # inline comment\n"
            "HF_TOKEN=\n"
            "UNRELATED_SECRET=never-read\n",
            encoding="utf-8",
        )
        self.saved = dict(ps.KEYS)

    def tearDown(self) -> None:
        ps.KEYS.clear()
        ps.KEYS.update(self.saved)
        self.tmp.cleanup()

    def use(self, **keys: str) -> None:
        ps.KEYS.clear()
        ps.KEYS.update(keys)

    def test_env_file_sits_beside_memory(self) -> None:
        self.assertEqual(ps.env_file_for(self.config), self.env)
        self.assertIsNone(ps.env_file_for(self.root / "paper-sources.json"))
        self.assertIsNone(ps.env_file_for(None))

    def test_only_known_keys_are_read_and_the_environment_wins(self) -> None:
        with mock.patch.dict(ps.os.environ, {"NCBI_API_KEY": "from-env", "HF_TOKEN": ""}, clear=True):
            keys = ps.load_credentials(self.env)
        self.assertEqual(keys, {"OPENALEX_API_KEY": "oa-secret", "NCBI_API_KEY": "from-env"})

    def test_each_key_reaches_only_its_source(self) -> None:
        self.use(OPENALEX_API_KEY="oa-secret", NCBI_API_KEY="ncbi-secret", HF_TOKEN="hf-secret")
        with mock.patch.object(ps, "get_json", return_value={"results": []}) as get:
            ps.search_openalex("q", ps.Options())
        self.assertIn("api_key=oa-secret", get.call_args.args[0])

        search = {"esearchresult": {"idlist": ["111"]}}
        with mock.patch.object(ps, "get_json", return_value=search) as get, \
                mock.patch.object(ps, "http", return_value=PUBMED) as fetch:
            ps.search_pubmed("q", ps.Options())
        self.assertIn("api_key=ncbi-secret", get.call_args.args[0])
        self.assertIn("api_key=ncbi-secret", fetch.call_args.args[0])

        with mock.patch.object(ps, "get_json", return_value=[]) as get:
            ps.search_huggingface("q", ps.Options())
        self.assertEqual(get.call_args.args[1], {"Authorization": "Bearer hf-secret"})

        with mock.patch.object(ps, "get_json", return_value=[]) as get:
            ps.search_alphaxiv("q", ps.Options())
        self.assertNotIn("secret", get.call_args.args[0])

    def test_rate_limit_names_the_next_step(self) -> None:
        self.use()
        self.assertIn("add OPENALEX_API_KEY under Keys in os-ui's Papers panel", ps.with_hint("biorxiv", "HTTP 429: slow down"))
        self.assertIn("--mode keyword", ps.with_hint("pwc", "HTTP 429: slow down"))
        self.assertEqual(ps.with_hint("openalex", "HTTP 500: boom"), "HTTP 500: boom")
        self.use(OPENALEX_API_KEY="oa-secret")
        self.assertIn("daily budget may be used up", ps.with_hint("openalex", "HTTP 429: slow down"))

    def test_keys_never_reach_error_messages(self) -> None:
        self.use(OPENALEX_API_KEY="oa-secret")

        def leaky(query: str, opts: ps.Options) -> list:
            raise ps.SourceError("HTTP 403: bad key oa-secret")

        _, errors = ps.run_search("q", ["openalex"], ps.Options(), {"openalex": leaky})
        self.assertEqual(errors, {"openalex": "HTTP 403: bad key [REDACTED]"})

    def test_sources_reports_whether_each_key_is_set(self) -> None:
        out = io.StringIO()
        with mock.patch.dict(ps.os.environ, {}, clear=True), contextlib.redirect_stdout(out):
            ps.main(["--config", str(self.config), "sources", "--json"])
        rows = {row["id"]: row for row in json.loads(out.getvalue())["sources"]}
        self.assertEqual((rows["openalex"]["credential"], rows["openalex"]["credential_set"]), ("OPENALEX_API_KEY", True))
        self.assertEqual((rows["huggingface"]["credential"], rows["huggingface"]["credential_set"]), ("HF_TOKEN", False))
        self.assertIsNone(rows["alphaxiv"]["credential"])
        self.assertNotIn("oa-secret", out.getvalue())


class KeysCommandTests(unittest.TestCase):
    """`keys --set/--clear`: what os-ui's Keys section runs."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "memory").mkdir()
        self.config = self.root / "memory" / "paper-sources.json"
        self.config.write_text("{}", encoding="utf-8")
        self.env = self.root / ".env"
        self.saved = dict(ps.KEYS)
        # A temporary directory is not a repository: check-ignore exits 128. Git is found by the rule
        # (GitRuleTests), here a stand-in path; check-ignore itself is answered by the mock.
        found = mock.patch.object(ps, "find_git", return_value="/found/bin/git")
        found.start()
        self.addCleanup(found.stop)
        ignored = mock.patch.object(ps.subprocess, "run", return_value=mock.Mock(returncode=0))
        self.run_mock = ignored.start()
        self.addCleanup(ignored.stop)
        clean_env = mock.patch.dict(ps.os.environ, {}, clear=True)
        clean_env.start()
        self.addCleanup(clean_env.stop)

    def tearDown(self) -> None:
        ps.KEYS.clear()
        ps.KEYS.update(self.saved)
        self.tmp.cleanup()

    def keys(self, *argv: str, stdin: str = "") -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ps.sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main(["--config", str(self.config), "keys", *argv])
        return code, out.getvalue(), err.getvalue()

    def test_set_writes_in_place_and_reports_only_a_flag(self) -> None:
        self.env.write_text("# OpenAlex key\nOPENALEX_API_KEY=\nOTHER=keep me\n", encoding="utf-8")
        code, out, _ = self.keys("--set", "OPENALEX_API_KEY", "--json", stdin="oa-key-123456\n")
        self.assertEqual(code, 0)
        self.assertEqual(self.env.read_text(encoding="utf-8"), "# OpenAlex key\nOPENALEX_API_KEY=oa-key-123456\nOTHER=keep me\n")
        rows = {row["name"]: row for row in json.loads(out)["keys"]}
        self.assertEqual((rows["OPENALEX_API_KEY"]["set"], rows["OPENALEX_API_KEY"]["from"]), (True, ".env"))
        self.assertEqual(rows["OPENALEX_API_KEY"]["sources"], ["openalex", "biorxiv"])
        self.assertNotIn("oa-key-123456", out)

    def test_clear_removes_the_line_and_an_emptied_file(self) -> None:
        self.env.write_text("HF_TOKEN=hf_abcdefgh\n", encoding="utf-8")
        self.assertEqual(self.keys("--clear", "HF_TOKEN")[0], 0)
        self.assertFalse(self.env.exists())

    def test_malformed_values_are_refused_without_echoing_them(self) -> None:
        for bad in ("short", "two words here", "quote'd-value-123", "x" * 300):
            code, out, err = self.keys("--set", "NCBI_API_KEY", stdin=bad)
            self.assertEqual(code, 2)
            self.assertNotIn(bad, err + out)
        self.assertFalse(self.env.exists())

    def test_unknown_key_names_are_rejected(self) -> None:
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            ps.main(["--config", str(self.config), "keys", "--set", "AWS_SECRET_ACCESS_KEY"])

    def test_a_tracked_env_file_is_refused(self) -> None:
        with mock.patch.object(ps.subprocess, "run", return_value=mock.Mock(returncode=1)):
            code, _, err = self.keys("--set", "HF_TOKEN", stdin="hf_abcdefgh")
        self.assertEqual(code, 2)
        self.assertIn("not ignored by Git", err)
        self.assertFalse(self.env.exists())

    def test_environment_values_are_reported_as_such(self) -> None:
        with mock.patch.dict(ps.os.environ, {"HF_TOKEN": "hf_fromenv1"}):
            _, out, _ = self.keys("--json")
        row = next(r for r in json.loads(out)["keys"] if r["name"] == "HF_TOKEN")
        self.assertEqual((row["set"], row["from"]), (True, "environment"))
        self.assertNotIn("hf_fromenv1", out)

    def test_check_ignore_runs_the_git_found_without_the_variables_that_choose_the_program(self) -> None:
        with mock.patch.dict(ps.os.environ, {"DYLD_INSERT_LIBRARIES": "/x.dylib", "xcrun_db": "/x", "HOME": "/h"}):
            self.assertEqual(self.keys("--set", "HF_TOKEN", stdin="hf_abcdefgh")[0], 0)
        (command, *_), kwargs = self.run_mock.call_args
        self.assertEqual(command, ["/found/bin/git", "check-ignore", "-q", ".env"])
        self.assertEqual(kwargs["env"], {"HOME": "/h"})
        ps.find_git.assert_called_once_with(outside=(str(self.root),))

    def test_no_git_by_the_rule_stores_the_key_as_without_git(self) -> None:
        # Before the rule a missing `git` raised OSError and the key was stored: no Git, no commit to leak through.
        with mock.patch.object(ps, "find_git", return_value=None):
            self.assertEqual(self.keys("--set", "HF_TOKEN", stdin="hf_abcdefgh")[0], 0)
        self.run_mock.assert_not_called()
        self.assertEqual(self.env.read_text(encoding="utf-8"), "HF_TOKEN=hf_abcdefgh\n")


def same_file(a: str, b: str) -> bool:
    """Whether two paths are one file by device and inode (the test's own check, apart from the code under test)."""
    try:
        x, y = ps.os.stat(a), ps.os.stat(b)
    except OSError:
        return False
    return (x.st_dev, x.st_ino) == (y.st_dev, y.st_ino)


class GitRuleTests(unittest.TestCase):
    """find_git, the twins' rule (os-harness/tests/test_git_state.py WhichGitTest), with everything injected."""

    def test_only_absolute_entries_outside_the_workspace(self) -> None:
        exists = {"/work/W/bin/git", "/usr/local/bin/git", "rel/git"}.__contains__
        env = {"PATH": "rel:/work/W/bin:/usr/local/bin"}
        self.assertEqual(ps.find_git(env, ("/work/W",), "linux", exists, lambda p: p), "/usr/local/bin/git")
        self.assertIsNone(ps.find_git({"PATH": "rel:/work/W/bin"}, ("/work/W",), "linux", exists, lambda p: p))
        self.assertIsNone(ps.find_git({"PATH": "/usr/local/bin"}, ("/work/W",), "linux", exists, lambda p: "/work/W/bin/git"))
        self.assertIsNone(ps.find_git({}, (), "linux", exists, lambda p: p), "no PATH, no git")

    def test_windows_takes_only_git_exe_or_com(self) -> None:
        exists = {r"C:\Git\cmd\git.cmd", r"C:\Git\bin\git.exe"}.__contains__
        self.assertEqual(ps.find_git({"Path": r'C:\Git\cmd;"C:\Git\bin"'}, (), "win32", exists, lambda p: p), r"C:\Git\bin\git.exe")

    def test_the_macos_stub_is_not_git(self) -> None:
        exists = {"/usr/bin/git"}.__contains__
        calls: list[list[str]] = []

        def probe(command: list[str], timeout: float) -> None:
            calls.append(command)
            return None  # xcode-select -p without the Command Line Tools fails

        self.assertIsNone(ps.find_git({"PATH": "/usr/bin"}, (), "darwin", exists, lambda p: p, probe))
        self.assertEqual(calls, [["/usr/bin/xcode-select", "-p"]])
        self.assertEqual(ps.find_git({"PATH": "/usr/bin"}, (), "linux", exists, lambda p: p, probe), "/usr/bin/git")
        self.assertEqual(len(calls), 1)

    def test_the_shim_is_never_run_the_developer_folders_git_is(self) -> None:
        exists = {"/usr/bin/git", "/opt/link/git", "/Dev/usr/bin/git", "/work/W/Dev/usr/bin/git", "Dev/usr/bin/git",
                  "/Dev\r/usr/bin/git", "/Dev\0/usr/bin/git"}.__contains__
        links = {"/opt/link/git": "/usr/bin/git"}

        def real(path: str) -> str | None:
            return links.get(path, path) if path != "/Missing/usr/bin/git" else None

        def pick(answer: str | None, path: str = "/usr/bin") -> str | None:
            return ps.find_git({"PATH": path}, ("/work/W",), "darwin", exists, real, lambda c, t: answer)

        self.assertEqual(pick("/Dev\n"), "/Dev/usr/bin/git")
        self.assertEqual(pick("/Dev/\n"), "/Dev/usr/bin/git")
        self.assertEqual(pick("/Dev\n", path="/opt/link"), "/Dev/usr/bin/git", "a link to the shim is the shim")
        refused = {"xcode-select failed": None, "an empty answer": "", "a relative path": "Dev\n",
                   "two lines": "/Dev\n/Other\n", "a carriage return": "/Dev\r\n", "a NUL": "/Dev\0\n",
                   "a folder with no Git": "/NoGit\n", "a Git that does not resolve": "/Missing\n",
                   "a Git inside the workspace": "/work/W/Dev\n", "the shim again": "/\n"}
        for name, answer in refused.items():
            with self.subTest(name):
                self.assertIsNone(pick(answer))
        links["/Dev/usr/bin/git"] = "/Dev/libexec/git-real"
        exists_real = {"/usr/bin/git", "/Dev/libexec/git-real"}.__contains__
        self.assertEqual(ps.find_git({"PATH": "/usr/bin"}, (), "darwin", exists_real, real, lambda c, t: "/Dev\n"),
                         "/Dev/libexec/git-real")

    def test_the_probe_runs_without_the_variables_that_choose_the_program(self) -> None:
        seen: dict[str, str] = {}

        def record(command: list[str], **kwargs: Any) -> Any:
            seen.update(kwargs.get("env") or {"<inherited>": "1"})
            return ps.subprocess.CompletedProcess(command, 0, stdout=b"/Dev\n")

        with mock.patch.dict(ps.os.environ, {"DEVELOPER_DIR": "/elsewhere", "xcrun_db": "/elsewhere/db"}), \
                mock.patch.object(ps.subprocess, "run", record):
            self.assertEqual(ps.xcode_select(["/usr/bin/xcode-select", "-p"], 1.0), "/Dev\n")
        self.assertNotIn("<inherited>", seen)
        self.assertNotIn("DEVELOPER_DIR", seen)
        self.assertNotIn("xcrun_db", seen)

    def test_variables_that_choose_the_program_are_dropped_and_nothing_else(self) -> None:
        env = ps.git_child_env({"PATH": "/bin", "HOME": "/h", "GIT_DIR": "/g", "DEVELOPER_DIR": "/x", "SDKROOT": "/x",
                                "TOOLCHAINS": "x", "DYLD_INSERT_LIBRARIES": "/x.dylib", "LD_PRELOAD": "/x.so",
                                "LD_LIBRARY_PATH": "/x", "LDFLAGS": "-L/x", "xcrun_db": "/x", "XCRUN_VERBOSE": "1",
                                "Xcrun_Nocache": "1", "XCRUNX": "kept: not the prefix xcrun_"})
        self.assertEqual(sorted(env), ["GIT_DIR", "HOME", "LDFLAGS", "PATH", "XCRUNX"])

    @unittest.skipIf(sys.platform != "darwin" or not ps.os.path.isfile(ps.SHIM), "only macOS has the /usr/bin/git shim")
    def test_on_this_mac_the_git_found_with_usr_bin_first_is_not_the_shim(self) -> None:
        # The rule itself, in process; nothing but xcode-select runs.
        git = ps.find_git({"PATH": "/usr/bin:/bin"})
        if git is None:
            self.skipTest("no developer folder with a Git (the Command Line Tools stub)")
        self.assertFalse(same_file(git, ps.SHIM), f"the lookup answers the shim: {git}")


if __name__ == "__main__":
    unittest.main()
