#!/usr/bin/env python3
"""Collect dated, in-person events from AEON Mall Takamatsu's official news."""
from __future__ import annotations
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

ORIGIN = "https://www.aeon.jp"
LIST = "/sc/takamatsu/event/"
PUBLISHED = "https://shikishimayamato.github.io/takamatsu-taxi-signal/data/events.json"
OUTPUT = Path(__file__).resolve().parents[1] / "data/events.json"
VENUE = "イオンモール高松"
SOURCE = "公式・イオンモール高松"
PREFIX = "aeon-takamatsu-"
JST = timezone(timedelta(hours=9))
AGENT = "TakamatsuTaxiSignal/1.0 (+https://github.com/shikishimayamato/takamatsu-taxi-signal)"
PATH = re.compile(r"/sc/takamatsu/event/[A-Za-z0-9_-]+\.html")
PUBLIC = re.compile(r"音楽祭|ステージ|コンサート|ライブ|演奏|吹奏楽|ショー|体験|ワークショップ|作ろう|工作|縁日|やってくる|ラリー|マルシェ|物産展|展示会|作品展|講演|説明会|企業が一堂に集結|献血|期間限定オープン|上映|フェス")
EXCLUDE = re.compile(r"値引券|ポイント(?:還元|バック)|カード(?:プレミアム|新規|分割)|感謝デー|キャンペーン|プレゼント|資源回収|アプリが新しく|急速充電|自動販売機|グランドオープン|中止|延期")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())

def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).split())

class Node:
    def __init__(self, tag="", attrs=()):
        self.tag=tag; self.attrs=dict(attrs); self.children=[]
    def walk(self, tag=None, cls=None):
        for c in self.children:
            if isinstance(c, Node):
                if (tag is None or c.tag==tag) and (cls is None or cls in c.attrs.get("class","").split()):
                    yield c
                yield from c.walk(tag,cls)
    def text(self):
        return "".join(c.text() if isinstance(c,Node) else c for c in self.children)

class Document(HTMLParser):
    def __init__(self, body):
        super().__init__(convert_charrefs=True)
        self.root=Node(); self.stack=[self.root]
        self.feed(body.decode("utf-8-sig") if isinstance(body,bytes) else body)
    def handle_starttag(self,tag,attrs):
        n=Node(tag,attrs); self.stack[-1].children.append(n)
        if tag=="br": n.children.append("\n")
        if tag not in VOID: self.stack.append(n)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:
                del self.stack[i:];break
    def handle_data(self,data):
        self.stack[-1].children.append(data)

def fields(node):
    result={}
    for dl in node.walk("dl","news-meta"):
        children=[c for c in dl.children if isinstance(c,Node)]
        for a,b in zip(children,children[1:]):
            if a.tag=="dt" and b.tag=="dd":
                result[norm(a.text())]=norm(b.text())
    return result

def candidates(body):
    root=Document(body).root; found={}
    for a in root.walk("a"):
        path=urlsplit(urljoin(ORIGIN+LIST,a.attrs.get("href","")))
        title=next(a.walk(cls="news-ttl"),None)
        if path.netloc!="www.aeon.jp" or not PATH.fullmatch(path.path) or not title:continue
        t=norm(title.text()); t=re.sub(r"^イベント名\s*","",t)
        found[path.path]=(t,fields(a).get("日程",""))
    if not found or len(found)>100: raise ValueError("催事一覧の構造または件数を確認できません")
    return found

