import json



# x ist der zweite und y der erste Wert von L.marker([x, y]).
data = {
    "firefighterIcon": {"x": 500, "y": 200, "emoji": "👨‍🚒","orientation":90}, 
    "victimIcon": {"x": 500, "y": 100, "emoji": "👤"},
    "fireIcon": {"x": 100, "y": 100, "emoji": "🔥"},
    "entryIcon": {"x": 0, "y": 270, "emoji": "🚪"},
}  

""" betrachtet von der Feuerwehrmanns Sicht im Wohnzimmer wird folgendes gesagt " Hinter mir gibt es ein verletztes Opfer"
Die KI soll also die Orientierung des Feuerwehrmanns und die Position der gesagten Informationen abbilden""" 


with open("positions.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2) 



print("Positions saved to positions.json") 
