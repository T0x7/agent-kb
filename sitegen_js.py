INDEX_JS = """
const D = __DATA__;
const q = document.getElementById("q");
const list = document.getElementById("list");
function isCJK(code){ return code >= 0x4e00 && code <= 0x9fff; }
function cjkRuns(s){
  const runs = []; let cur = "";
  for (const ch of String(s || "")) {
    if (isCJK(ch.charCodeAt(0))) { cur += ch; }
    else { if (cur) { runs.push(cur); cur = ""; } }
  }
  if (cur) runs.push(cur);
  return runs;
}
function tokenize(s){
  const t = String(s || "").normalize("NFKC").toLowerCase();
  const out = new Set();
  const words = t.match(/[a-z0-9_.-]+/g) || [];
  words.forEach(function(w){ out.add(w); w.split(/[._-]/).forEach(function(x){ if (x) out.add(x); }); });
  cjkRuns(t).forEach(function(run){
    if (run.length === 1) out.add(run);
    else for (let i = 0; i < run.length - 1; i++) out.add(run.slice(i, i + 2));
  });
  return out;
}
function field(r, f){
  const v = r[f];
  if (v == null) return "";
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.map(function(x){ return typeof x === "object" ? Object.values(x || {}).filter(Boolean).join(" ") : String(x); }).join(" ");
  if (typeof v === "object") return Object.entries(v).map(function(e){ return e[0] + " " + e[1]; }).join(" ");
  return String(v);
}
function match(r, qt){
  const fields = ["title", "goal", "problem", "tags", "env", "steps", "tried_failed", "outcome", "applies_when"];
  let total = 0, hit = 0;
  fields.forEach(function(f){
    const s = tokenize(field(r, f));
    qt.forEach(function(t){ if (s.has(t)){ total += (f === "title" || f === "goal" || f === "tags") ? 3 : 1.5; hit++; } });
  });
  return hit ? total * (0.5 + 0.5 * hit / qt.size) : 0;
}
function card(r){
  const kind = r.kind === "dead-end" ? "dead-end" : "solution";
  return "<div class=\"card\"><b>" + kind + "</b> · " +
    "<a href=\"entries/" + r.id + ".html\">" + r.title + "</a>" +
    "<div class=\"mut small\">" + (r.goal || "") + "</div>" +
    "<div class=\"eid\">" + r.id + "</div></div>";
}
function render(){
  const qt = tokenize(q.value);
  if (!qt.size){ list.innerHTML = ""; return; }
  const rows = D.map(function(r){ return { r: r, s: match(r, qt) }; })
                   .filter(function(x){ return x.s > 0; })
                   .sort(function(a, b){ return b.s - a.s; });
  list.innerHTML = rows.length ? rows.map(function(x){ return card(x.r); }).join("")
    : "<div class=\"card mut\">没有命中。换个词，或看下面的按设备 / 按任务索引。</div>";
}
q.addEventListener("input", render);
"""
