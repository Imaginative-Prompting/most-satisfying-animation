"""Search Wikimedia Commons for audio files and print only PD/CC0 ones with duration. Usage: commons_search.py "query" [...]"""
import json, sys, urllib.parse, urllib.request
UA = {"User-Agent": "loop-audio-research/1.0 (offline sound design; no contact)"}
def get(params):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({**params, "format": "json"})
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
for q in sys.argv[1:]:
    d = get({"action": "query", "generator": "search", "gsrsearch": q + " filetype:audio", "gsrnamespace": 6, "gsrlimit": 50,
             "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata"})
    pages = d.get("query", {}).get("pages", {})
    print(f"== {q}: {len(pages)} audio hits")
    for p in pages.values():
        ii = p["imageinfo"][0]; em = ii["extmetadata"]
        lic = em.get("LicenseShortName", {}).get("value", "")
        ok = any(k in lic.lower() for k in ("public domain", "cc0", "pd"))
        if not ok: continue
        print(f"  [{lic}] {p['title']} dur={ii.get('duration', '?')} size={ii['size']} | {em.get('ImageDescription',{}).get('value','')[:110].replace(chr(10),' ')}")
