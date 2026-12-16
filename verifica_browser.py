"""Test in un browser reale del pulsante pubblico AGGIORNA, senza scrivere dati FIB."""
import hashlib
from urllib.parse import urlsplit, parse_qs
from playwright.sync_api import sync_playwright
URL="https://www.federbocce.it/raffa/calendari/gare-nazionali/fibitabelloni.html?tabellone=3822489"
def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()
def route_info(url):
    p=urlsplit(url)
    return p.netloc+p.path+" [parametri: "+",".join(parse_qs(p.query).keys())+"]"
def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page()
        page.set_default_timeout(25000)
        page.goto(URL,wait_until="domcontentloaded")
        button=page.get_by_role("button",name="AGGIORNA",exact=True)
        button.wait_for(state="visible")
        page.wait_for_timeout(2000)
        print("PULSANTE:",button.evaluate("(el) => el.outerHTML"),flush=True)
        print("SCRIPT ESTERNI FIB:",page.locator("script[src]").evaluate_all("(els) => els.map(e=>e.src).filter(s=>s.includes('federbocce.it'))"),flush=True)
        before=page.locator("body").inner_text()
        print("PRIMA:",digest(before),len(before),flush=True)
        requests=[]
        responses=[]
        page.on("request",lambda req: requests.append((req.method,req.resource_type,route_info(req.url))) if req.resource_type in ("document","xhr","fetch") else None)
        page.on("response",lambda res: responses.append((res.status,route_info(res.url))) if res.request.resource_type in ("document","xhr","fetch") else None)
        button.click()
        page.wait_for_timeout(6000)
        after=page.locator("body").inner_text()
        print("DOPO:",digest(after),len(after),flush=True)
        print("URL DOPO:",route_info(page.url),flush=True)
        print("RICHIESTE AGGIORNA:",requests,flush=True)
        print("RISPOSTE AGGIORNA:",responses,flush=True)
        print("CONTENUTO VARIATO:",before!=after,flush=True)
        browser.close()
if __name__=="__main__":main()
