"""Station limit, beats and fixed points – DUMMY coordinates (NOT the real boundary). Same structure for every station.
Real boundary: trace the official station map PDF on a GIS tool / Google My Maps and load it as GeoJSON (see geo/README.md)."""
import json, math, os
GEO = {
    "te": {"c": [10.7850, 79.1410],
           "limit": [[10.802, 79.126], [10.802, 79.156], [10.768, 79.156], [10.768, 79.126]],
           "beats": {1: [[10.802, 79.126], [10.802, 79.156], [10.789, 79.156], [10.789, 79.126]], 2: [[10.789, 79.126], [10.789, 79.140], [10.777, 79.140], [10.777, 79.126]],
                     3: [[10.789, 79.140], [10.789, 79.156], [10.777, 79.156], [10.777, 79.140]], 4: [[10.777, 79.126], [10.777, 79.156], [10.768, 79.156], [10.768, 79.126]]},
           "beat_names": {1: "North – Karanthai / Palliagraharam", 2: "Keelavasal – Old Town", 3: "East Gate – Town Karambai", 4: "South – M.Chavadi / Nagai Rd"},
           "pts": [["Keelavasal junction", 10.7830, 79.1330, 2], ["Palliagraharam", 10.7960, 79.1450, 1], ["Karanthai", 10.7990, 79.1300, 1], ["East Gate", 10.7845, 79.1500, 3], ["Town Karambai", 10.7800, 79.1530, 3],
                   ["T-Square (Tholkappiyar Square), Pattukottai Rd", 10.7715, 79.1400, 4], ["Delta Cop point", 10.7740, 79.1470, 4], ["M.Chavadi", 10.7700, 79.1330, 4]]},
    "tw": {"c": [10.7860, 79.1000]}, "mc": {"c": [10.7400, 79.1000]}, "ke": {"c": [10.9620, 79.3750]}, "kw": {"c": [10.9600, 79.3650]}, "pt": {"c": [10.4230, 79.3190]},
}
BCOL = {1: "#1565c0", 2: "#2e7d32", 3: "#ef6c00", 4: "#6a1b9a"}
LM = [(p[0] + " (demo)", p[1], p[2]) for p in GEO["te"]["pts"]]


def load_geojson_override(path):
    """Optional: replace dummy GEO[station] from a GeoJSON file (features with properties.kind = limit | beat | point)."""
    if not os.path.exists(path): return
    g = json.load(open(path)); st = g.get("station"); d = GEO.setdefault(st, {"c": [0, 0]}); d.setdefault("beats", {}); d.setdefault("pts", []); d.setdefault("beat_names", {})
    for f in g["features"]:
        pr = f["properties"]; co = f["geometry"]["coordinates"]
        if pr["kind"] == "limit": d["limit"] = [[y, x] for x, y in co[0]]
        elif pr["kind"] == "beat": d["beats"][pr["beat"]] = [[y, x] for x, y in co[0]]; d["beat_names"][pr["beat"]] = pr.get("name", "")
        elif pr["kind"] == "point": d["pts"].append([pr["name"], co[1], co[0], pr.get("beat")])
    if d.get("limit"): d["c"] = [sum(p[0] for p in d["limit"]) / len(d["limit"]), sum(p[1] for p in d["limit"]) / len(d["limit"])]


def house_pos(h, i):
    g = GEO.get(h["st"]); u = ((i * 37 + 11) % 97) / 97; v = ((i * 53 + 7) % 89) / 89
    if g and g.get("beats") and h["beat"] in g["beats"]:
        P = g["beats"][h["beat"]]; la = [p[0] for p in P]; ln = [p[1] for p in P]
        return round(min(la) + (max(la) - min(la)) * (0.1 + 0.8 * u), 6), round(min(ln) + (max(ln) - min(ln)) * (0.1 + 0.8 * v), 6)
    c = g["c"] if g else [10.78, 79.14]; return round(c[0] + (u - .5) * 0.02, 6), round(c[1] + (v - .5) * 0.02, 6)


def dist_m(a, b, c, d):
    t = math.pi / 180; x = (c - a) * t; y = (d - b) * t * math.cos(a * t); return round(math.hypot(x, y) * 6371000)


