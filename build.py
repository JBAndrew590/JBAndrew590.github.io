"""Refresh the static proof pages after a verified run. No network or package install needed."""
import json
import statistics
from html import escape
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SITE=ROOT/"docs"
evidence=json.loads((SITE/"results.json").read_text())
example=json.loads((SITE/"example.json").read_text())
if (evidence["payments"],evidence["refunds"],evidence["statuses"],evidence["duplicate_facts"]) != (
    1000000,40000,{"accepted":1040000,"duplicate":20000,"retriable":4000,"invalid":1000,"conflict":1000},0):
    raise RuntimeError("Review homepage claims before changing the benchmark fixture.")
for name in ("daily_product","daily","cohorts"):
    for metric in ("gross_idr","refunds_idr","net_idr","orders"):
        expected = evidence["payments" if metric=="orders" else metric]
        if sum(r[metric] for r in evidence[name]) != expected:
            raise RuntimeError(f"{name} does not reconcile on {metric}")
if (sum(evidence["statuses"].values()) != evidence["arrivals"] or
    evidence["controls"]["gross"]-evidence["controls"]["returned"] != evidence["net_idr"] or
    evidence["pending"] or evidence["unchanged_export"] or not evidence["benchmark"]["equal_results"]):
    raise RuntimeError("Run summary failed reconciliation")
for fmt in ("csv", "parquet"):
    m=evidence["benchmark"][fmt]
    if len(m["ms"]) != 5 or statistics.median(m["ms"]) != m["median_ms"]:
        raise RuntimeError("Invalid timing summary")
(SITE/"evidence.js").write_text("window.evidence="+json.dumps(evidence,separators=(",",":"))+
                                 ";\nwindow.fixture="+json.dumps(example,separators=(",",":"))+";\n")
# The receipt is an illustration of the same two fixtures used in the lab.
if (example[0]["amount_idr"], example[1]["amount_idr"], example[1]["payment_id"]) != (
        8499000, 500000, example[0]["event_id"]):
    raise RuntimeError("Update the V-Phone receipt and comparison before changing the fixture.")

header="""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>V-Phone · Source code</title>
<link rel="icon" href="assets/mark.svg" type="image/svg+xml">
<link rel="stylesheet" href="style.css?v=2">
</head>
<body class="reader">
<main class="wrap">
<div class="head"><a class="textlink" href="index.html#architecture">← Back to the portfolio</a></div>
<div class="eyebrow">V-Phone &nbsp; / &nbsp; Source code</div>
<h1>Inside the pipeline</h1>
<p class="desc">Start with the ledger, then follow a payment through the export and the two revenue reports.</p>
"""
files={"ledger":["platform_data/ledger.py","platform_data/checkout.py"],"export":["platform_data/export.py"],
       "sql":["platform_data/daily.sql","platform_data/analytics.sql","platform_data/cohorts.sql"],"run":["platform_data/run.py"],
       "tests":["tests/test_pipeline.py"],"infra":[p.relative_to(ROOT).as_posix() for p in sorted((ROOT/"reference").glob("*.yaml"))]}
labels = {
    "ledger": ("Ledger", "How does a payment change the balance exactly once?"),
    "export": ("Export", "Which rows are safe to export?"),
    "sql": ("SQL", "When does a refund appear in each report?"),
    "run": ("Benchmark", "How can I reproduce the numbers?"),
    "tests": ("Tests", "What happens when a request fails or repeats?"),
    "infra": ("AWS design", "Which proposed resources have local templates?"),
}
toc = "".join(f'<a href="#{key}">{name}</a>' for key, (name, _) in labels.items())
body = f'<nav class="toc" aria-label="Source sections">{toc}</nav>'
for key, paths in files.items():
    name, question = labels[key]
    body += f'<section id="{key}"><h2>{question}</h2>'
    for path in paths:
        code = escape((ROOT/path).read_text())
        href = f"https://github.com/JBAndrew590/JBAndrew590.github.io/blob/main/{path}"
        body += (f'<div class="panel"><div class="row"><h3>{path}</h3>'
                 f'<a href="{href}" aria-label="View {path} on GitHub">GitHub ↗</a></div>'
                 f'<pre tabindex="0" aria-label="{path}"><code>{code}</code></pre></div>')
    body += '</section>'
(SITE/"source.html").write_text(header+body+'</main></body></html>\n')
