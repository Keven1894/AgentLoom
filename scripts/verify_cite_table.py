"""Check ``agentloom.cite.VERSION_DOIS`` against Zenodo. Needs internet; run after each release.

    python scripts/verify_cite_table.py

For AgentLoom, agentloom-runtime and co-agenticOS it lists every version Zenodo has under the
concept record and compares it with the table:

* a version whose DOI differs from Zenodo's  -> a wrong entry (fix it);
* a version on Zenodo that the table lacks   -> the line to add is printed (the citation PR after
  a release adds the new version's DOI to the table together with CITATION.cff);
* a version in the table that Zenodo lacks   -> a wrong entry.

Withdrawn releases (``cite.WITHDRAWN``) and AgentLoom's pre-3.0 records (a different title) are
skipped. Exit code 0 only if nothing needs fixing.
"""

from __future__ import annotations

import json
import sys
import urllib.request

from agentloom import cite

API = "https://zenodo.org/api/records?q=conceptrecid:{concept}&all_versions=true&sort=mostrecent&size=25&page={page}"
MIN_MAJOR = {"agentloom": 3}  # the 1.x records are an earlier project under another title


def zenodo_versions(concept_doi: str) -> dict[str, tuple[str, str]]:
    concept = concept_doi.rsplit(".", 1)[1]
    found: dict[str, tuple[str, str]] = {}
    page = 1
    while True:
        with urllib.request.urlopen(API.format(concept=concept, page=page), timeout=30) as response:
            hits = json.loads(response.read().decode("utf-8"))["hits"]["hits"]
        if not hits:
            return found
        for hit in hits:
            meta = hit["metadata"]
            found[meta["version"].lstrip("vV")] = (hit["doi"], meta["publication_date"][:4])
        page += 1


def main() -> int:
    problems = 0
    for key, software in cite.SOFTWARE.items():
        table = cite.VERSION_DOIS.get(key, {})
        zenodo = zenodo_versions(software.concept_doi)
        skip = cite.WITHDRAWN.get(key, frozenset())
        floor = MIN_MAJOR.get(key, 0)
        print(f"{software.name}: {len(table)} in the table, {len(zenodo)} on Zenodo")
        for version, (doi, year) in sorted(table.items()):
            if version not in zenodo:
                print(f"  WRONG   {version}: not on Zenodo")
                problems += 1
            elif zenodo[version][0] != doi:
                print(f"  WRONG   {version}: table {doi}, Zenodo {zenodo[version][0]}")
                problems += 1
        for version, (doi, year) in sorted(zenodo.items()):
            if version in table or version in skip or int(version.split(".")[0]) < floor:
                continue
            print(f'  MISSING {version}: add   "{version}": ("{doi}", "{year}"),')
            problems += 1
    print("the table matches Zenodo" if not problems else f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
