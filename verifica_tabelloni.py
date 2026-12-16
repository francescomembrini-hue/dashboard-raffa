"""Verifica in sola lettura un campione di gare concluse e future."""
import re
from urllib.parse import urljoin
from censimento import Client
SAMPLES=[
("Lombardia","3823017"),("Lombardia","3822439"),("Lombardia","3821926"),("Lombardia","3821904"),("Lombardia","3822710"),("Nazionale","3822539")]
def main():
    c=Client()
    for scope,rid in SAMPLES:
        url=(f"https://www.federbocce.it/lombardia/gare/fibcomitatigaredettaglio/{rid}.html?spec=R&calendario=27" if scope=="Lombardia" else f"https://www.federbocce.it/raffa/calendari/gare-nazionali/fibgaredettaglio/R/{rid}.html")
        try:
            s=c.get(url)
            print("\nGARA",rid,url,flush=True)
            print("TITOLO:",s.h1.get_text(" ",strip=True) if s.h1 else "",flush=True)
            for tag in s.find_all(["a","button","iframe","form","input"]):
                attrs={k:v for k,v in tag.attrs.items() if k in ("href","onclick","src","action","data-url","id","name","value","title")}
                txt=tag.get_text(" ",strip=True)
                if re.search(r"tabellon|sorteggi|risultat|classifica|"+rid,str(attrs)+" "+txt,re.I):
                    print("ELEMENTO:",tag.name,repr(txt[:200]),repr(attrs)[:800],flush=True)
            for script in s.find_all("script"):
                t=script.get_text()
                for m in re.finditer(r"tabellon|sorteggi|"+rid,t,re.I):
                    print("SCRIPT:",t[max(0,m.start()-70):m.end()+100].replace("\n"," "),flush=True)
                    break
            for b in s.find_all(["h2","h3","h4","h5","strong"]):
                txt=b.get_text(" ",strip=True)
                if re.search(r"risultat|classifica|tabellon|sorteggi",txt,re.I):print("SEZIONE:",txt[:180],flush=True)
            # Test dell'URL ufficiale noto dal calendario nazionale, senza presumere che 200 equivalga a un tabellone valido.
            candidate=f"https://www.federbocce.it/raffa/calendari/gare-nazionali/fibitabelloni.html?tabellone={rid}"
            b=c.get(candidate)
            print("CANDIDATO:",candidate,"TITOLO:",b.title.get_text(" ",strip=True) if b.title else "",flush=True)
            text=b.get_text("\n",strip=True)
            for line in text.splitlines():
                if re.search(r"tabellon|sorteggi|non disponibile|nessun|errore|girone|finale",line,re.I):
                    print("RISPOSTA:",line[:180],flush=True)
            print("TABELLE:",len(b.find_all("table")), "IFRAME:",[x.get("src","") for x in b.find_all("iframe")],flush=True)
        except Exception as e:
            print("ERRORE:",type(e).__name__,str(e),flush=True)
            if c.blocked:break
if __name__=="__main__":main()
