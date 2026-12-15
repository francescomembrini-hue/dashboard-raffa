import requests, socket, sys
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlsplit, parse_qs
from time import sleep

BASES = [
 "https://www.federbocce.it/lombardia/gare/fibcomitatigare.html?calendario=27",
 "https://www.federbocce.it/raffa/calendari/gare-nazionali/fibgare.html?calendario=27",
]
def main():
    print("DNS:", socket.getaddrinfo("www.federbocce.it",443)[0][4])
    session=requests.Session()
    session.headers["User-Agent"]="RaffaCalendar/1.1 (public calendar reader)"
    failures=0
    for base in BASES:
        try:
            r=session.get(base,timeout=(8,25))
            print("Calendario:",r.status_code,r.url)
            r.raise_for_status()
            soup=BeautifulSoup(r.content,"html.parser")
            urls=list(dict.fromkeys(urljoin(r.url,a["href"]) for a in soup.select("a[href]") if "garedettaglio/" in a["href"] and urlsplit(urljoin(r.url,a["href"])).hostname in ("www.federbocce.it","federbocce.it")))
            print("Schede collegate:",len(urls))
            if not urls: raise ValueError("Nessuna scheda trovata")
            sleep(2)
            d=session.get(urls[0],timeout=(8,25))
            d.raise_for_status()
            lines=BeautifulSoup(d.content,"html.parser").get_text("\n",strip=True).splitlines()
            for i,line in enumerate(lines):
                if line.strip().rstrip(":").casefold() in ("società","societa","durata","specialità"):
                    print("Campo:",line,"|", " / ".join(lines[i+1:i+3]))
            print("Scheda:",d.status_code,d.url)
        except Exception as e:
            print(type(e).__name__,str(e))
            failures+=1
            if isinstance(e,requests.RequestException): break
        sleep(2)
    return failures
if __name__=="__main__":
    sys.exit(bool(main()))
