"""Compact self-contained Interactive Message Widget (Bot API 10.4+) for UZCURRENCY."""
from __future__ import annotations

import json
from typing import Any, Dict, List

from sqlalchemy import desc
from sqlalchemy.orm import Session

from database.models import Currency, ExchangeRate, RateHistory

WIDGET_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:var(--tg-theme-bg-color,#0b1324);--card:var(--tg-theme-secondary-bg-color,#13203b);--tx:var(--tg-theme-text-color,#f8fafc);--hint:var(--tg-theme-hint-color,#94a3b8);--btn:var(--tg-theme-button-color,#3b82f6);--btx:var(--tg-theme-button-text-color,#fff);--ok:#10b981;--bad:#ef4444}
*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif}
body{background:var(--bg);color:var(--tx);padding:10px;font-size:13px}
.hdr{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
.ttl{font-weight:700;font-size:14px}.sub{font-size:11px;color:var(--hint)}
.tabs{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;margin-bottom:8px}
.tab{background:var(--card);color:var(--hint);border:0;border-radius:8px;padding:6px 2px;font-size:11px;cursor:pointer;font-weight:600}
.tab.on{background:var(--btn);color:var(--btx)}
.box{background:var(--card);border-radius:12px;padding:10px}
.row{display:flex;gap:6px;align-items:center;margin-bottom:8px}
input,select{background:var(--bg);color:var(--tx);border:1px solid rgba(148,163,184,.25);border-radius:8px;padding:7px;font-size:13px;width:100%}
.swp{background:var(--btn);color:var(--btx);border:0;border-radius:8px;padding:7px 10px;cursor:pointer;font-weight:700}
.res{font-size:18px;font-weight:800;color:var(--ok);margin:4px 0}
.list{max-height:190px;overflow-y:auto}
.item{display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid rgba(148,163,184,.12)}
.up{color:var(--ok);font-size:11px}.dn{color:var(--bad);font-size:11px}
.btn{background:var(--btn);color:var(--btx);border:0;border-radius:8px;padding:7px 10px;cursor:pointer;font-weight:600;width:100%;margin-top:6px}
.msg{font-size:11px;color:var(--ok);margin-top:6px;min-height:14px}
svg{width:100%;height:110px;display:block}
</style></head><body>
<div class="hdr"><div><div class="ttl">UZCURRENCY</div><div class="sub" id="dt">CBU rasmiy</div></div><div class="sub" id="cnt"></div></div>
<div class="tabs">
  <button class="tab on" onclick="go(0,this)">💱</button>
  <button class="tab" onclick="go(1,this)">📊</button>
  <button class="tab" onclick="go(2,this)">📈</button>
  <button class="tab" onclick="go(3,this)">🔔</button>
  <button class="tab" onclick="go(4,this)">ℹ️</button>
</div>
<div class="box" id="p0">
  <div class="row"><input id="am" type="number" value="100" min="0" oninput="calc()"></div>
  <div class="row"><select id="fr" onchange="calc()"></select><button class="swp" onclick="swp()">⇄</button><select id="to" onchange="calc()"></select></div>
  <div class="res" id="out">—</div>
  <div class="sub" id="meta"></div>
</div>
<div class="box" id="p1" style="display:none">
  <div class="row"><input id="sr" placeholder="Qidirish (USD, EUR...)" oninput="rList()"></div>
  <div class="list" id="lst"></div>
</div>
<div class="box" id="p2" style="display:none">
  <div class="row"><select id="gc" onchange="rChart()"></select></div>
  <svg id="svg" viewBox="0 0 280 110"></svg>
  <div class="sub" id="gm"></div>
</div>
<div class="box" id="p3" style="display:none">
  <div class="row"><select id="ac"></select><select id="acd"><option value="above">Oshsa ≥</option><option value="below">Pasaysa ≤</option></select></div>
  <div class="row"><input id="ath" type="number" placeholder="UZS chegara (mas. 12900)"></div>
  <button class="btn" onclick="sendAlert()">🔔 Bildirishnoma qo'shish</button>
  <button class="btn" onclick="togFav()">⭐ Sevimlilarga qo'shish/o'chirish</button>
  <div class="msg" id="wm"></div>
</div>
<div class="box" id="p4" style="display:none">
  <div class="ttl" style="margin-bottom:4px">O'zbekiston Markaziy banki</div>
  <div class="sub" style="line-height:1.5">Barcha kurslar cbu.uz rasmiy JSON API orqali avtomatik yangilanadi. Istalgan chatda @dollorkursbot deb yozib ulashishingiz mumkin.</div>
</div>
<script>
let D={r:[],h:{},d:""};
const W=window.Telegram&&Telegram.Widget?Telegram.Widget:null;
function init(raw){
  try{D=typeof raw==="string"?JSON.parse(raw):raw}catch(e){return}
  document.getElementById("dt").textContent=D.d||"CBU";
  document.getElementById("cnt").textContent=(D.r.length)+" valyuta";
  const opts=D.r.map(x=>`<option value="${x.c}">${x.c}</option>`).join("");
  ["fr","to","ac"].forEach(i=>document.getElementById(i).innerHTML=`<option value="UZS">UZS</option>`+opts);
  document.getElementById("gc").innerHTML=opts;
  document.getElementById("fr").value="USD";
  document.getElementById("to").value="UZS";
  document.getElementById("ac").value="USD";
  document.getElementById("gc").value="USD";
  calc();rList();rChart();
}
function findR(c){return c==="UZS"?{c:"UZS",r:1,n:1,d:0,p:0}:D.r.find(x=>x.c===c)}
function calc(){
  const a=parseFloat(document.getElementById("am").value||"0"),f=findR(document.getElementById("fr").value),t=findR(document.getElementById("to").value);
  if(!f||!t||isNaN(a))return;
  const res=(a*(f.r/f.n))/t.r*t.n,u=(f.r/f.n)/(t.r/t.n);
  document.getElementById("out").textContent=res.toLocaleString("uz-UZ",{maximumFractionDigits:2})+" "+t.c;
  document.getElementById("meta").textContent=`1 ${f.c} = ${u.toLocaleString("uz-UZ",{maximumFractionDigits:4})} ${t.c}`;
}
function swp(){const f=document.getElementById("fr"),t=document.getElementById("to");[f.value,t.value]=[t.value,f.value];calc()}
function go(i,el){for(let k=0;k<5;k++)document.getElementById("p"+k).style.display=k===i?"block":"none";document.querySelectorAll(".tab").forEach(b=>b.classList.remove("on"));el.classList.add("on")}
function rList(){
  const q=document.getElementById("sr").value.trim().toLowerCase();
  const h=D.r.filter(x=>!q||x.c.toLowerCase().includes(q)||x.nm.toLowerCase().includes(q)).slice(0,25).map(x=>`<div class="item"><div><b>${x.c}</b> <span class="sub">${x.nm}</span></div><div style="text-align:right"><b>${x.r.toLocaleString("uz-UZ")}</b><div class="${x.d>=0?'up':'dn'}">${x.d>=0?'+':''}${x.d}</div></div></div>`).join("");
  document.getElementById("lst").innerHTML=h||'<div class="sub">Topilmadi</div>';
}
function rChart(){
  const c=document.getElementById("gc").value,pts=(D.h&&D.h[c])||[];
  const svg=document.getElementById("svg");
  if(pts.length<2){svg.innerHTML="";document.getElementById("gm").textContent=c+": tarixiy nuqtalar kam";return}
  const mn=Math.min(...pts),mx=Math.max(...pts),sp=mx-mn||1;
  const p=pts.map((v,i)=>`${(i/(pts.length-1))*270+5},${100-((v-mn)/sp)*85-8}`).join(" ");
  svg.innerHTML=`<polyline fill="none" stroke="#38bdf8" stroke-width="2.5" points="${p}"/>`;
  document.getElementById("gm").textContent=`${c}: min ${mn.toLocaleString("uz-UZ")} • max ${mx.toLocaleString("uz-UZ")} UZS`;
}
function q(payload){
  const wm=document.getElementById("wm");
  if(!W||!W.sendQuery){wm.textContent="Faqat Telegram ichida ishlaydi";return}
  W.sendQuery(JSON.stringify(payload),(res)=>{wm.textContent=res||"Saqlandi!"});
}
function sendAlert(){const th=parseFloat(document.getElementById("ath").value||"0");if(th<=0)return;q({act:"alert",c:document.getElementById("ac").value,cond:document.getElementById("acd").value,th})}
function togFav(){q({act:"fav",c:document.getElementById("ac").value})}
if(W){W.onEvent&&W.onEvent("dataUpdated",init);init(W.publicData||"{}")}
</script></body></html>"""


def build_widget_public_data(db: Session) -> str:
    """Serialize live CBU rates & mini history for Telegram Widget public_data."""
    rows = (
        db.query(ExchangeRate, Currency)
        .join(Currency, ExchangeRate.currency_code == Currency.code)
        .filter(ExchangeRate.currency_code != "UZS", Currency.is_active.is_(True))
        .order_by(ExchangeRate.currency_code.asc())
        .all()
    )
    rates_list: List[Dict[str, Any]] = []
    rate_date = ""
    for rate, ccy in rows:
        if not rate_date and rate.rate_date:
            rate_date = rate.rate_date
        rates_list.append(
            {
                "c": rate.currency_code,
                "nm": ccy.name_uz[:22],
                "r": round(rate.rate, 2),
                "n": rate.nominal,
                "d": round(rate.diff, 2),
            }
        )

    history_map: Dict[str, List[float]] = {}
    for code in ["USD", "EUR", "RUB", "GBP", "KZT", "TRY", "CNY"]:
        pts = (
            db.query(RateHistory.rate)
            .filter(RateHistory.currency_code == code)
            .order_by(desc(RateHistory.recorded_at))
            .limit(12)
            .all()
        )
        if pts:
            history_map[code] = [round(p[0], 2) for p in reversed(pts)]

    return json.dumps({"d": rate_date or "CBU", "r": rates_list, "h": history_map}, ensure_ascii=False)
