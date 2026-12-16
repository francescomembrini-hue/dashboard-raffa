"""Aggiornamenti incrementali. Non eliminare dati validi per errori FIB."""
import hashlib,json,re,sys,time
from pathlib import Path
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit,parse_qs,urlencode,urlunsplit
import censimento as fib
STATE=Path("data/gare.json")
TZ=ZoneInfo("Europe/Rome")
def norm(s):return re.sub(r"\W+"," ",s.casefold()).strip()
def fresh(u):
    p=urlsplit(u);q=parse_qs(p.query,keep_blank_values=True);q["_ts"]=[str(int(time.time()*1000))]
    return urlunsplit((p.scheme,p.netloc,p.path,urlencode(q,doseq=True),""))
def save(obj):
    STATE.parent.mkdir(exist_ok=True)
    tmp=STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(STATE)
def load():
    if STATE.exists():return json.loads(STATE.read_text(encoding="utf-8"))
    report=json.loads(Path("seed/validazione.json").read_text(encoding="utf-8"))
    obj=json.loads(Path("seed/gare.json").read_text(encoding="utf-8"))
    assert not report["errori"] and not report["id_v9_assenti"]
    assert len(obj["gare"])==report["gare"]==252
    for r in obj["gare"]:
        r["final_verified"]=False
        r["status"]="Tabellone FIB" if r["result"] else "Scheda FIB"
    obj["aggiornamenti"]={"calendario":obj["aggiornato"],"tentativi":{}}
    return obj
def merge(old,new):
    previous={r["id"]:r for r in old};incoming={r["id"]:r for r in new}
    for rid,r in incoming.items():
        prev=previous.get(rid,{})
        changed=bool(prev) and (prev.get("end")!=r["end"] or prev.get("result")!=r["result"])
        for k in ("board_hash","board_checked","board_health","board_changed","final_verified"):
            if k in prev and not changed:r[k]=prev[k]
        if prev.get("result") and not r["result"]:
            r["result"]=prev["result"];r["board_health"]="Link conservato; da verificare"
        r["final_verified"]=bool(prev.get("final_verified")) and not changed
        r["last_seen"]=datetime.now(TZ).isoformat()
        r.pop("not_seen",None)
        previous[rid]=r
    for rid in previous.keys()-incoming.keys():
        previous[rid]["not_seen"]=True
    return sorted(previous.values(),key=lambda x:(x["end"],x["name"],x["id"]))
