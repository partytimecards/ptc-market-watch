import json,re,urllib.request
from pathlib import Path
from datetime import datetime,timezone,timedelta
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"; HIST=DATA/"history"; BASE="https://tcgcsv.com/tcgplayer/3"
def fetch(url):
 r=urllib.request.Request(url,headers={"User-Agent":"PTC-Market-Watch/1.0"})
 with urllib.request.urlopen(r,timeout=45) as f: x=json.loads(f.read())
 return x.get("results",x.get("data",[])) if isinstance(x,dict) else x
def num(x):
 try: return float(x) if x is not None else None
 except: return None
def era(n):
 s=n.lower()
 for label,words in [("Scarlet & Violet",["scarlet","paldea evolved","obsidian flames","paradox rift","temporal forces","twilight masquerade","shrouded fable","stellar crown","surging sparks","prismatic evolutions","journey together","destined rivals","black bolt","white flare","mega evolution"]),("Sword & Shield",["sword & shield","rebel clash","darkness ablaze","vivid voltage","battle styles","chilling reign","evolving skies","celebrations","fusion strike","brilliant stars","astral radiance","pokemon go","lost origin","silver tempest","crown zenith"]),("Sun & Moon",["sun & moon","guardians rising","burning shadows","shining legends","crimson invasion","ultra prism","forbidden light","celestial storm","dragon majesty","lost thunder","team up","unbroken bonds","unified minds","cosmic eclipse"]),("XY",["xy","flashfire","furious fists","phantom forces","primal clash","roaring skies","ancient origins","breakthrough","breakpoint","generations","fates collide","steam siege","evolutions"]),("Black & White",["black & white","emerging powers","noble victories","next destinies","dark explorers","dragons exalted","boundaries crossed","plasma storm","plasma freeze","plasma blast","legendary treasures"]),("EX",["ex ruby","sandstorm","ex dragon","team magma","team aqua","hidden legends","firered","leafgreen","team rocket returns","deoxys","emerald","unseen forces","delta species","legend maker","holon phantoms","crystal guardians","dragon frontiers","power keepers"]),("Wizards / Classic",["base set","jungle","fossil","team rocket","gym heroes","gym challenge","neo genesis","neo discovery","neo revelation","neo destiny","expedition","aquapolis","skyridge"])]:
  if any(w in s for w in words): return label
 return "Other / Unclassified"
def main():
 HIST.mkdir(parents=True,exist_ok=True); today=datetime.now(timezone.utc).date().isoformat(); groups=fetch(BASE+"/groups"); sets=[]
 for g in groups:
  gid=g.get("groupId"); name=g.get("name","")
  if gid is None or not name: continue
  try: products=fetch(f"{BASE}/{gid}/products"); prices=fetch(f"{BASE}/{gid}/prices")
  except Exception as e: print("skip",name,e); continue
  pm={}
  for p in prices:
   v=num(p.get("marketPrice")) or num(p.get("midPrice"))
   if v and v>0: pm.setdefault(p.get("productId"),{})[str(p.get("subTypeName") or "Unknown")]=v
  cards=[]
  for p in products:
   title=str(p.get("name") or "")
   if re.search(r"booster box|booster pack|elite trainer box|collection box|theme deck|starter deck|display|case|tin",title,re.I): continue
   variants=pm.get(p.get("productId"),{})
   if not variants: continue
   regular=next((variants[k] for k in ("Normal","Holofoil","Reverse Holofoil") if k in variants),next(iter(variants.values())))
   cards.append((regular,sum(variants.values())))
  if cards:
   sets.append({"id":gid,"name":name,"era":era(name),"regular_value":round(sum(x[0] for x in cards),2),"master_estimate":round(sum(x[1] for x in cards),2),"card_count":len(cards),"priced_count":len(cards),"change_7d":None,"change_30d":None,"change_90d":None,"note":"Catalog-derived estimate. Master variant checklist is provisional and needs set-by-set audit."})
 previous=[]
 for p in sorted(HIST.glob("*.json")):
  try: previous.append(json.loads(p.read_text()))
  except: pass
 previous.append({"as_of":today,"sets":sets}); bydate={x["as_of"]:x for x in previous if x.get("as_of")}; snaps=[bydate[k] for k in sorted(bydate)]
 for cur in sets:
  for days,key in [(7,"change_7d"),(30,"change_30d"),(90,"change_90d")]:
   cutoff=datetime.fromisoformat(today).date()-timedelta(days=days); oldsnaps=[s for s in snaps if datetime.fromisoformat(s["as_of"]).date()<=cutoff]
   if oldsnaps:
    old=next((x for x in oldsnaps[-1]["sets"] if x["id"]==cur["id"]),None)
    if old and old.get("regular_value"): cur[key]=round((cur["regular_value"]/old["regular_value"]-1)*100,2)
 history={}
 for label,days in [("7d",7),("30d",30),("90d",90),("365d",365),("all",None)]:
  start=datetime.fromisoformat(today).date()-timedelta(days=days) if days else None; chosen=[s for s in snaps if not start or datetime.fromisoformat(s["as_of"]).date()>=start]; basevals={}; points=[]
  for snap in chosen:
   vals={x["id"]:x["regular_value"] for x in snap["sets"] if x.get("regular_value")}
   if not basevals: basevals=vals.copy()
   shared=[v/basevals[k]*100 for k,v in vals.items() if k in basevals and basevals[k]]
   if shared: points.append({"date":snap["as_of"],"index":round(sum(shared)/len(shared),2)})
  history[label]=points
 total=round(sum(x["regular_value"] for x in sets),2); changes=[x["change_30d"] for x in sets if x["change_30d"] is not None]
 out={"as_of":today,"summary":{"regular_market_value":total,"change_30d":round(sum(changes)/len(changes),2) if changes else None,"set_count":len(sets),"coverage":1 if sets else None},"sets":sorted(sets,key=lambda x:x["name"].lower()),"history":history}
 (DATA/"market.json").write_text(json.dumps(out,indent=2)+"\n"); (HIST/(today+".json")).write_text(json.dumps({"as_of":today,"sets":sets},indent=2)+"\n")
 print("Updated",len(sets),"groups on",today)
if __name__=="__main__": main()
