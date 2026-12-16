"""Valida il censimento e costruisce un'anteprima HTML autonoma (non pubblicata)."""
import json
from pathlib import Path
from datetime import date
from urllib.parse import urlsplit,parse_qs
P=Path("collaudo-output")
V9=set("3823017,3822477,3822480,3823331,3823332,3823635,3823340,3823342,3823343,3822434,3823636,3822768,3822542,3821858,3823018,3822826,3822827,3823573,3823574,3823575,3821926,3823617,3823618,3823663,3823664,3823665,3823333,3823632,3823633,3823634,3822476,3822404,3822731,3823344,3823345,3823346,3822489,3822831,3822047,3822048,3822710,3822830,3823179,3822024,3823466,3823467,3823468,3823469,3822832,3822286,3823666,3823667,3823668,3823669,3823556,3823557,3822375,3822376,3822305,3822307,3823304,3823555,3823002,3822161,3823122,3823302,3822999,3823000,3822703,3823019,3822065,3821992,3822000,3822711,3823425,3823426,3823384,3823674".split(","))
def fib(u):
    p=urlsplit(u)
    return p.scheme=="https" and p.hostname in ("www.federbocce.it","federbocce.it")
def main():
    obj=json.loads((P/"gare.json").read_text(encoding="utf-8"))
    rows=obj["gare"]; m=obj["monitor"]; ids={r["id"] for r in rows}
    errors=[]
    if not rows or len(ids)!=len(rows):errors.append("Archivio vuoto o ID duplicati")
    if m["errors"] or m["warnings"] or m["stopped"] or m["processed"]!=m["unique_ids"]:errors.append("Censimento non completo")
    for r in rows:
        try:
            if not all(r[k] for k in ("name","club","place","start","end","source")):raise ValueError("metadati mancanti")
            if not date(2026,12,1)<=date.fromisoformat(r["end"]) or date.fromisoformat(r["start"])>date.fromisoformat(r["end"]):raise ValueError("date non valide")
            if not fib(r["source"]):raise ValueError("fonte non valida")
            if r["result"] and (not fib(r["result"]) or parse_qs(urlsplit(r["result"]).query).get("tabellone")!=[r["id"]]):raise ValueError("link tabellone non coerente")
        except Exception as e:errors.append(str(r.get("id"))+": "+str(e))
    missing=sorted(V9-ids)
    past=[r for r in rows if r["end"]<obj["aggiornato"][:10]]
    god=next((r for r in rows if r["id"]=="3822489"),None)
    if not god or not god["result"]:errors.append("Godiasco: link tabellone mancante")
    report={"gare":len(rows),"con_tabellone":sum(bool(r["result"]) for r in rows),
            "gare_passate":len(past),"gare_passate_con_tabellone":sum(bool(r["result"]) for r in past),
            "id_v9_presenti":len(V9&ids),"id_v9_assenti":missing,"errori":errors,
            "godiasco":{k:god[k] for k in ("name","end","club","result")} if god else None}
    (P/"validazione.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("VALIDAZIONE:",json.dumps(report,ensure_ascii=False),flush=True)
    if errors:raise SystemExit(1)
    # L'anteprima distingue le gare con link dalle gare con risultato definitivo.
    # Non dichiara che una gara è conclusa solo perché la data prevista è trascorsa.
    for r in rows:
        r["final_verified"]=False
        r["status"]="Tabellone FIB" if r["result"] else "Scheda FIB"
    html=Path("dashboard-template.html").read_text(encoding="utf-8")
    payload=json.dumps(obj,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    assert html.count("__ARCHIVIO_JSON__")==1
    (P/"Dashboard_Raffa_anteprima.html").write_text(html.replace("__ARCHIVIO_JSON__",payload),encoding="utf-8")
if __name__=="__main__":main()
