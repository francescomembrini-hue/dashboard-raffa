"""Censimento FIB: sola lettura, nessuna pubblicazione o modifica dell'archivio."""
import json,re,time
from pathlib import Path
from datetime import date,datetime
from zoneinfo import ZoneInfo
from urllib.parse import urljoin,urlsplit,parse_qs,urlencode,urlunsplit
import requests
from bs4 import BeautifulSoup
BASES={
 "Lombardia":"https://www.federbocce.it/lombardia/gare/fibcomitatigare.html?calendario=27",
 "Nazionale":"https://www.federbocce.it/raffa/calendari/gare-nazionali/fibgare.html?calendario=27"}
MIN=date(2026,12,1)
MONTHS="gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
DATE_RE=re.compile(r"\b(\d{1,2})\s+("+"|".join(MONTHS)+r")\s+(\d{4})\b|\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b",re.I)
ID_RE=re.compile(r"/fib(?:comitati)?garedettaglio/(?:[A-Z]/)?(\d+)\.html$",re.I)
PROV=set("BG BS CO CR LC LO MB MI MN PV SO VA".split())
LABELS={"data","specialità","durata","località","comitato","caratteristiche","società","società organizzatrice","tipo"}
PAGING={"start","limitstart","page","p","offset"}
def clean(s):return " ".join(s.split())
def label(s):return clean(s).strip(": ").casefold().replace("societa","società")
def dates(s):
    out=[]
    for m in DATE_RE.finditer(s):
        a,b,c,d,e,f=m.groups()
        out.append(date(int(c or f),MONTHS.index(b.lower())+1 if b else int(e),int(a or d)))
    return out
def allowed(u):
    p=urlsplit(u)
    return p.scheme=="https" and p.hostname in ("www.federbocce.it","federbocce.it")
def idof(u):
    m=ID_RE.search(urlsplit(u).path)
    return m.group(1) if m else None
def links(s,base):
    for a in s.select("a[href]"):
        u=urljoin(base,a["href"])
        p=urlsplit(u)
        if p.scheme=="http" and p.hostname in ("www.federbocce.it","federbocce.it") and "fibitabelloni" in p.path:
            u=urlunsplit(("https",p.netloc,p.path,p.query,p.fragment))
        if allowed(u):yield a,u
def canonical(u):
    p=urlsplit(u)
    q=parse_qs(p.query,keep_blank_values=True)
    for k in PAGING:
        if q.get(k)==["0"]:q.pop(k)
    return urlunsplit((p.scheme,p.netloc,p.path,urlencode(sorted(q.items()),doseq=True),""))
def listing(s,base):
    found={}; pages=set(); boards={}
    for a,u in links(s,base):
        rid=idof(u); p=urlsplit(u); q=parse_qs(p.query)
        if rid:
            spec=q.get("spec",[""])[0].upper()
            m=re.search(r"/fibgaredettaglio/([A-Z])/",p.path,re.I)
            if not (spec and spec!="R") and not (m and m.group(1).upper()!="R"):found[rid]=u
        if "fibitabelloni" in p.path:
            tid=q.get("tabellone",[""])[0]
            if tid.isdigit():boards[tid]=u
        if p.path==urlsplit(base).path and set(q)&PAGING:
            if q.get("calendario",["27"])==["27"]:
                q.setdefault("calendario",["27"])
                pages.add(canonical(urlunsplit((p.scheme,p.netloc,p.path,urlencode(q,doseq=True),""))))
    return found,pages,boards
def fields(s):
    result={}
    lines=s.get_text("\n",strip=True).splitlines()
    for i,line in enumerate(lines):
        if label(line) in ("risultati","classifica finale","risultati della gara"):break
        k=label(line)
        if k in LABELS and i+1<len(lines) and label(lines[i+1]) not in LABELS:
            result.setdefault(k,clean(lines[i+1]))
        if ":" in line:
            a,b=line.split(":",1)
            if label(a) in LABELS and clean(b):result.setdefault(label(a),clean(b))
    for tr in s.find_all(["h1","h2","h3","h4","h5","h6","tr"]):
        if label(tr.get_text(" ",strip=True)) in ("risultati","classifica finale","risultati della gara"):break
        if tr.name!="tr":continue
        cells=tr.find_all(["td","th"],recursive=False)
        if len(cells)>=2:
            k=label(cells[0].get_text(" ",strip=True))
            if k in LABELS:result.setdefault(k,clean(cells[1].get_text(" ",strip=True)))
    return result
