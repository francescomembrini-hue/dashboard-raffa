"""Diagnostica mirata: tabellone Godiasco, cache e controllo Aggiorna."""
import hashlib, re, time
from urllib.parse import urljoin, urlsplit
import requests
from bs4 import BeautifulSoup
URL="https://www.federbocce.it/raffa/calendari/gare-nazionali/fibitabelloni.html?tabellone=3822489"
def inspect(session,url,headers=None):
    r=session.get(url,headers=headers or {},timeout=(8,25))
    r.raise_for_status()
    soup=BeautifulSoup(r.content,"html.parser")
    print("URL:",r.url,"HTTP:",r.status_code,flush=True)
    for k in ("Date","Age","Cache-Control","Expires","ETag","Last-Modified","Vary","X-Cache","CF-Cache-Status"):
        print(k+":",r.headers.get(k,"(assente)"),flush=True)
    print("SHA256:",hashlib.sha256(r.content).hexdigest(),flush=True)
    for tag in soup.find_all(["a","button","input","form","script"]):
        attrs={k:v for k,v in tag.attrs.items() if k in ("href","onclick","src","action","data-url","id","name","value","title","type")}
        txt=tag.get_text(" ",strip=True)
        if tag.name=="script":
            src=tag.get("src","")
            if src and re.search(r"fib|tabellon|bocce|risultat",src,re.I):
                print("SCRIPT_SRC:",urljoin(r.url,src),flush=True)
            for m in list(re.finditer(r"aggiorna|refresh|tabellon|ajax|fetch\(",txt,re.I))[:8]:
                print("SCRIPT:",txt[max(0,m.start()-80):m.end()+140],flush=True)
        elif re.search(r"aggiorna|refresh|ricarica|tabellone|risultat",str(attrs)+" "+txt,re.I):
            print("CONTROLLO:",tag.name,repr(txt[:150]),repr(attrs)[:600],flush=True)
    lines=soup.get_text("\n",strip=True).splitlines()
    for i,line in enumerate(lines):
        if re.search(r"TABELLONE:|aggiorna|ultimo aggiornamento|finale",line,re.I):
            print("TESTO:",repr(line[:220]),"|",repr(" / ".join(lines[i+1:i+4])[:220]),flush=True)
    return soup
def main():
    s=requests.Session()
    s.headers["User-Agent"]="RaffaCalendar/1.1 (public calendar reader)"
    print("STANDARD",flush=True)
    inspect(s,URL)
    time.sleep(3)
    print("RICHIESTA FRESCA",flush=True)
    inspect(s,URL+"&_ts="+str(int(time.time())),{"Cache-Control":"no-cache","Pragma":"no-cache"})
if __name__=="__main__":main()
