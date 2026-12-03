"""Report rendering: the JSON report is the canonical output; the
HTML page is a static, self-contained render of the same dict (no
JavaScript, no external assets) so it can be opened from disk, served
by any static host, or screenshotted for the demo.

The page is risk-first by design: the verdict table and the
impermanent-loss table come before everything else, fee income is
always shown as three labelled scenarios, and a "what this does NOT
model" box is part of every report.

Design: a light risk desk. The headline runs as an editorial lede
in large type; the longest window's outcome is a hairline verdict
band with the LP-vs-hold delta as the hero figure; every table is
hairline-only with small-caps headers and right-aligned tabular
numerals; verdicts are small tinted chips with the figure beside
them. No boxes, no shadows — paper, rules, and numbers.
"""

import html
import json


def to_json(report):
    return json.dumps(report, indent=2, ensure_ascii=False)


def _e(v):
    return html.escape(str(v))


def _pct(x):
    return "n/a" if x is None else f"{x:+.2f}%"


def _usd(x):
    return "n/a" if x is None else f"${x:,.2f}"


def _evidence_table(evidence):
    if not evidence:
        return ""
    rows = "".join(
        f"<tr><td>{_e(k)}</td><td>{_e(v)}</td></tr>" for k, v in evidence)
    return f"<table class='ev'>{rows}</table>"


def _verdict_band(report):
    """The longest window (h24) as a hairline band: LP end, hold
    end, and the delta as the hero figure with its verdict chip.
    Renders nothing when h24 has insufficient data."""
    r = report["windows"].get("h24") or {}
    if r.get("status") != "ok":
        return ""
    verdict = r.get("verdict", "")
    chipcls = "chip-good" if verdict.startswith("LP beats") \
        else "chip-bad"
    dcls = "delta-pos" if (r["vs_hold_usd"] or 0) >= 0 else "delta-neg"
    return f"""
  <div class="vband">
    <div class="vcell">
      <span class="lab">LP end · 24h (net of mid fees)</span>
      <b>{_usd(r['lp_net_usd'])}</b>
    </div>
    <div class="vcell">
      <span class="lab">Hold end · 24h</span>
      <b>{_usd(r['hold_end_usd'])}</b>
    </div>
    <div class="vcell vhero">
      <span class="lab">LP vs hold · 24h</span>
      <b class="{dcls}">{_usd(r['vs_hold_usd'])}</b>
      <span class="vpct">{_pct(r['vs_hold_pct_of_hold'])} vs hold</span>
      <span class="chip {chipcls}">{_e(verdict)}</span>
    </div>
  </div>"""


