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
header="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>V-Phone · Source code</title><link rel="stylesheet" href="style.css">
<style>h1,h2{font-size:clamp(20px,4vw,30px);overflow-wrap:anywhere;margin:40px 0 15px}pre{overflow:auto;padding:21px;font:14px/1.6 var(--mono);color:#bed6ff}a{color:var(--blue)}.wrap{padding-bottom:40px}.toc{display:flex;flex-wrap:wrap;gap:15px}</style>
<main class="wrap"><div class="head"><a href="index.html#architecture">← Return to the architecture</a></div><div class="eyebrow">V-Phone</div><h1>Read the implementation</h1>"""
files={"ledger":["platform_data/ledger.py","platform_data/checkout.py"],"export":["platform_data/export.py"],
       "sql":["platform_data/daily.sql","platform_data/analytics.sql","platform_data/cohorts.sql"],"run":["platform_data/run.py"],
       "tests":["tests/test_pipeline.py"],"infra":[p.relative_to(ROOT).as_posix() for p in sorted((ROOT/"reference").glob("*.yaml"))]}
body='<div class="toc">'+''.join(f'<a href="#{k}">{k.upper()}</a>' for k in files)+'</div>'
for key, paths in files.items():
    body+=f'<section id="{key}">'
    for p in paths:
        body+=f'<h2>{p}</h2><pre class="panel" tabindex="0"><code>{escape((ROOT/p).read_text())}</code></pre>'
    body+='</section>'
(SITE/"source.html").write_text(header+body+'</main></html>\n')
