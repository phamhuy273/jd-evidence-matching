"""FR5: compare each cited snippet with the same lines of the file on GitHub. Usage: python fr5_check_text.py <report of fr5_explain.py> <output.json>"""

import json
import sys

import requests

from client import RAW, save

samples = json.loads((RAW / sys.argv[1]).read_text(encoding="utf-8"))["samples"]
files, different, total = {}, [], 0
for sample in samples:
    snippets = {(hit["file_path"], hit["start_line"], hit["end_line"]): hit["code_snippet"] for hit in sample["evidence"]}
    for citation in (c for claim in sample["claims"] for c in claim["citations"]):
        url = citation["source_url"].split("#")[0].replace("https://github.com/", "https://raw.githubusercontent.com/").replace("/blob/", "/")
        if url not in files:
            files[url] = requests.get(url, timeout=20).content.decode("utf-8-sig", "replace").splitlines()
        where = citation["file_path"], citation["start_line"], citation["end_line"]
        actual, shown = (" ".join(text.split()) for text in ("\n".join(files[url][where[1] - 1:where[2]]), snippets[where]))
        total += 1
        if not (actual and shown and (actual in shown or shown in actual)):
            different.append(citation)
save(sys.argv[2], {"citations": total, "same_text": total - len(different), "different": different})
print(total, len(different))