def render_html(report):
    p = report["pool"]
    size = report["position_size_usd"]
    wins = report["windows"]
    order = ["h1", "h6", "h24"]

    verdict_rows = ""
    il_rows = ""
    fee_rows = ""
    for w in order:
        r = wins[w]
        if r["status"] != "ok":
            verdict_rows += (
                f"<tr><td>{w}</td><td colspan='6' class='na'>"
                f"insufficient data — {_e(r.get('note', ''))}</td></tr>")
            il_rows += f"<tr><td>{w}</td><td class='na'>n/a</td>" \
                       f"<td class='na'>n/a</td></tr>"
            fee_rows += f"<tr><td>{w}</td><td colspan='3' class='na'>" \
                        f"insufficient data</td></tr>"
            continue
        verdict = r.get("verdict", "")
        chipcls = "chip-good" if verdict.startswith("LP beats") \
            else "chip-bad"
        rowcls = " class=\"summary-row\"" if w == "h24" else ""
        verdict_rows += f"""
        <tr{rowcls}>
          <td class="win">{w}</td>
          <td>{_pct(r['base_pct_usd'])}</td>
          <td>{_pct(r['quote_pct_usd'])}</td>
          <td>{r['pair_ratio_r']:.4f}</td>
          <td>{_usd(r['hold_end_usd'])}</td>
          <td>{_usd(r['lp_net_usd'])}</td>
          <td class="vcell-out"><span class="vs-usd">{_usd(r['vs_hold_usd'])}</span>
            <span class="vs-pct">({_pct(r['vs_hold_pct_of_hold'])} vs hold)</span><br>
            <span class="chip {chipcls}">{_e(verdict)}</span></td>
        </tr>"""
        il_rows += f"""
        <tr><td class="win">{w}</td><td>{r['pair_ratio_r']:.4f}</td>
          <td class="il">{r['il_pct']:.2f}%</td></tr>"""
        fees = r["fee_scenarios_usd"]
        fee_rows += f"""
        <tr><td class="win">{w}</td>
          <td>{_usd(fees.get('0.05%'))}</td>
          <td class="mid">{_usd(fees.get('0.25%'))} (mid — used in verdict)</td>
          <td>{_usd(fees.get('1.00%'))}</td></tr>"""

    flags = "".join(f"""
      <section class="note kind-{_e(f['kind'])}">
        <div class="note-head">
          <span class="tag">{_e(f['kind'])}</span>
          <h3>{_e(f['title'])}</h3>
        </div>
        <p>{_e(f['detail'])}</p>
        {_evidence_table(f['evidence'])}
      </section>""" for f in report["flags"])
    method = "".join(
        f"<li><span class='step-no'>{i:02d}</span>"
        f"<span class='step-tx'>{_e(m)}</span></li>"
        for i, m in enumerate(report["method"], 1))
    not_modelled = "".join(f"<li>{_e(m)}</li>"
                           for m in report["not_modelled"])
    sources = "".join(
        f"<tr><td>{_e(s.get('kind', ''))}</td>"
        f"<td class='url'>{_e(s.get('url', ''))}"
        f"{(' :: ' + _e(s['method'])) if s.get('method') else ''}</td>"
        f"<td>{_e(s.get('fetched_at_utc', ''))}"
        f"{' (cache)' if s.get('from_cache') else ''}</td></tr>"
        for s in report["sources"])
    age = ("n/a" if p["age_hours"] is None
           else f"{p['age_hours']:.1f}h (created {_e(p['created_at'])})")
    quote_notes = "<br>".join(
        f"Quote % source ({w}): {_e(wins[w]['quote_source'])}"
        for w in order if wins[w].get("quote_source"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PoolMath — LP reality check: {_e(p['name'])}</title>
<style>
  :root {{
    --paper: #faf9f6;
    --ink: #131a24;
    --body: #3d4654;
    --muted: #6f7785;
    --line: #e5e0d4;
    --line-strong: #c8c1ae;
    --accent: #0a6c5f;
    --good: #166534;
    --good-bg: #e2f2e6;
    --bad: #8a5a0b;
    --bad-bg: #f7ecd2;
    --il: #b45309;
  }}
  * {{ box-sizing: border-box; }}
  body {{ background: var(--paper); color: var(--ink);
    font-family: "Inter", "SF Pro Text", -apple-system,
    "Segoe UI", Roboto, "Noto Sans", "Helvetica Neue", Arial,
    sans-serif; margin: 0; padding: 44px 24px 72px;
    font-variant-numeric: tabular-nums; line-height: 1.55;
    -webkit-font-smoothing: antialiased; }}
  main {{ max-width: 940px; margin: 0 auto; }}
  .brandbar {{ display: flex; justify-content: space-between;
    align-items: baseline; gap: 16px; padding-bottom: 12px;
    border-bottom: 1px solid var(--line-strong); }}
  .brand {{ font-size: .78rem; font-weight: 800;
    letter-spacing: .22em; text-transform: uppercase; }}
  .brand i {{ color: var(--accent); font-style: normal; }}
  .brand-meta {{ color: var(--muted); font-size: .78rem;
    letter-spacing: .04em; white-space: nowrap; }}
  .lede {{ font-size: 1.92rem; font-weight: 680; letter-spacing: -.021em;
    line-height: 1.24; margin: 30px 0 14px; max-width: 24em; }}
  .sub {{ color: var(--muted); font-size: .88rem; line-height: 1.65; }}
  .sub b {{ color: var(--body); font-weight: 600; }}
  code {{ font-size: .84em; color: var(--body);
    font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
    word-break: break-all; }}
  h2 {{ font-size: .8rem; font-weight: 700; letter-spacing: .15em;
    text-transform: uppercase; color: var(--ink);
    margin: 48px 0 6px; }}
  h2 .h2-note {{ display: block; margin-top: 6px; font-size: .9rem;
    font-weight: 400; letter-spacing: 0; text-transform: none;
    color: var(--muted); line-height: 1.55; }}
  .vband {{ display: grid; grid-template-columns: 1fr 1fr 1.35fr;
    border-top: 2px solid var(--ink); border-bottom: 1px solid var(--line);
    margin: 26px 0 4px; }}
  .vband .vcell {{ padding: 18px 20px 16px 0; }}
  .vband .vcell + .vcell {{ border-left: 1px solid var(--line);
    padding-left: 20px; }}
  .vband .lab {{ display: block; color: var(--muted);
    font-size: .7rem; font-weight: 650; text-transform: uppercase;
    letter-spacing: .11em; margin-bottom: 7px; }}
  .vband b {{ font-size: 1.55rem; font-weight: 700;
    letter-spacing: -.015em; font-variant-numeric: tabular-nums; }}
  .vband .vhero b {{ font-size: 2.05rem; font-weight: 800;
    letter-spacing: -.02em; }}
  .delta-pos {{ color: var(--good); }}
  .delta-neg {{ color: #b3402e; }}
  .vband .vpct {{ color: var(--muted); font-size: .88rem;
    margin-left: 8px; }}
  .vband .chip {{ margin-left: 10px; vertical-align: 4px; }}
  .band {{ display: grid; grid-template-columns: repeat(4, 1fr);
    border-bottom: 1px solid var(--line); }}
  .band .stat {{ padding: 15px 18px 14px 0; }}
  .band .stat + .stat {{ border-left: 1px solid var(--line);
    padding-left: 18px; }}
  .band b {{ display: block; font-size: 1.18rem; font-weight: 680;
    margin-top: 5px; letter-spacing: -.01em;
    font-variant-numeric: tabular-nums; }}
  .band .lab {{ color: var(--muted); font-size: .7rem; font-weight: 650;
    text-transform: uppercase; letter-spacing: .11em; }}
  table.big {{ border-collapse: collapse; width: 100%;
    font-size: .93rem; font-variant-numeric: tabular-nums; }}
  table.big th, table.big td {{ border: 0;
    border-bottom: 1px solid var(--line); padding: 11px 10px;
    text-align: right; vertical-align: top; }}
  table.big th {{ color: var(--muted); font-weight: 650;
    font-size: .7rem; text-transform: uppercase;
    letter-spacing: .11em; border-bottom: 1px solid var(--line-strong);
    white-space: nowrap; padding-top: 14px; }}
  table.big td:first-child, table.big th:first-child {{
    text-align: left; padding-left: 0; }}
  table.big td:last-child, table.big th:last-child {{
    padding-right: 0; }}
  td.win {{ font-weight: 700; color: var(--ink); }}
  .vs-usd {{ display: block; font-size: 1.16rem; font-weight: 750;
    letter-spacing: -.01em; line-height: 1.25; }}
  td.good .vs-usd {{ color: var(--good); }}
  td.bad .vs-usd {{ color: #b3402e; }}
  .vs-pct {{ color: var(--muted); font-size: .84rem; }}
  table.big tr.summary-row td {{ border-top: 2px solid var(--ink);
    border-bottom: 0; padding-top: 14px; }}
  table.big tr.summary-row .vs-usd {{ font-size: 1.3rem; }}
  td.il {{ color: var(--il); font-weight: 700; }}
  td.mid {{ font-weight: 600; }}
  td.na {{ color: var(--muted); text-align: left; }}
  .chip {{ display: inline-block; padding: 3px 10px;
    border-radius: 999px; font-size: .76rem; font-weight: 650;
    line-height: 1.45; white-space: nowrap; }}
  .chip-good {{ background: var(--good-bg); color: var(--good); }}
  .chip-bad {{ background: var(--bad-bg); color: var(--bad); }}
  .note {{ padding: 18px 0 14px; border-top: 1px solid var(--line); }}
  .note-head {{ display: flex; align-items: center; gap: 12px;
    margin-bottom: 7px; }}
  .note h3 {{ margin: 0; font-size: 1rem; font-weight: 650; }}
  .tag {{ flex: none; font-size: .66rem; font-weight: 750;
    letter-spacing: .13em; text-transform: uppercase;
    padding: 3px 8px; border-radius: 5px; color: var(--muted);
    border: 1px solid var(--line-strong); }}
  .kind-flag .tag {{ color: var(--bad); border-color: #e3cf9e;
    background: #fdf6e0; }}
  .kind-caveat .tag {{ color: var(--il); border-color: #ecc9a3;
    background: #fdf1e2; }}
  .kind-onchain .tag {{ color: var(--accent); border-color: #bcdcd5;
    background: #e9f4f1; }}
  .note p {{ margin: 0 0 10px; line-height: 1.62; color: var(--body);
    font-size: .95rem; max-width: 62em; }}
  .notmodel {{ background: #fdf6e0; border: 1px solid #ecdcab;
    border-radius: 12px; padding: 6px 24px 14px; margin: 36px 0 0; }}
  .notmodel h2 {{ color: var(--bad); }}
  .notmodel ul {{ color: #57430d; }}
  table.ev, table.src {{ border-collapse: collapse; width: 100%;
    font-size: .87rem; font-variant-numeric: tabular-nums; }}
  table.ev td, table.src td {{ border: 0;
    border-top: 1px solid var(--line); padding: 7px 8px;
    vertical-align: top; line-height: 1.5; }}
  table.ev td:first-child {{ color: var(--muted); width: 42%;
    padding-left: 0; }}
  table.ev td:last-child, table.src td:last-child {{
    padding-right: 0; }}
  table.src td:first-child {{ color: var(--muted); padding-left: 0;
    white-space: nowrap; }}
  td.url {{ word-break: break-all; color: var(--accent);
    font-size: .8rem; }}
  ul {{ line-height: 1.65; color: var(--body); padding-left: 1.2rem;
    margin: 8px 0; }}
  li {{ margin: 5px 0; }}
  ul.steps {{ list-style: none; padding-left: 0; margin: 4px 0; }}
  ul.steps li {{ display: flex; gap: 18px; align-items: baseline;
    padding: 12px 0; margin: 0; border-top: 1px solid var(--line); }}
  ul.steps li:first-child {{ border-top: 0; }}
  .step-no {{ flex: none; width: 2.2em; font-size: 1.3rem;
    font-weight: 800; letter-spacing: -.01em; color: var(--accent);
    font-variant-numeric: tabular-nums; line-height: 1; }}
  .step-tx {{ line-height: 1.6; }}
  footer {{ margin-top: 48px; color: var(--muted); font-size: .85rem;
    border-top: 1px solid var(--line-strong); padding-top: 16px;
    line-height: 1.65; }}
  a {{ color: var(--accent); }}
  @media (max-width: 720px) {{
    body {{ padding: 28px 15px 52px; }}
    .lede {{ font-size: 1.5rem; }}
    .vband {{ grid-template-columns: 1fr 1fr; }}
    .vband .vhero {{ grid-column: 1 / -1; border-left: 0;
      padding-left: 0; border-top: 1px solid var(--line); }}
    .band {{ grid-template-columns: repeat(2, 1fr); }}
    .band .stat:nth-child(odd) {{ border-left: 0; padding-left: 0; }}
    .brand-meta {{ display: none; }}
  }}
</style>
</head>
<body>
<main>
  <div class="brandbar">
    <div class="brand">Pool<i>Math</i></div>
    <div class="brand-meta">LP reality check · Solana</div>
  </div>

  <div class="lede">{_e(report['headline'])}</div>
  <div class="sub">Pool <b>{_e(p['name'])}</b> on {_e(p['dex'])} ·
    pool <code>{_e(p['address'])}</code><br>
    base {_e(p['base_label'])} <code>{_e(p['base_mint'])}</code> ·
    quote {_e(p['quote_label'])} <code>{_e(p['quote_mint'])}</code><br>
    pool age {age} · generated {_e(report['generated_at_utc'])} UTC</div>
  {_verdict_band(report)}
  <div class="band">
    <div class="stat"><span class="lab">Hypothetical position</span>
      <b>{_usd(size)}</b></div>
    <div class="stat"><span class="lab">Pool reserve</span>
      <b>{_usd(p['reserve_usd'])}</b></div>
    <div class="stat"><span class="lab">Base price (now)</span>
      <b>{_usd(p['price_usd'])}</b></div>
    <div class="stat"><span class="lab">Pool age</span>
      <b style="font-size:1rem">{age}</b></div>
  </div>

  <h2>Verdict per window — LP (incl. mid-scenario fees) vs holding</h2>
  <div class="table-wrap"><table class="big">
    <tr><th>Window</th><th>Base % (USD)</th><th>Quote % (USD)</th>
      <th>Pair ratio r</th><th>Hold end</th><th>LP end (net)</th>
      <th>LP vs hold</th></tr>
    {verdict_rows}
  </table></div>
  <p class="sub">{_e(report['coverage_note'])}
  {_e(report['pool_source_note'])}<br>{quote_notes}</p>

  <h2>Impermanent loss by window (constant-product, endpoints only)</h2>
  <div class="table-wrap"><table class="big">
    <tr><th>Window</th><th>Pair ratio r</th><th>IL %</th></tr>
    {il_rows}
  </table></div>

  <h2>Fee income scenarios — scenarios, not pool facts
    <span class="h2-note">The pool's real fee tier is not in the
    CoinGecko API. These three labelled scenarios apply the formula
    volume × fee rate × position / (reserve + position) to this
    pool's actual window volume.</span></h2>
  <div class="table-wrap"><table class="big">
    <tr><th>Window</th><th>0.05% fee tier</th><th>0.25% fee tier</th>
      <th>1.00% fee tier</th></tr>
    {fee_rows}
  </table></div>

  <h2>Risk flags &amp; caveats</h2>
  {flags}

  <div class="notmodel">
    <h2>What this does NOT model</h2>
    <ul>{not_modelled}</ul>
  </div>

  <h2>Methodology (declared)</h2>
  <ul class="steps">{method}</ul>

  <h2>Sources &amp; provenance</h2>
  <p class="sub">Every figure above comes from one of these fetches.
  Nothing else was used.</p>
  <div class="table-wrap"><table class="src">{sources}</table></div>

  <footer>
    Data from CoinGecko API. Onchain facts read from a public Solana
    RPC. PoolMath backtests a hypothetical position from fetched pool
    aggregates only; it is not financial advice, holds no keys, signs
    nothing, and moves no funds.<br>
    Built for the Long Tail hackathon (CoinGecko API × Superteam
    Earn), Trading &amp; Financial Markets track.
  </footer>
</main>
</body>
</html>
"""
