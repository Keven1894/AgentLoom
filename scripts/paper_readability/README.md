See [Reader_Load.md](Reader_Load.md) for v0.2 reader diagnostics, scoring and examples. Run `python3 demo_reader.py` for the comparison.

# Paper Writing · integration starter

Start with AgentLoom_Paper_Writing.md. This is a small offline component for a host-managed writing workflow, not a model runner. Python 3.10+, standard library. Tested with Python 3.12. No manuscript PDFs or credentials included.

## Exercise the gate

Run from the extracted directory.

```bash
python3 -m unittest -v
python3 paper_check.py example/spec.json example/draft.json
python3 paper_check.py example/spec.json example/draft.json --review example/review.fixture.json
```

The middle command intentionally returns 10. The last command demonstrates schema handling with a synthetic fixture. It is not an actual independent review. The test suite includes a swap of two numeric meanings that survives literal matching and should be rejected after semantic review.

| Process exit | Meaning | Host action |
|---|---|---|
| 0 | READY_FOR_AUTHOR | Show the reviewed candidate, open notes and evidence to a human |
| 10 | AWAIT_INDEPENDENT_REVIEW | Route a clean copy to a separate context. Show warnings only in pass two |
| 20 | REVISE | Send exact issues to the Writer |
| 30 | NEEDS_AUTHOR | Ask for resolution of an evidence or scope conflict, or of a blind read that missed the problem or the decision |
| 40 | STALE_REVIEW | Text, block order, spec or blind read changed. Run both passes again. Reviews written before v0.3 are stale |
| 50 | INVALID_INPUT | Fix data format, missing evidence references or invalid review |

### Host responsibilities

The orchestrator retains authority over the spec and source. Obtain the run identities from actual tool execution. Pass the candidate and audience to a fresh reviewer session first. Persist the retelling before presenting evidence. Merge the stored retelling, trusted identities, check results and version IDs in the host. Follow agent_roles.md. A different ID string or a content hash alone cannot establish independence or authenticate anyone. Never load test fixtures in a live review.

Use a parsed English prose view for analysis, retaining source offsets externally. The CLI accepts a JSON block map, not a raw .tex or PDF. Map each stable ID to a logical passage, table caption or results cell. Order matters in the rendered paper. If the order or source changes, update source_version in the spec, ideally using a digest of the original source, block order, evidence and render settings. Recompile and inspect the actual PDF using the host toolchain. Lock exact literal phrases sparingly. For a style-only revision, preserve citations and math outside the editable spans.

The script verifies required and forbidden word-bounded strings within each named block, checks block presence, checks placeholders in submission mode, and validates the review envelope. Exact locks do not infer arithmetic equivalence, units, absent citations, correct attribution or context. Warning thresholds are starter heuristics. No quality score is calculated. Adapt long_sentence and overlap_words in the spec. Short prose, abbreviations and units can give unreliable flags. Do not compare genres by these counts.

The optional compare_abstracts.py script requires Poppler pdftotext and the six original PEARC drafts (main.pdf through main(5).pdf) in one folder. Run python3 compare_abstracts.py /path/to/pdfs to reproduce abstract_history.csv. Extraction anchors are specific to those six drafts. Counts use whitespace, digit-bearing tokens and an English punctuation heuristic. For other papers extract clean prose from their native source instead.
