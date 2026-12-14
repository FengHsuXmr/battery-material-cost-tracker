"""產生互動式看盤介面 reports/dashboard.html（單一檔案，可離線開啟）。

用法：python dashboard.py   （需先執行 fetch.py；有 LME 資料時會一併顯示）
圖表元件：TradingView Lightweight Charts（Apache-2.0，見 vendor/）
"""
import json
from pathlib import Path

import pandas as pd

from config import COMMODITIES, LME_METALS
from europe import china_ex_vat_usd
from model import DATA_DIR, alerts, cost_index, load_prices
import quotes as qc

ROOT = Path(__file__).parent
OUT = ROOT / "reports" / "dashboard.html"
LIB = ROOT / "vendor" / "lightweight-charts.standalone.production.js"


def _d(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def candles(df: pd.DataFrame) -> list:
    out = []
    for r in df.itertuples():
        o, h, l, c = r.open, r.high, r.low, r.close
        if not (o and h and l):  # 少數早期資料缺開高低，以收盤價補
            o = h = l = c
        out.append({"time": _d(r.date), "open": o, "high": h, "low": l, "close": c,
                    "volume": float(getattr(r, "volume", 0) or 0)})
    return out


def line(s: pd.Series, digits: int = 2) -> list:
    s = s.dropna()
    return [{"time": _d(t), "value": round(float(v), digits)} for t, v in s.items()]


def build_payload() -> dict:
    instruments = []
    for key, info in COMMODITIES.items():
        df = pd.read_csv(DATA_DIR / f"{key}.csv", parse_dates=["date"])
        instruments.append({
            "id": key, "name": info["name"], "group": "中國期貨", "unit": "人民幣/噸（含稅）",
            "source": f"{info['exchange']} {info['symbol']} 主力連續", "type": "candle",
            "decimals": 0, "data": candles(df),
        })

    fx = pd.read_csv(DATA_DIR / "fx.csv", parse_dates=["date"]).set_index("date")
    for key, info in LME_METALS.items():
        path = DATA_DIR / f"lme_{key}.csv"
        if not path.exists():
            continue
        lme = pd.read_csv(path, parse_dates=["date"]).set_index("date")["cash"]
        cn = pd.read_csv(DATA_DIR / f"{key}.csv", parse_dates=["date"]).set_index("date")["close"]
        cn_usd = china_ex_vat_usd(cn, fx["CNY"]).reindex(lme.index).ffill()
        instruments.append({
            "id": f"lme_{key}", "name": f"LME {info['name']}", "group": "LME 國際價",
            "unit": "美元/噸", "source": "LME 現貨結算價（Westmetall）", "type": "line",
            "decimals": 1, "data": line(lme, 1),
            "compare": {"name": "中國價（未稅換算）", "data": line(cn_usd, 1)},
        })

    prices = load_prices()
    cell, _ = cost_index(prices)
    instruments.append({
        "id": "cell_index", "name": "電芯材料成本指數", "group": "指數", "unit": "基期 = 100",
        "source": "示意成本結構 × 原物料價格", "type": "baseline", "decimals": 2,
        "data": line(cell, 2),
    })
    for code, name in [("CNY", "美元/人民幣"), ("EUR", "美元/歐元")]:
        instruments.append({
            "id": f"fx_{code}", "name": name, "group": "匯率", "unit": f"1 USD = ? {code}",
            "source": "歐洲央行參考匯率", "type": "line", "decimals": 4,
            "data": line(fx[code], 4),
        })

    quote_summary = None
    if (DATA_DIR / "quotes.csv").exists() and (DATA_DIR / "parts.csv").exists():
        checks, qseries = qc.analyse()
        today = qc.today_view(checks, qseries).set_index("料號")
        high = today[today["判定"] == "偏高"]
        quote_summary = {"high": int(len(high)), "saving": round(float(high["年化差額"].sum()))}
        for no, sr in qseries.items():
            part, t = sr["part"], today.loc[no]
            hist = checks[checks["料號"] == no].sort_values("日期")
            instruments.append({
                "id": f"q_{no}", "name": part.name, "group": "報價檢核（模擬資料）",
                "unit": f"USD/{part.unit}", "source": f"{part.supplier}・{no}・{part.spec}",
                "type": "quote", "decimals": 4, "data": line(sr["should"], 4),
                "quote": line(sr["quote"], 4),
                "marks": [{"time": _d(r["日期"]), "dev": round(r["偏離"], 4), "judge": r["判定"]}
                          for _, r in hist.iterrows()],
                "exposure": {COMMODITIES[c]["name"]: w for c, w in sr["exposure"].items()},
                "summary": {"quote": t["現行報價"], "fair": round(t["今日合理價"], 4), "dev": round(t["偏離"], 4),
                            "judge": t["判定"], "advice": qc.advice(t), "gap": round(float(t["年化差額"])),
                            "drift": round(t["報價後原料推動"], 4), "qdate": _d(t["報價日"]),
                            "qty": int(part.annual_qty)},
                "table": [{"date": _d(r["日期"]), "quote": r["報價"], "fair": round(r["合理價"], 4),
                           "dev": round(r["偏離"], 4), "judge": r["判定"]} for _, r in hist.iterrows()],
            })

    return {
        "quoteSummary": quote_summary,
        "asOf": _d(prices.index[-1]),
        "alerts": [{"name": n, "chg": round(c, 4)} for n, c in alerts(prices)],
        "instruments": instruments,
    }


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>電池原物料看盤</title>
<style>
  :root {
    --bg:#131722; --panel:#1e222d; --line:#2a2e39; --text:#d1d4dc; --muted:#787b86;
    --up:#f23645; --down:#089981; --accent:#2962ff; --cmp:#ff9800;
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text); height:100vh; display:flex; flex-direction:column;
         font:13px -apple-system, BlinkMacSystemFont, "PingFang TC", "Microsoft JhengHei", "Noto Sans TC", sans-serif; }
  header { display:flex; align-items:center; gap:16px; padding:10px 16px; border-bottom:1px solid var(--line); }
  header h1 { font-size:15px; margin:0; font-weight:600; }
  header .asof { color:var(--muted); }
  header .alerts { margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }
  .chip { padding:3px 8px; border-radius:4px; background:var(--panel); font-size:12px; }
  main { flex:1; display:flex; min-height:0; }
  aside { width:250px; border-right:1px solid var(--line); overflow-y:auto; }
  .grp { padding:12px 14px 4px; color:var(--muted); font-size:11px; letter-spacing:.05em; }
  .row { display:grid; grid-template-columns:1fr auto; gap:2px 8px; padding:7px 14px; cursor:pointer; border-left:3px solid transparent; }
  .row:hover { background:var(--panel); }
  .row.active { background:var(--panel); border-left-color:var(--accent); }
  .row .nm { font-weight:500; }
  .row .px { text-align:right; font-variant-numeric:tabular-nums; }
  .row .ch { grid-column:2; text-align:right; font-size:12px; font-variant-numeric:tabular-nums; }
  .up { color:var(--up); } .down { color:var(--down); } .flat { color:var(--muted); }
  section { flex:1; display:flex; flex-direction:column; min-width:0; }
  .toolbar { display:flex; align-items:center; gap:4px; padding:8px 12px; border-bottom:1px solid var(--line); }
  .toolbar button { background:none; border:0; color:var(--muted); padding:4px 9px; border-radius:4px; cursor:pointer; font:inherit; }
  .toolbar button:hover { background:var(--panel); color:var(--text); }
  .toolbar button.on { color:var(--text); background:var(--panel); }
  .toolbar .sep { width:1px; height:18px; background:var(--line); margin:0 6px; }
  .wrap { position:relative; flex:1; min-height:0; }
  #chart { position:absolute; inset:0; }
  .legend { position:absolute; top:10px; left:12px; z-index:3; pointer-events:none; line-height:1.7; }
  .legend .t { font-size:15px; font-weight:600; }
  .legend .t small { color:var(--muted); font-weight:400; font-size:12px; margin-left:6px; }
  .legend .v { font-variant-numeric:tabular-nums; }
  .legend .v b { color:var(--muted); font-weight:400; margin-right:3px; }
  .legend .v span { margin-right:12px; }
  #qpanel { display:none; border-top:1px solid var(--line); max-height:230px; overflow-y:auto; padding:10px 16px; }
  #qpanel .sum { display:flex; gap:22px; flex-wrap:wrap; margin-bottom:8px; font-variant-numeric:tabular-nums; }
  #qpanel .sum b { color:var(--muted); font-weight:400; margin-right:4px; }
  #qpanel .adv { padding:6px 10px; border-radius:4px; background:var(--panel); margin-bottom:8px; }
  #qpanel table { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }
  #qpanel th, #qpanel td { padding:4px 8px; text-align:right; border-bottom:1px solid var(--line); }
  #qpanel th:first-child, #qpanel td:first-child { text-align:left; }
  #qpanel th { color:var(--muted); font-weight:400; position:sticky; top:-10px; background:var(--bg); }
  #qpanel tr.hl td { background:var(--panel); }
  .j-偏高 { color:var(--up); } .j-偏低 { color:#ffb74d; } .j-合理 { color:var(--muted); }
  footer { padding:6px 16px; color:var(--muted); font-size:11px; border-top:1px solid var(--line); }
</style>
</head>
<body>
<header>
  <h1>電池原物料看盤</h1><span class="asof" id="asof"></span>
  <div class="alerts" id="alerts"></div>
</header>
<main>
  <aside id="list"></aside>
  <section>
    <div class="toolbar">
      <button data-r="1M">1月</button><button data-r="3M">3月</button><button data-r="6M">6月</button>
      <button data-r="YTD">今年</button><button data-r="1Y" class="on">1年</button><button data-r="3Y">3年</button>
      <button data-r="ALL">全部</button>
      <span class="sep"></span>
      <button id="btnType">K線</button>
      <button id="btnCmp">對照中國價</button>
    </div>
    <div class="wrap"><div id="chart"></div><div class="legend" id="legend"></div></div>
    <div id="qpanel"></div>
  </section>
</main>
<footer>漲跌顏色採台灣慣例（紅漲綠跌）。成本指數為示意成本結構推估；報價檢核的料件、供應商與報價皆為模擬資料。資料僅供個人研究。</footer>

<script>__LIB__</script>
<script>
const P = __DATA__;
const LC = LightweightCharts;
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const UP = css('--up'), DOWN = css('--down');
const WK = ['日','一','二','三','四','五','六'];

const fmt = (v, d) => v == null ? '—' : v.toLocaleString('zh-TW', {minimumFractionDigits:d, maximumFractionDigits:d});
const pct = v => (v > 0 ? '+' : '') + (v * 100).toFixed(2) + '%';
const cls = v => v > 0 ? 'up' : v < 0 ? 'down' : 'flat';
const val = p => p.close ?? p.value;
const key = t => typeof t === 'string' ? t
  : typeof t === 'object' ? `${t.year}-${String(t.month).padStart(2,'0')}-${String(t.day).padStart(2,'0')}`
  : new Date(t * 1000).toISOString().slice(0, 10);

// 預先建立「日期 → 索引」以便查前一日價格
P.instruments.forEach(s => {
  s.idx = new Map(s.data.map((p, i) => [p.time, i]));
  if (s.compare) s.compare.idx = new Map(s.compare.data.map((p, i) => [p.time, i]));
  if (s.quote) { s.qidx = new Map(s.quote.map((p, i) => [p.time, i])); s.markIdx = new Map(s.marks.map(m => [m.time, m])); }
});

document.getElementById('asof').textContent = `資料日期 ${P.asOf}`;
const QS = P.quoteSummary;
const qchip = QS ? `<span class="chip">報價偏高 <span class="up">${QS.high}</span> 項・潛在年節省 USD ${fmt(QS.saving,0)}</span>` : '';
document.getElementById('alerts').innerHTML = qchip + (P.alerts.length
  ? P.alerts.map(a => `<span class="chip">⚠ ${a.name} 近20日 <span class="${cls(a.chg)}">${pct(a.chg)}</span></span>`).join('')
  : '<span class="chip">無警示</span>');

// 左側清單
const list = document.getElementById('list');
let lastGroup = '';
P.instruments.forEach(s => {
  if (s.group !== lastGroup) { list.insertAdjacentHTML('beforeend', `<div class="grp">${s.group}</div>`); lastGroup = s.group; }
  if (s.type === 'quote') {
    const m = s.summary;
    list.insertAdjacentHTML('beforeend',
      `<div class="row" data-id="${s.id}"><span class="nm">${s.name}</span><span class="px">${fmt(m.quote, s.decimals)}</span>
       <span class="ch j-${m.judge}">${m.judge} ${pct(m.dev)}</span></div>`);
    return;
  }
  const n = s.data.length, last = val(s.data[n-1]), prev = val(s.data[n-2]);
  const ch = last / prev - 1;
  list.insertAdjacentHTML('beforeend',
    `<div class="row" data-id="${s.id}"><span class="nm">${s.name}</span><span class="px">${fmt(last, s.decimals)}</span>
     <span class="ch ${cls(ch)}">${pct(ch)}</span></div>`);
});

// 圖表
const el = document.getElementById('chart');
const chart = LC.createChart(el, {
  autoSize: true,
  layout: { background:{ color: css('--bg') }, textColor: css('--muted'), fontSize: 12,
            fontFamily: getComputedStyle(document.body).fontFamily },
  grid: { vertLines:{ color: css('--line') }, horzLines:{ color: css('--line') } },
  crosshair: { mode: LC.CrosshairMode.Normal,
    vertLine:{ color:'#9598a1', labelBackgroundColor:'#363a45' },
    horzLine:{ color:'#9598a1', labelBackgroundColor:'#363a45' } },
  rightPriceScale: { borderColor: css('--line') },
  timeScale: { borderColor: css('--line'), rightOffset: 4 },
  localization: { locale:'zh-TW', dateFormat:'yyyy-MM-dd' },
});

let cur = null, series = [], mainS = null, cmpS = null, volS = null, qS = null, hlRow = null;
let asLine = false, showCmp = true, range = '1Y';

function clear() { series.forEach(s => chart.removeSeries(s)); series = []; mainS = cmpS = volS = qS = null; }

function load(id) {
  cur = P.instruments.find(s => s.id === id);
  document.querySelectorAll('.row').forEach(r => r.classList.toggle('active', r.dataset.id === id));
  clear();
  const pf = { type:'price', precision: cur.decimals, minMove: Math.pow(10, -cur.decimals) };
  const candle = cur.type === 'candle' && !asLine;

  if (candle) {
    mainS = chart.addSeries(LC.CandlestickSeries, { upColor:UP, downColor:DOWN, borderUpColor:UP, borderDownColor:DOWN,
      wickUpColor:UP, wickDownColor:DOWN, priceFormat: pf });
    mainS.setData(cur.data);
  } else if (cur.type === 'baseline') {
    mainS = chart.addSeries(LC.BaselineSeries, { baseValue:{ type:'price', price:100 },
      topLineColor:UP, topFillColor1:'rgba(242,54,69,.28)', topFillColor2:'rgba(242,54,69,.04)',
      bottomLineColor:DOWN, bottomFillColor1:'rgba(8,153,129,.04)', bottomFillColor2:'rgba(8,153,129,.28)',
      lineWidth:2, priceFormat: pf });
    mainS.setData(cur.data);
    mainS.createPriceLine({ price:100, color:'#787b86', lineStyle: LC.LineStyle.Dashed, lineWidth:1, title:'基期' });
  } else if (cur.type === 'quote') {
    mainS = chart.addSeries(LC.LineSeries, { color: css('--accent'), lineWidth:2, priceFormat: pf, title:'合理價' });
    mainS.setData(cur.data);
    qS = chart.addSeries(LC.LineSeries, { color: css('--cmp'), lineWidth:2, lineType: LC.LineType.WithSteps, priceFormat: pf, title:'報價' });
    qS.setData(cur.quote);
    const mc = { '偏高': UP, '偏低': '#ffb74d', '合理': '#9598a1' };
    LC.createSeriesMarkers(qS, cur.marks.map(m => ({ time:m.time, position:'aboveBar', shape:'circle',
      color: mc[m.judge], text: pct(m.dev) })));
    series.push(qS);
  } else {
    mainS = chart.addSeries(LC.LineSeries, { color: css('--accent'), lineWidth:2, priceFormat: pf });
    mainS.setData(cur.data.map(p => ({ time:p.time, value: val(p) })));
  }
  series.push(mainS);
  panel();

  if (cur.type === 'candle') {
    volS = chart.addSeries(LC.HistogramSeries, { priceFormat:{ type:'volume' }, priceScaleId:'vol', lastValueVisible:false, priceLineVisible:false });
    chart.priceScale('vol').applyOptions({ scaleMargins:{ top:0.82, bottom:0 } });
    volS.setData(cur.data.map(p => ({ time:p.time, value:p.volume,
      color: p.close >= p.open ? 'rgba(242,54,69,.35)' : 'rgba(8,153,129,.35)' })));
    mainS.priceScale().applyOptions({ scaleMargins:{ top:0.08, bottom:0.22 } });
    series.push(volS);
  } else {
    mainS.priceScale().applyOptions({ scaleMargins:{ top:0.12, bottom:0.08 } });
  }

  if (cur.compare && showCmp) {
    cmpS = chart.addSeries(LC.LineSeries, { color: css('--cmp'), lineWidth:2, priceFormat: pf, lineStyle: LC.LineStyle.Solid });
    cmpS.setData(cur.compare.data);
    series.push(cmpS);
  }

  const bt = document.getElementById('btnType');
  bt.style.display = cur.type === 'candle' ? '' : 'none';
  bt.textContent = asLine ? '折線' : 'K線';
  const bc = document.getElementById('btnCmp');
  bc.style.display = cur.compare ? '' : 'none';
  bc.classList.toggle('on', showCmp);

  setRange(range);
  legend(null);
}

function setRange(r) {
  range = r;
  document.querySelectorAll('[data-r]').forEach(b => b.classList.toggle('on', b.dataset.r === r));
  const d = cur.data, last = new Date(d[d.length-1].time);
  if (r === 'ALL') { chart.timeScale().fitContent(); return; }
  const from = new Date(last);
  if (r === 'YTD') from.setMonth(0, 1);
  else { const m = { '1M':1, '3M':3, '6M':6, '1Y':12, '3Y':36 }[r]; from.setMonth(from.getMonth() - m); }
  chart.timeScale().setVisibleRange({ from: from.toISOString().slice(0,10), to: d[d.length-1].time });
}

// 十字線：顯示游標所在日期的精確價格
function legend(param) {
  const box = document.getElementById('legend');
  let t = param && param.time ? key(param.time) : cur.data[cur.data.length-1].time;
  let i = cur.idx.get(t);
  if (i === undefined) { box.innerHTML = head(t); return; }
  if (cur.type === 'quote') { box.innerHTML = qlegend(t, i); return; }
  const p = cur.data[i], prev = i > 0 ? cur.data[i-1] : null, d = cur.decimals;
  const c = val(p), ch = prev ? c - val(prev) : 0, chp = prev ? c / val(prev) - 1 : 0;
  let html = head(t) + '<div class="v">';
  if (cur.type === 'candle') {
    const k = cls(p.close - p.open);
    html += `<span><b>開</b><span class="${k}">${fmt(p.open,d)}</span></span><span><b>高</b><span class="${k}">${fmt(p.high,d)}</span></span>`
         + `<span><b>低</b><span class="${k}">${fmt(p.low,d)}</span></span><span><b>收</b><span class="${k}">${fmt(p.close,d)}</span></span>`;
  } else {
    html += `<span><b>${cur.type === 'baseline' ? '指數' : '價格'}</b>${fmt(c,d)}</span>`;
  }
  html += `<span class="${cls(ch)}">${ch > 0 ? '+' : ''}${fmt(ch,d)}（${pct(chp)}）</span>`;
  if (cur.type === 'candle' && p.volume) html += `<span><b>量</b>${fmt(p.volume,0)}</span>`;
  html += '</div>';
  if (cmpS) {
    const j = cur.compare.idx.get(t);
    if (j !== undefined) {
      const q = cur.compare.data[j].value, spread = c / q - 1;
      html += `<div class="v"><span><b style="color:var(--cmp)">●</b>${cur.compare.name} ${fmt(q,d)}</span>`
            + `<span><b>${cur.name.replace('LME ','LME')}比中國</b><span class="${cls(spread)}">${pct(spread)}</span></span></div>`;
    }
  }
  box.innerHTML = html;
}
function qlegend(t, i) {
  const d = cur.decimals, fair = cur.data[i].value, qi = cur.qidx.get(t);
  let html = head(t) + '<div class="v">';
  html += `<span><b style="color:var(--accent)">●</b>合理價 ${fmt(fair,d)}</span>`;
  if (qi !== undefined) {
    const q = cur.quote[qi].value, dev = q / fair - 1, j = dev > 0.05 ? '偏高' : dev < -0.05 ? '偏低' : '合理';
    html += `<span><b style="color:var(--cmp)">●</b>有效報價 ${fmt(q,d)}</span>`
          + `<span><b>偏離</b><span class="j-${j}">${pct(dev)}（${j}）</span></span>`;
  }
  html += '</div>';
  const m = cur.markIdx.get(t);
  if (m) html += `<div class="v"><span>📌 本日報價，報價當下偏離 <span class="j-${m.judge}">${pct(m.dev)}</span></span></div>`;
  html += `<div class="v"><span><b>原料曝險</b>${Object.entries(cur.exposure).map(([k,w]) => `${k} ${(w*100).toFixed(0)}%`).join('、')}</span></div>`;
  // 表格同步標示
  if (hlRow) hlRow.classList.remove('hl');
  hlRow = document.querySelector(`#qpanel tr[data-t="${t}"]`);
  if (hlRow) hlRow.classList.add('hl');
  return html;
}
function panel() {
  const el = document.getElementById('qpanel');
  if (cur.type !== 'quote') { el.style.display = 'none'; return; }
  const m = cur.summary, d = cur.decimals;
  el.style.display = 'block';
  el.innerHTML = `<div class="sum">
      <span><b>現行報價</b>${fmt(m.quote,d)}（${m.qdate}）</span>
      <span><b>今日合理價</b>${fmt(m.fair,d)}</span>
      <span><b>偏離</b><span class="j-${m.judge}">${pct(m.dev)} ${m.judge}</span></span>
      <span><b>報價後原料推動</b><span class="${cls(m.drift)}">${pct(m.drift)}</span></span>
      <span><b>年用量</b>${fmt(m.qty,0)}</span>
      <span><b>年化差額</b><span class="${cls(m.gap)}">USD ${fmt(m.gap,0)}</span></span></div>
    ${m.advice !== '—' ? `<div class="adv">💡 ${m.advice}</div>` : ''}
    <table><thead><tr><th>報價日</th><th>報價</th><th>當日合理價</th><th>偏離</th><th>判定</th></tr></thead><tbody>
    ${cur.table.slice().reverse().map(r => `<tr data-t="${r.date}"><td>${r.date}</td><td>${fmt(r.quote,d)}</td><td>${fmt(r.fair,d)}</td>
      <td class="j-${r.judge}">${pct(r.dev)}</td><td class="j-${r.judge}">${r.judge}</td></tr>`).join('')}
    </tbody></table>`;
}
function head(t) {
  const w = WK[new Date(t + 'T00:00:00').getDay()];
  return `<div class="t">${cur.name}<small>${cur.unit}・${cur.source}</small></div>`
       + `<div class="v"><span><b>日期</b>${t}（${w}）</span></div>`;
}
chart.subscribeCrosshairMove(p => legend(p && p.point ? p : null));

// 互動
list.addEventListener('click', e => { const r = e.target.closest('.row'); if (r) load(r.dataset.id); });
document.querySelectorAll('[data-r]').forEach(b => b.addEventListener('click', () => setRange(b.dataset.r)));
document.getElementById('btnType').addEventListener('click', () => { asLine = !asLine; load(cur.id); });
document.getElementById('btnCmp').addEventListener('click', () => { showCmp = !showCmp; load(cur.id); });
document.addEventListener('keydown', e => {
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  const ids = P.instruments.map(s => s.id), i = ids.indexOf(cur.id);
  load(ids[(i + (e.key === 'ArrowDown' ? 1 : ids.length - 1)) % ids.length]); e.preventDefault();
});

load(P.instruments[0].id);
</script>
</body>
</html>
"""


def main() -> None:
    payload = build_payload()
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", data).replace("__LIB__", LIB.read_text(encoding="utf-8"))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"✔ {OUT.relative_to(ROOT)}  ({OUT.stat().st_size / 1e6:.1f} MB，{len(payload['instruments'])} 個商品)")


if __name__ == "__main__":
    main()
