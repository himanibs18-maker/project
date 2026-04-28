from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
import json, os, math, requests

app = Flask(__name__)
CORS(app)

USER_FILE = "users.json"
HOSP_FILE = "hospitals.json"
DOC_FILE  = "doctors.json"

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

def read_json(file):
    if not os.path.exists(file):
        return []
    with open(file) as f:
        return json.load(f)

def write_json(file, data):
    with open(file, "w") as f:
        json.dump(data, f, indent=4)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    return R * 2 * math.asin(math.sqrt(a))

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register_user", methods=["POST"])
def register_user():
    data = request.json
    users = read_json(USER_FILE)
    if any(u["username"] == data["username"] for u in users):
        return jsonify({"success": False, "message": "Username exists"})
    users.append(data)
    write_json(USER_FILE, users)
    return jsonify({"success": True})

@app.route("/login_user", methods=["POST"])
def login_user():
    data = request.json
    users = read_json(USER_FILE)
    for u in users:
        if u["username"] == data["username"] and u["password"] == data["password"]:
            return jsonify({"success": True, "user": u})
    return jsonify({"success": False})

@app.route("/register_hospital", methods=["POST"])
def register_hospital():
    data = request.json
    hospitals = read_json(HOSP_FILE)
    if any(h["name"].lower() == data["name"].lower() for h in hospitals):
        return jsonify({"success": False, "message": "Hospital exists"})
    hospitals.append(data)
    write_json(HOSP_FILE, hospitals)
    return jsonify({"success": True})

@app.route("/login_hospital", methods=["POST"])
def login_hospital():
    data = request.json
    hospitals = read_json(HOSP_FILE)
    for h in hospitals:
        if h["name"].lower() == data["name"].lower() and h["password"] == data["password"]:
            return jsonify({"success": True, "hospital": h})
    return jsonify({"success": False})

@app.route("/register_doctor", methods=["POST"])
def register_doctor():
    data = request.json
    doctors = read_json(DOC_FILE)
    doctors.append(data)
    write_json(DOC_FILE, doctors)
    return jsonify({"success": True})

@app.route("/get_hospitals", methods=["GET"])
def get_hospitals():
    return jsonify(read_json(HOSP_FILE))

@app.route("/nearby_hospitals", methods=["POST"])
def nearby_hospitals():
    data = request.json
    user_lat = data.get("lat")
    user_lon = data.get("lon")
    radius_km = data.get("radius", 100)

    if user_lat is None or user_lon is None:
        return jsonify({"success": False, "message": "Location required"})

    hospitals = read_json(HOSP_FILE)
    nearby = []
    for h in hospitals:
        if "lat" not in h or "lon" not in h:
            continue
        dist = haversine(user_lat, user_lon, h["lat"], h["lon"])
        if dist <= radius_km:
            nearby.append({**h, "distance_km": round(dist, 2)})
    nearby.sort(key=lambda x: x["distance_km"])
    return jsonify({"success": True, "hospitals": nearby})

@app.route("/chatbot", methods=["POST"])
def chatbot():
    data = request.json
    symptoms = data.get("symptoms", "")
    user_lat = data.get("lat")
    user_lon = data.get("lon")

    if not symptoms:
        return jsonify({"success": False, "message": "No symptoms provided"})

    hospitals = read_json(HOSP_FILE)

    # Build hospital info — fixed to use 'speciality' (matches hospitals.json)
    hosp_lines = []
    for h in hospitals:
        name = h.get("name", "Unknown")
        spec = h.get("speciality", "General")
        beds = h.get("beds", "?")
        fac  = h.get("facilities", "")
        if user_lat and user_lon and "lat" in h and "lon" in h:
            dist = round(haversine(user_lat, user_lon, h["lat"], h["lon"]), 2)
            hosp_lines.append(f"- {name} | {spec} | {dist} km away | Beds: {beds} | Facilities: {fac}")
        else:
            hosp_lines.append(f"- {name} | {spec} | Beds: {beds} | Facilities: {fac}")

    hospital_info = "\n".join(hosp_lines) if hosp_lines else "No hospitals registered yet."

    prompt = f"""You are a helpful medical assistant for a hospital finder app called Valkyrie.

A user reports these symptoms: {symptoms}

Available hospitals near the user:
{hospital_info}

Please respond with:
1. What these symptoms might indicate (briefly, not a diagnosis).
2. Which 1-2 hospitals from the list are most suitable and why.
3. Which specialist or department they should visit.
4. An urgent warning if the symptoms sound serious.

Keep your response friendly, clear and under 150 words."""

    try:
        print(f"[Chatbot] Symptoms: {symptoms}")
        print(f"[Chatbot] Hospitals sent to AI: {hospital_info}")

        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 300,
                "messages": [{"role": "user", "content": prompt}]
            },
            timeout=20
        )

        result = response.json()
        print(f"[Chatbot] API response: {result}")

        if "content" in result and len(result["content"]) > 0:
            reply = result["content"][0]["text"]
            return jsonify({"success": True, "reply": reply})
        elif "error" in result:
            err = result["error"].get("message", "Unknown API error")
            print(f"[Chatbot] API error: {err}")
            return jsonify({"success": True, "reply": f"API Error: {err}"})
        else:
            return jsonify({"success": True, "reply": "Unexpected response from AI. Check terminal for details."})

    except Exception as e:
        print(f"[Chatbot] Exception: {e}")
        return jsonify({"success": False, "message": str(e)})

if __name__ == "__main__":
    app.run(debug=True)