def detail(s,url,board,scope):
    f=fields(s)
    if f.get("specialità","").casefold()!="raffa":
        if f.get("specialità"):return None,"non Raffa"
        raise ValueError("Specialità assente")
    typ=f.get("tipo","").casefold()
    if not typ:raise ValueError("Tipo assente")
    if typ not in ("provinciale","regionale","nazionale"):return None,"tipo escluso: "+typ
    place=f.get("località",""); committee=f.get("comitato","")
    province=re.search(r"\(([A-Z]{2})\)\s*$",place,re.I)
    if typ!="nazionale" and scope=="Nazionale" and not (province and province.group(1).upper() in PROV):
        return None,"fuori perimetro"
    if typ!="nazionale" and province and province.group(1).upper() not in PROV:return None,"fuori Lombardia"
    dd=dates(f.get("durata","")); ds=dates(f.get("data",""))
    if len(dd)==2:start,end=dd
    elif len(ds)==1 and re.fullmatch(r"1\s+giorno",f.get("durata",""),re.I):start=end=ds[0]
    elif len(ds)==1 and len(dd)==1 and re.search(r"\b(?:al|fino)\b",f.get("durata",""),re.I):start,end=ds[0],dd[0]
    else:raise ValueError("Data/Durata non interpretabile: "+str(f.get("data"))+" / "+str(f.get("durata")))
    if end<start:raise ValueError("Intervallo invertito")
    if end<MIN:return None,"finale prima del 01/12/2026"
    club=f.get("società organizzatrice") or f.get("società","")
    h=s.select_one("h1")
    name=clean(h.get_text(" ",strip=True)) if h else ""
    if not name or name.casefold() in ("gare","federbocce"):raise ValueError("Titolo non riconosciuto")
    rid=idof(url)
    for a,u in links(s,url):
        if "fibitabelloni" in urlsplit(u).path and parse_qs(urlsplit(u).query).get("tabellone")==[rid]:
            board=u;break
    raw=s.get_text("\n",strip=True)
    parts=re.split(r"\bRISULTATI\b",raw,maxsplit=1,flags=re.I)
    ranking=len(parts)>1 and bool(re.search(r"(?m)^\s*1\s*[°º]",parts[1]))
    score=len(parts)>1 and bool(re.search(r"Punteggio\s+finale\s*:?\s*\d+\s*[-–:]\s*\d+",parts[1],re.I))
    final=bool(ranking and score and end<=datetime.now(ZoneInfo("Europe/Rome")).date())
    ch=f.get("caratteristiche","")
    form=re.search(r"\b(Individuale|Coppia|Terna|Quadretta|Mista|Squadra)\b",ch,re.I)
    cats=re.findall(r"(?<!\w)(?:U\d{2}|A1|[ABCD])(?!\w)",ch[:form.start()] if form else ch,re.I)
    return dict(id=rid,name=name,start=start.isoformat(),end=end.isoformat(),club=club,
                club_status="FIB" if club else "Da verificare",club_source=url if club else "",
                place=place,committee=committee,type=typ.title(),
                formation=form.group(1).title() if form else "",category="".join(cats).upper(),
                characteristics=ch,source=url,result=board,final_verified=final,
                status="Risultato finale pubblicato" if final else "Tabellone disponibile; da verificare" if board else "Tabellone non esposto"),None