def main():
    seeded=not STATE.exists()
    obj=load(); now=datetime.now(TZ); today=now.date(); stamp=now.isoformat()
    monitor=obj.setdefault("aggiornamenti",{}); attempts=monitor.setdefault("tentativi",{})
    errors=[]; notices=[]; rows=obj["gare"]
    def err(stage,r,e):
        msg={"fase":stage,"id":r.get("id",""),"errore":str(e)[:250]}
        errors.append(msg);print("ERRORE:",msg,flush=True)
    # Il censimento quotidiano ricostruisce le date e cerca gare nuove.
    day=today.isoformat()
    calendar_due=now.hour>=7 and monitor.get("calendario","")[:10]!=day and attempts.get("calendario")!=day
    if calendar_due:
        attempts["calendario"]=day
        try:
            if fib.main()!=0:raise ValueError("Censimento non superato; mantenuto archivio precedente")
            new=json.loads(Path("collaudo-output/gare.json").read_text(encoding="utf-8"))
            rows=merge(rows,new["gare"]);obj["gare"]=rows;obj["monitor"]=new["monitor"]
            monitor["calendario"]=new["aggiornato"]
        except Exception as e:err("calendario",{},e)
    client=fib.Client()
    client.s.headers.update({"Cache-Control":"no-cache","Pragma":"no-cache"})
    # Due finestre locali: alle 08:00 e 18:00. Recupero al primo job disponibile.
    slot=f"{day} {'18' if now.hour>=18 else '08'}"
    boards_due=now.hour>=8 and attempts.get("tabelloni")!=slot
    daily_links=now.hour>=7 and attempts.get("link")!=day
    if boards_due:attempts["tabelloni"]=slot
    if daily_links:attempts["link"]=day
    recent=[r for r in rows if today-timedelta(days=7)<=date.fromisoformat(r["end"])<=today and not r.get("final_verified")]
    recent_ids={r["id"] for r in recent}
    # Per le gare non ancora iniziate, il censimento quotidiano controlla anche quelle lontane.
    # Il secondo controllo dei tabelloni interessa gare iniziate o in avvio entro 7 giorni.
    discovery=[r for r in rows if (not r.get("result") or r.get("board_health")=="Da verificare") and
        (r["id"] in recent_ids or (boards_due and date.fromisoformat(r["start"])<=today+timedelta(days=7)) or (daily_links and date.fromisoformat(r["end"])<today))]
    detail_errors=0
    for r in discovery:
        if client.blocked:break
        try:
            detail,why=fib.detail(client.get(r["source"]),r["source"],"","Lombardia" if r["type"]!="Nazionale" else "Nazionale")
            if detail and detail["result"]:r["result"]=detail["result"];r["board_health"]="Da verificare"
        except Exception as e:detail_errors+=1;err("ricerca tabellone",r,e)
    if boards_due and not detail_errors and not client.blocked:monitor["tabelloni"]=stamp
    checked=set();board_errors=0;changes=0
    for r in rows:
        if not r.get("result"):continue
        if not (r["id"] in recent_ids or daily_links or (boards_due and r.get("board_health")=="Da verificare")):continue
        if client.blocked:break
        try:
            soup=client.get(fresh(r["result"]))
            lines=soup.get_text("\n",strip=True).splitlines()
            title=next((x for x in lines if x.upper().startswith("TABELLONE:")),"")
            if not title or norm(r["name"]) not in norm(title):
                raise ValueError("Titolo tabellone non confermato")
            start=lines.index(title)
            body="\n".join(lines[start:])
            digest=hashlib.sha256(body.encode()).hexdigest()
            if r.get("board_hash") and digest!=r["board_hash"]:
                r["board_changed"]=stamp;changes+=1
            r["board_hash"]=digest;r["board_checked"]=stamp;r["board_health"]="Raggiungibile"
            # La struttura della classifica definitiva deve ancora essere validata.
            # Un tabellone accessibile o modificato NON certifica una finale.
            checked.add(r["id"])
            if r["id"]=="3822489":
                print("GODIASCO: tabellone raggiungibile; marcatori finali espliciti:",
                    bool(re.search(r"\bclassifica finale\b",body,re.I)),
                    bool(re.search(r"\bpunteggio finale\b",body,re.I)),flush=True)
        except Exception as e:
            r["board_health"]="Da verificare";board_errors+=1;err("verifica tabellone",r,e)
    if not client.blocked and not board_errors and not detail_errors:monitor["risultati"]=stamp
    if daily_links and not client.blocked and not board_errors:monitor["link"]=stamp
    if client.blocked:notices.append("Richieste sospese per errore di rete o risposta del sito.")
    notices.append("Verifica definitiva della classifica non ancora validata: le gare recenti restano monitorate.")
    monitor["ultimo_tentativo"]=stamp;monitor["errori"]=errors;monitor["note"]=notices
    monitor["recenti"]=len(recent);monitor["tabelloni_controllati"]=len(checked);monitor["variazioni"]=changes
    obj["gare"]=sorted(rows,key=lambda x:(x["end"],x["name"],x["id"]))
    obj["aggiornato"]=monitor.get("calendario",obj["aggiornato"])
    assert len({r["id"] for r in rows})==len(rows) and len(rows)>=252
    save(obj)
    html=Path("dashboard-template.html").read_text(encoding="utf-8")
    html=html.replace("Anteprima · Archivio FIB acquisito:","Archivio FIB acquisito:")
    html=html.replace("Anteprima di collaudo, non ancora aggiornata automaticamente.","Aggiornamenti automatici: calendario, collegamenti e verifica dei tabelloni recenti.")
    status='''<div class="notice" id="monitorStatus"></div>'''
    html=html.replace('<p class="notice" id="updateStatus"></p>','<p class="notice" id="updateStatus"></p>'+status)
    html=html.replace("function fillFilters(){",'''const mon=obj.aggiornamenti||{};const when=v=>v?new Date(v).toLocaleString('it-IT',{timeZone:'Europe/Rome'}):'non ancora completato';
$('monitorStatus').textContent='Ultimo controllo risultati: '+when(mon.risultati)+' · Tabelloni: '+when(mon.tabelloni)+' · Controllo link: '+when(mon.link)+(mon.errori?.length?' · Attenzione: '+mon.errori.length+' anomalie nell’ultimo controllo':'')+'. Le date trascorse non certificano la pubblicazione della classifica definitiva.';
function fillFilters(){''')
    payload=json.dumps(obj,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    assert html.count("__ARCHIVIO_JSON__")==1
    out=Path("site");out.mkdir(exist_ok=True)
    (out/"index.html").write_text(html.replace("__ARCHIVIO_JSON__",payload),encoding="utf-8")
    print("AGGIORNAMENTO:",json.dumps({"inizializzazione":seeded,"gare":len(rows),"tabelloni":sum(bool(r.get("result")) for r in rows),"stato":monitor},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