def loc_tag(lat, lng, acc=0):
    """Nearest sample landmark. Real app: department-approved geocoder."""
    best = min(LM, key=lambda l: dist_m(lat, lng, l[1], l[2])); bd = dist_m(lat, lng, best[1], best[2])
    place = ("At " if bd < 60 else "~" + (f"{bd/1000:.1f} km" if bd >= 1000 else f"{bd} m") + " from ") + best[0]
    return {"lat": lat, "lng": lng, "acc": round(acc or 0), "place": place, "map": f"https://maps.google.com/?q={lat},{lng}"}


def loc_txt(g):
    return f"📍 {float(g['lat']):.5f}, {float(g['lng']):.5f} (±{g.get('acc',0)} m) · {g.get('place','')}" if g else "📍 location not available"


gm_dir = lambda la, ln: f"https://www.google.com/maps/dir/?api=1&destination={la},{ln}&travelmode=driving"
gm_pin = lambda la, ln: f"https://www.google.com/maps/search/?api=1&query={la},{ln}"


def google_map_html(key, st, hs_pts, visit_pts, layers, beat=0, height=420):
    """Self-contained Google Maps JavaScript page for st.components.html. The key is a browser key: restrict it to the app's https address
    (HTTP referrer) and to the Maps JavaScript API only. It is read from Streamlit secrets – never written in code."""
    g = GEO.get(st, {"c": [10.78, 79.14]})
    data = {"c": g["c"], "limit": g.get("limit") if layers.get("limit") else None, "beats": {str(k): v for k, v in (g.get("beats") or {}).items() if layers.get("beat") and (not beat or beat == k)},
            "pts": g.get("pts", []) if layers.get("pts") else [], "hs": hs_pts if layers.get("hs") else [], "vis": visit_pts if layers.get("visit") else [], "bcol": BCOL}
    return f"""<div id="m" style="height:{height}px;border-radius:8px"></div><script>
const D={json.dumps(data)};
function init(){{const gm=google.maps,ll=(a,b)=>({{lat:a,lng:b}});const map=new gm.Map(document.getElementById('m'),{{center:ll(D.c[0],D.c[1]),zoom:15,mapTypeControl:false,streetViewControl:false,clickableIcons:false}});const B=new gm.LatLngBounds();
const dot=(c,s,st)=>({{path:gm.SymbolPath.CIRCLE,scale:s,fillColor:c,fillOpacity:1,strokeColor:st||'#fff',strokeWeight:2}});
Object.entries(D.beats).forEach(([n,P])=>new gm.Polygon({{map,paths:P.map(p=>ll(p[0],p[1])),strokeColor:D.bcol[n],strokeWeight:1,fillColor:D.bcol[n],fillOpacity:.10,clickable:false}}));
if(D.limit){{new gm.Polygon({{map,paths:D.limit.map(p=>ll(p[0],p[1])),strokeColor:'#c62828',strokeWeight:3,fillOpacity:0,clickable:false}});D.limit.forEach(p=>B.extend(ll(p[0],p[1])));}}
D.pts.forEach(p=>new gm.Marker({{map,position:ll(p[1],p[2]),title:p[0],icon:dot('#37474f',4)}}));
const iw=new gm.InfoWindow();
D.hs.forEach(h=>{{const m=new gm.Marker({{map,position:ll(h.lat,h.lng),title:h.t,icon:dot(h.jail?'#9e9e9e':D.bcol[h.beat]||'#333',h.big?9:7,h.od?'#c62828':'#fff')}});B.extend(ll(h.lat,h.lng));
 m.addListener('click',()=>{{iw.setContent('<b>'+h.t+'</b><br>'+h.sub+'<br><a target="_blank" href="https://www.google.com/maps/dir/?api=1&destination='+h.lat+','+h.lng+'&travelmode=driving">Navigate</a>');iw.open(map,m);}});}});
D.vis.forEach(v=>{{const m=new gm.Marker({{map,position:ll(v.lat,v.lng),title:v.t,icon:dot('#00897b',5)}});B.extend(ll(v.lat,v.lng));if(v.hlat!=null&&v.d>30)new gm.Polyline({{map,path:[ll(v.hlat,v.hlng),ll(v.lat,v.lng)],strokeColor:v.d>150?'#c62828':'#00897b',strokeWeight:2,clickable:false}});
 m.addListener('click',()=>{{iw.setContent(v.t+'<br>'+v.sub);iw.open(map,m);}});}});
try{{map.fitBounds(B)}}catch(e){{}}}}
</script><script async src="https://maps.googleapis.com/maps/api/js?key={key}&callback=init&language=en&region=IN"></script>"""