class Client:
    def __init__(self):
        self.s=requests.Session()
        self.s.headers["User-Agent"]="RaffaCalendar/1.1 (public calendar reader)"
        self.last=0;self.blocked=False
    def get(self,u):
        if self.blocked:raise RuntimeError("Acquisizione sospesa")
        if not allowed(u):raise ValueError("Host non ammesso")
        time.sleep(max(0,2-(time.monotonic()-self.last)))
        try:
            r=self.s.get(u,timeout=(8,20))
        except requests.RequestException:
            self.blocked=True;raise
        finally:self.last=time.monotonic()
        if r.status_code in (403,429,503):self.blocked=True
        r.raise_for_status()
        if not allowed(r.url):raise ValueError("Redirect esterno")
        return BeautifulSoup(r.content,"html.parser")
def main():
    c=Client(); errors=[]; sources={}; allrows={}; boards={}; records=[]; excluded={}; warnings=[]
    for scope,base in BASES.items():
        pending=[canonical(base)];seen=set();found={};page_stats=[]
        while pending and len(seen)<30 and not c.blocked:
            u=pending.pop(0)
            if u in seen:continue
            seen.add(u)
            try:
                ds,pg,bs=listing(c.get(u),u)
                if not ds:raise ValueError("Nessuna scheda riconosciuta")
                new=len(set(ds)-set(found))
                found.update(ds);boards.update(bs)
                page_stats.append(dict(url=u,links=len(ds),new_ids=new,pagination_links=len(pg)))
                print(scope,u,"links",len(ds),"nuovi",new,"paginazione",len(pg),flush=True)
                if len(ds)>=100 and not pg:warnings.append(scope+": pagina da 100+ schede senza paginazione riconosciuta")
                pending.extend(sorted(pg-seen-set(pending)))
            except Exception as e:errors.append(dict(stage="calendario",url=u,error=str(e)));break
        if pending or c.blocked:warnings.append(scope+": paginazione interrotta")
        sources[scope]=dict(pages=page_stats,unique_ids=len(found))
        for rid,u in found.items():allrows.setdefault(rid,(u,scope))
    print("ID UNICI:",len(allrows),flush=True)
    if len(allrows)>1200:warnings.append("Limite prudenziale di 1200 schede raggiunto")
    for i,(rid,(u,scope)) in enumerate(allrows.items()):
        if c.blocked or i>=1200:break
        try:
            r,why=detail(c.get(u),u,boards.get(rid,""),scope)
            if r:records.append(r)
            else:excluded[why]=excluded.get(why,0)+1
        except Exception as e:errors.append(dict(stage="scheda",id=rid,url=u,error=str(e)))
        if (i+1)%25==0:print("Schede elaborate",i+1,"incluse",len(records),"errori",len(errors),flush=True)
    processed=len(records)+sum(excluded.values())+sum(e["stage"]=="scheda" for e in errors)
    records.sort(key=lambda r:(r["end"],r["name"],r["id"]))
    month={};types={}
    for r in records:
        month[r["end"][:7]]=month.get(r["end"][:7],0)+1
        types[r["type"]]=types.get(r["type"],0)+1
    summary=dict(sources=sources,unique_ids=len(allrows),processed=processed,
        included=len(records),excluded=excluded,months=month,types=types,
        missing_club=sum(not r["club"] for r in records),missing_board=sum(not r["result"] for r in records),
        missing_place=sum(not r["place"] for r in records),errors=errors,warnings=warnings,
        stopped=c.blocked,coverage="da validare")
    out=Path("collaudo-output");out.mkdir(exist_ok=True)
    (out/"gare.json").write_text(json.dumps(dict(aggiornato=datetime.now(ZoneInfo("Europe/Rome")).isoformat(),gare=records,monitor=summary),ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"report.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print("REPORT:",json.dumps({k:v for k,v in summary.items() if k!="errors"},ensure_ascii=False),flush=True)
    for e in errors[:20]:print("ERRORE:",json.dumps(e,ensure_ascii=False),flush=True)
    for r in records[:5]:print("CAMPIONE:",r["end"],r["name"],r["club"],r["source"],r["result"],flush=True)
    if errors or warnings or processed!=len(allrows) or not records or summary["missing_club"]:return 1
    return 0
if __name__=="__main__":raise SystemExit(main())