# An omitted year uses the nearest plausible calendar occurrence. Never treat
# open-ended or recurring promotions as a date range.
TOKEN=re.compile(r"(?:(20\d{2})[年/])?(\d{1,2})[月/](\d{1,2})日?|(?<!\d)(\d{1,2})日?")
def dates(raw,today):
    s=norm(raw).replace("〜","~").replace("～","~")
    s=re.sub(r"\([月火水木金土日祝]+\)","",s).replace(" ","")
    if not s or any(x in s for x in ("毎月","毎週","予定","期間:","キャンペーン","まで")) or s.startswith("~") or s.endswith("~"):return []
    parts=re.split(r"([~,、・])",s); ds=[]; ops=[]; previous=None
    for i,p in enumerate(parts):
        if i%2:ops.append(p);continue
        match=TOKEN.fullmatch(p)
        if not match:return []
        yr,mo,dy,only=match.groups()
        if not mo and not previous:return []
        month=int(mo or previous.month);day=int(dy or only)
        possible=[]
        for year in ([int(yr)] if yr else ([previous.year,previous.year+1] if previous else [today.year-1,today.year,today.year+1])):
            try:possible.append(date(year,month,day))
            except ValueError:pass
        if not possible:return []
        if previous:
            possible=[v for v in possible if v>=previous]
            if not possible:return []
            d=min(possible)
        else:d=min(possible,key=lambda v:abs((v-today).days))
        ds.append(d);previous=d
    if len(ds)==2 and ops==["~"]:
        if (ds[1]-ds[0]).days>90:return []
        ds=[ds[0]+timedelta(days=i) for i in range((ds[1]-ds[0]).days+1)]
    elif "~" in ops:return []
    return sorted(set(d for d in ds if today<=d<=today+timedelta(days=120)))

CLOCK=r"(?:[01]?\d|2[0-3])(?::[0-5]\d|時(?:[0-5]?\d分)?)"
def clock(v):
    m=re.fullmatch(r"(\d{1,2})(?::(\d{2})|時(?:(\d{1,2})分)?)",v)
    return f"{int(m[1]):02d}:{int(m[2] or m[3] or 0):02d}"
def hours(raw,day,last):
    s=norm(raw).replace("〜","~").replace("～","~")
    # Multiple slots are shown as the first beginning and last explicit end.
    slots=re.findall(r"("+CLOCK+r")\s*(?:~|から)\s*("+CLOCK+r")?",s)
    if not slots:return None,None
    start=clock(slots[0][0]);end=clock(slots[-1][1]) if slots[-1][1] else None
    special=re.search(r"最終日(?:は)?\s*("+CLOCK+r")\s*まで",s)
    if day==last and special:end=clock(special[1])
    if end and end<=start:end=None
    return start,end

def parse_detail(body,path,title,list_date,today):
    root=Document(body).root
    h=next(root.walk("h1"),None)
    f=fields(root)
    if not h or not f.get("日程"):return []
    actual=re.sub(r"^イベント名\s*","",norm(h.text()))
    # Use the listing's complete title when detail's headline is split.
    title=title if title else actual
    if not title or len(title)>150 or EXCLUDE.search(title) or not PUBLIC.search(title):return []
    if re.search(r"開催(?:を)?(?:中止|延期)|中止となりました",norm(root.text())):return []
    ds=dates(f["日程"],today)
    if not ds:return []
    slug=path.rsplit("/",1)[1].removesuffix(".html")
    # Stable ASCII IDs, even for custom official article filenames.
    result=[]
    for day in ds:
        dt=day.isoformat(); start,end=hours(f.get("時間",""),day,ds[-1])
        place=f.get("場所","")
        note="出典：イオンモール高松公式サイト。"
        if place:note+=" 館内："+place[:120]
        if "無くなり次第" in f.get("時間","") or "なくなり次第" in f.get("時間",""):note+=" 予定より早く終了する場合あり。"
        result.append({"id":f"{PREFIX}{slug}-{dt}","date":dt,"title":title,"venue":VENUE,
            "venueArea":"香西本町","zone":"other","source":SOURCE,"url":ORIGIN+path,
            "doorAt":None,"startAt":f"{dt}T{start}:00+09:00" if start else None,
            "endAt":f"{dt}T{end}:00+09:00" if end else None,
            "endTimeType":"公式掲載の開催時間終了" if end else None,"note":note})
    return result

