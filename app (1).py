import re, socket, ipaddress
from urllib.parse import urlparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import requests
from bs4 import BeautifulSoup
from flask import Flask, request, jsonify, render_template_string

APP_NAME = "Irfan Keywords Extractor"
app = Flask(__name__)

STOP = set("""a an the and or but if of to in on at by for with from as is are was were be been it its this that
these those you your we our they their he she i me my not no yes can will just so do does did have has had
more most all any about into out up down over under than then also how what when where why who which
""".split())

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{n}}</title>
<style>
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#f4f6fb;color:#222}
.wrap{max-width:760px;margin:0 auto;padding:24px 16px}
h1{color:#1d3557;text-align:center;margin:10px 0 4px}
p.s{text-align:center;color:#666;margin:0 0 20px}
.row{display:flex;gap:8px;flex-wrap:wrap}
input{flex:1;min-width:200px;padding:12px;font-size:16px;border:1px solid #ccd;border-radius:8px}
button{padding:12px 18px;font-size:16px;font-weight:bold;color:#fff;background:#e63946;border:0;border-radius:8px;cursor:pointer}
button:disabled{opacity:.6}
table{width:100%;border-collapse:collapse;margin-top:20px;background:#fff;border-radius:8px;overflow:hidden}
th{background:#1d3557;color:#fff;text-align:left;padding:10px}
td{padding:10px;border-top:1px solid #eee}
td:nth-child(n+2),th:nth-child(n+2){text-align:center}
#st{margin-top:14px;color:#555;text-align:center}
.scroll{overflow-x:auto}
</style></head><body><div class="wrap">
<h1>{{n}}</h1><p class="s">Website ka URL dalein aur top keywords nikalein</p>
<div class="row"><input id="u" placeholder="https://example.com">
<button id="b" onclick="go()">Keywords Nikalo</button></div>
<div id="st"></div>
<div class="scroll"><table id="t" style="display:none"><thead><tr>
<th>Keyword</th><th>Page Score</th><th>Google Suggest</th></tr></thead><tbody></tbody></table></div>
</div><script>
document.getElementById('u').addEventListener('keydown',e=>{if(e.key==='Enter')go()});
async function go(){
 const u=document.getElementById('u').value.trim(),b=document.getElementById('b'),
 st=document.getElementById('st'),t=document.getElementById('t');
 if(!u){st.textContent='Pehle URL likhein';return}
 b.disabled=true;st.textContent='Kaam ho raha hai... intezar karein';t.style.display='none';
 try{
  const r=await fetch('/api?url='+encodeURIComponent(u));const d=await r.json();
  if(d.error){st.textContent='Error: '+d.error;b.disabled=false;return}
  const tb=t.querySelector('tbody');tb.innerHTML='';
  d.rows.forEach(x=>{const tr=document.createElement('tr');
   x.forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});tb.appendChild(tr)});
  t.style.display='table';st.textContent=d.rows.length+' keywords mile';
 }catch(e){st.textContent='Error aa gaya, dobara koshish karein'}
 b.disabled=false;
}
</script></body></html>"""


def safe_url(url):
    if not url.startswith("http"):
        url = "https://" + url
    host = urlparse(url).hostname
    if not host:
        raise ValueError("URL galat hai")
    for info in socket.getaddrinfo(host, None):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Ye URL allowed nahi hai")
    return url


def words(text):
    return [w for w in re.findall(r"[a-zA-Z]{3,}", text.lower()) if w not in STOP]


def phrases(tokens, n):
    return [" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]


def extract(soup):
    scores = Counter()
    for tag, wt in [("title", 5), ("h1", 4), ("h2", 3), ("h3", 2), ("p", 1), ("li", 1)]:
        for el in soup.find_all(tag):
            toks = words(el.get_text(" "))
            for n in (1, 2, 3):
                for p in phrases(toks, n):
                    scores[p] += wt * n
    meta = soup.find("meta", attrs={"name": "keywords"})
    if meta and meta.get("content"):
        for k in meta["content"].split(","):
            scores[k.strip().lower()] += 10
    return scores


def suggest_count(keyword):
    try:
        r = requests.get("https://suggestqueries.google.com/complete/search",
                         params={"client": "firefox", "q": keyword}, timeout=6)
        return len(r.json()[1])
    except Exception:
        return 0


@app.route("/")
def home():
    return render_template_string(PAGE, n=APP_NAME)


@app.route("/api")
def api():
    try:
        url = safe_url(request.args.get("url", "").strip())
        r = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        scores = extract(BeautifulSoup(r.text, "html.parser"))
        top = [k for k, _ in scores.most_common(60) if len(k) > 3][:15]
        with ThreadPoolExecutor(max_workers=8) as ex:
            counts = list(ex.map(suggest_count, top))
        rows = [[k, scores[k], c] for k, c in zip(top, counts)]
        rows.sort(key=lambda x: (x[2], x[1]), reverse=True)
        return jsonify(rows=rows)
    except Exception as e:
        return jsonify(error=str(e)[:150])


if __name__ == "__main__":
    app.run(debug=True)
