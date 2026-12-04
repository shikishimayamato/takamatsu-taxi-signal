from datetime import date,datetime
from fetch_aeon_takamatsu import *
today=date(2026,12,4)
def detail(title,d,t,p=""):
    return f'<section id="event"><h1>{title}</h1><dl class="news-meta"><dt>日程</dt><dd>{d}</dd><dt>時間</dt><dd>{t}</dd><dt>場所</dt><dd>{p}</dd></dl></section>'
cases=[
 ("クリスマス音楽祭","12月12日（土）","11：00〜",1,"11:00",None),
 ("多度津にOpenしたCOCCOがやってくる！","12/4（金）〜12/6（日）","10:00〜18:00",3,"10:00","18:00"),
 ("合同企業説明会","12月8日(火)","(1)企業紹介　13時15分〜13時50分<br>(2)個別相談　13時50分〜15時05分",1,"13:15","15:05"),
 ("光ファイバーを使ったランタンを作ろう","12月12,13日","10時から17時まで",2,"10:00","17:00"),
 ("クリスマスワークショップ開催","12月19日（土）・20日（日）","10:00〜16:40",2,"10:00","16:40"),
 ("沖縄物産展 美ら島市場","11月26日(木)〜12月14日(月)","10：00〜20：00<br>(最終日は12：00まで)",11,"10:00","12:00"),
 ("ポケモンしんかラリー","12月4日(金)〜25日(金)","",22,None,None),
 ("献血にご協力を！","12月29日(火)","(1)10：00〜12：00<br>(2)13：15〜16：30",1,"10:00","16:30"),
 ("クリスピー・クリーム・ドーナツ 期間限定オープン","12/3（木）〜12/6（日）","10：00〜19：00 (無くなり次第終了となります）",3,"10:00","19:00"),
]
rows=[]
for i,(title,stamp,hr,n,start,end) in enumerate(cases):
    r=parse_detail(detail(title,stamp,hr,"1F"),f"/sc/takamatsu/event/event_e{i}_as.html",title,stamp,today)
    assert len(r)==n,(title,len(r),n)
    assert (r[0]['startAt'][11:16] if r[0]['startAt'] else None)==start
    assert (r[-1]['endAt'][11:16] if r[-1]['endAt'] else None)==end
    rows+=r
assert not parse_detail(detail("アプリde500円値引券プレゼント","12月15日〜12月25日","10:00〜18:00"),"/sc/takamatsu/event/discount.html","アプリde500円値引券プレゼント","",today)
assert dates("12月30日〜1月3日",date(2026,12,30))[-1]==date(2027,1,3)
assert dates("12月4日・6日",today)==[date(2026,12,4),date(2026,12,6)]
assert not dates("毎月5日",today) and not dates("4月23日〜",today)
sample='<a href="/sc/takamatsu/event/event_e97699_as.html"><span class="news-thumb"><img src="foo"></span><span class="news-ttl">イオンモール高松 クリスマス音楽祭</span><dl class="news-meta"><dt>日程</dt><dd>12月12日（土）</dd></dl><span class="news-more-link">詳しくはこちら</span></a>'
assert list(candidates(sample).values())[0][1]=="12月12日(土)"
assert len({r['id'] for r in rows})==len(rows)
original={"schema":1,"events":[{"id":"unrelated","title":"other","date":"2026-12-04"}],"sources":[]}
out=merge(original,rows,"ok",datetime(2026,12,4,tzinfo=JST))
assert len(out["events"])==len(rows)+1
assert merge(out,rows,"ok",datetime(2026,12,4,tzinfo=JST))["events"]==out["events"]
print("Official fixture cases:",len(cases),"daily cards:",len(rows),"; exclusions, date ranges, stable IDs and merge pass")