def fetch(session,today):
    from fetch_kagawa_bunkakaikan import get
    robots=get(session,ORIGIN+"/robots.txt",500_000,missing_ok=True)
    parser=RobotFileParser();parser.parse(robots.decode("utf-8-sig").splitlines() if robots else [])
    # Python's robot parser does not implement wildcard/end-anchor rules.
    # Conservatively stop if a pattern can apply to this event path.
    for line in (robots.decode("utf-8-sig").splitlines() if robots else []):
        key,_,value=line.split("#",1)[0].partition(":");value=value.strip()
        if key.strip().lower()=="disallow" and re.search(r"[*$]",value):
            prefix=re.split(r"[*$]",value)[0]
            if LIST.startswith(prefix) or prefix.startswith(LIST):raise PermissionError("robots.txtのパターン規則を要確認")
    def html(path):
        url=ORIGIN+path
        if not parser.can_fetch(AGENT,url):raise PermissionError("robots.txtが催事取得を拒否")
        return get(session,url,2_000_000)
    entries=candidates(html(LIST)); out=[]
    for path,(title,stamp) in entries.items():
        if EXCLUDE.search(title) or not PUBLIC.search(title):continue
        if stamp and not dates(stamp,today):continue
        result=parse_detail(html(path),path,title,stamp,today)
        out.extend(result)
    return out

def owned(e):
    return e.get("venue")==VENUE and e.get("source")==SOURCE and str(e.get("id","")).startswith(PREFIX) and e.get("sourceType") not in {"manual","admin"}

def merge(payload,rows,status,now,last_success=None):
    if payload.get("schema")!=1 or not isinstance(payload.get("events"),list):raise ValueError("events.jsonの形式が異なります")
    old=[e for e in payload["events"] if not owned(e)];existing={e.get("id") for e in old}
    # Preserve existing official/manual entries and suppress duplicates by URL/date.
    seen={(e.get("url"),e.get("date")) for e in old if e.get("url")}
    added={}
    for row in rows:
        if row["id"] not in existing and (row["url"],row["date"]) not in seen:added[row["id"]]=row
    sources=[s for s in payload.get("sources",[]) if s.get("venue")!=VENUE]
    checked=now.isoformat(timespec="seconds")
    record={"venue":VENUE,"status":status,"count":len(added),"checkedAt":checked}
    if status=="ok":record["lastSuccessAt"]=checked
    elif last_success:record["lastSuccessAt"]=last_success
    return dict(payload,events=sorted([*old,*added.values()],key=lambda e:(e.get("date",""),e.get("venue",""),e.get("title",""))),sources=[*sources,record],partial=any(s.get("status") in {"partial","stale","error"} for s in [*sources,record]))

def main():
    import requests
    from fetch_kagawa_bunkakaikan import get
    now=datetime.now(JST);payload=json.loads(OUTPUT.read_text(encoding="utf-8"));last_success=None
    with requests.Session() as session:
        session.headers.update({"User-Agent":AGENT,"Accept-Language":"ja-JP,ja;q=0.9"})
        try:rows=fetch(session,now.date());status="ok"
        except (requests.RequestException,ValueError,PermissionError) as exc:
            print(f"{VENUE}取得警告: {exc}",file=sys.stderr)
            rows=[]
            try:
                prior=json.loads(get(session,PUBLISHED,2_000_000))
                record=next(s for s in prior["sources"] if s.get("venue")==VENUE)
                stamp=datetime.fromisoformat(record["lastSuccessAt"])
                if timedelta(0)<=now-stamp<timedelta(days=7):
                    rows=[r for r in prior["events"] if owned(r) and r["date"]>=now.date().isoformat()]
                    last_success=record["lastSuccessAt"]
            except (requests.RequestException,ValueError,KeyError,TypeError,StopIteration):pass
            status="stale" if rows else "error"
    result=merge(payload,rows,status,now,last_success)
    with NamedTemporaryFile(mode="w",dir=OUTPUT.parent,encoding="utf-8",delete=False) as stream:
        temp=Path(stream.name);json.dump(result,stream,ensure_ascii=False,indent=2);stream.write("\n")
    try:temp.replace(OUTPUT)
    finally:temp.unlink(missing_ok=True)
    print(f'{VENUE}統合完了: {result["sources"][-1]["count"]}件 / {status} / 全施設合計 {len(result["events"])}件')
if __name__=="__main__":main()
