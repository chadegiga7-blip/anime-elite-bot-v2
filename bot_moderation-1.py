"""
╔══════════════════════════════════════════════════════╗
║       BOT 👑 ANIME ELITE ⛩️🏯 — META WHATSAPP API    ║
╚══════════════════════════════════════════════════════╝

COMMANDES ADMIN :
    /warn @pseudo    → Avertissement manuel
    /mute @pseudo    → Sourdine 30 min
    /ban @pseudo     → Ban définitif
    /stop @pseudo    → Stop immédiat
    /@pseudo         → Appelle quelqu'un
    /pardon @pseudo  → Remet les compteurs à zéro
    /stats @pseudo   → Casier d'un membre

COMMANDES MEMBRES :
    /monrang         → Voir son rang et ses points
    /top             → Classement du groupe
    /quiz            → Lance un quiz anime
    /vote @pseudo    → Voter pour le membre du mois

SYSTÈME DE POINTS :
    - Envoyer un message          → +1 point
    - Répondre à quelqu'un        → +2 points
    - Participer au quiz          → +5 points
    - Bonne réponse quiz          → +10 points
    - Infractions                 → -5 points
"""

import json
import re
import os
import sys
import random
import hashlib
from datetime import datetime, timedelta
from flask import Flask, request, jsonify
import requests

# ─────────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────────

WHATSAPP_TOKEN    = os.environ.get("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID   = os.environ.get("PHONE_NUMBER_ID", "11926872267255028")
VERIFY_TOKEN      = os.environ.get("VERIFY_TOKEN", "animeelite2026")
NOM_GROUPE        = os.environ.get("WA_GROUPE", "👑 ANIME ELITE ⛩️🏯")

MAX_AVERTISSEMENTS = 3
MAX_MUTES          = 3
DUREE_MUTE_MIN     = 30
FICHIER_DATA       = "data.json"

MOTS_INTERDITS = [
    "idiot","idiote","imbécile","crétin","crétine","connard","connasse",
    "salaud","salope","abruti","abrutie","débile","stupide","con","conne",
    "nul","nulle","bâtard","enculé","fils de pute","va te faire",
    "ferme ta gueule","ta gueule","kalb","hmar","weld lhram","bghel",
    "stupid","moron","bastard","asshole",
]

# Rangs selon les points
RANGS = [
    (0,    "🥚 Œuf"),
    (50,   "🐣 Novice"),
    (150,  "⚔️ Genin"),
    (300,  "🗡️ Chunin"),
    (500,  "🔥 Jonin"),
    (800,  "👁️ ANBU"),
    (1200, "🌟 Kage"),
    (2000, "👑 Légend"),
]

QUESTIONS_QUIZ = [
    {"q": "Dans quel anime le personnage Naruto apparaît-il ?", "r": "naruto", "pts": 10},
    {"q": "Quel est le vrai nom de Goku dans Dragon Ball ?", "r": "kakarot", "pts": 10},
    {"q": "Dans One Piece, comment s'appelle l'équipage de Luffy ?", "r": "chapeau de paille", "pts": 10},
    {"q": "Quel est le démon renard à 9 queues scellé en Naruto ?", "r": "kurama", "pts": 10},
    {"q": "Dans Attack on Titan, comment s'appelle le titan colossal ?", "r": "armin", "pts": 10},
    {"q": "Quel personnage dit 'Je vais devenir le roi des pirates' ?", "r": "luffy", "pts": 10},
    {"q": "Dans Demon Slayer, quelle est la technique signature de Tanjiro ?", "r": "danse du dieu du feu", "pts": 10},
    {"q": "Quel anime se passe dans la ville de Soul Society ?", "r": "bleach", "pts": 10},
]

# ─────────────────────────────────────────────
#  BASE DE DONNÉES
# ─────────────────────────────────────────────

def charger():
    try:
        with open(FICHIER_DATA, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"membres": {}, "quiz_actif": None, "vote_mois": {}}

def sauver(data):
    with open(FICHIER_DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def get_membre(data, uid, nom="?"):
    if uid not in data["membres"]:
        data["membres"][uid] = {
            "nom": nom,
            "points": 0,
            "avertissements": 0,
            "mutes": 0,
            "mute_fin": None,
            "banni": False,
            "messages": 0,
            "votes": 0,
        }
    if nom != "?":
        data["membres"][uid]["nom"] = nom
    return data["membres"][uid]

def get_rang(points):
    rang = RANGS[0][1]
    for seuil, nom_rang in RANGS:
        if points >= seuil:
            rang = nom_rang
    return rang

# ─────────────────────────────────────────────
#  ENVOI DE MESSAGES WHATSAPP
# ─────────────────────────────────────────────

def envoyer_message(numero, texte):
    url = f"https://graph.facebook.com/v18.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "text",
        "text": {"body": texte}
    }
    try:
        r = requests.post(url, headers=headers, json=payload)
        print(f"[ENVOI] {numero}: {r.status_code}")
        return r.json()
    except Exception as e:
        print(f"[ERREUR ENVOI] {e}")

# ─────────────────────────────────────────────
#  DÉTECTION INSULTES
# ─────────────────────────────────────────────

def a_insulte(texte):
    t = texte.lower()
    for mot in MOTS_INTERDITS:
        if re.search(r'\b' + re.escape(mot.lower()) + r'\b', t):
            return True
    return False

def est_mute(m):
    return m["mute_fin"] and datetime.now() < datetime.fromisoformat(m["mute_fin"])

def min_restantes(m):
    if not m["mute_fin"]: return 0
    return max(0, int((datetime.fromisoformat(m["mute_fin"]) - datetime.now()).total_seconds() / 60))

# ─────────────────────────────────────────────
#  ACTIONS MODÉRATION
# ─────────────────────────────────────────────

def avertir(data, uid, nom):
    m = get_membre(data, uid, nom)
    m["avertissements"] += 1
    m["points"] = max(0, m["points"] - 5)
    n = m["avertissements"]
    sauver(data)
    if n >= MAX_AVERTISSEMENTS:
        return muter(data, uid, nom)
    return (f"⚠️ *Avertissement {n}/{MAX_AVERTISSEMENTS}* pour @{nom}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Reste respectueux 🙏 (-5 points)\n"
            f"Encore *{MAX_AVERTISSEMENTS - n}* avant la sourdine 🔇")

def muter(data, uid, nom):
    m = get_membre(data, uid, nom)
    m["mutes"] += 1
    m["avertissements"] = 0
    m["points"] = max(0, m["points"] - 10)
    m["mute_fin"] = (datetime.now() + timedelta(minutes=DUREE_MUTE_MIN)).isoformat()
    n = m["mutes"]
    sauver(data)
    if n >= MAX_MUTES:
        return bannir(data, uid, nom)
    return (f"🔇 *@{nom} est en sourdine* pour {DUREE_MUTE_MIN} min\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Mute {n}/{MAX_MUTES} (-10 points)\n"
            f"Encore {MAX_MUTES - n} mute(s) avant le ban 🚫")

def bannir(data, uid, nom):
    m = get_membre(data, uid, nom)
    m["banni"] = True
    sauver(data)
    return (f"🚫 *@{nom} a été banni*\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Trop d'infractions. Au revoir 👋")

def gracier(data, uid, nom, admin):
    m = get_membre(data, uid, nom)
    m.update({"avertissements": 0, "mutes": 0, "mute_fin": None, "banni": False})
    sauver(data)
    return f"✅ *@{nom} gracié* par @{admin}. Nouvelle chance ! 🕊️"

def stop_cmd(data, uid, nom, admin):
    sauver(data)
    return (f"🛑 *STOP @{nom}*\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"L'admin @{admin} te demande d'arrêter.\n"
            f"Prochain écart = mute direct ⚠️")

def appeler(nom_cible, admin):
    return (f"📢 @{nom_cible} !\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"L'admin @{admin} te demande de te manifester 👀")

def stats(data, uid, nom):
    m = get_membre(data, uid, nom)
    return (f"📊 *Casier de @{nom}*\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ Avertissements : {m['avertissements']}/{MAX_AVERTISSEMENTS}\n"
            f"🔇 Mutes : {m['mutes']}/{MAX_MUTES}\n"
            f"⏱️ Mute actif : {'Oui (' + str(min_restantes(m)) + ' min)' if est_mute(m) else 'Non'}\n"
            f"🚫 Banni : {'Oui' if m['banni'] else 'Non'}\n"
            f"⭐ Points : {m['points']} | Rang : {get_rang(m['points'])}")

# ─────────────────────────────────────────────
#  COMMANDES MEMBRES
# ─────────────────────────────────────────────

def mon_rang(data, uid, nom):
    m = get_membre(data, uid, nom)
    pts = m["points"]
    rang = get_rang(pts)
    # Prochain rang
    prochain = None
    for seuil, nom_rang in RANGS:
        if pts < seuil:
            prochain = (seuil, nom_rang)
            break
    msg = (f"🎖️ *Rang de @{nom}*\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
           f"⭐ Points : {pts}\n"
           f"🏅 Rang actuel : {rang}\n"
           f"💬 Messages envoyés : {m['messages']}\n")
    if prochain:
        msg += f"🎯 Prochain rang : {prochain[1]} ({prochain[0] - pts} pts restants)"
    else:
        msg += "👑 Tu es au rang maximum !"
    return msg

def top_classement(data):
    membres = data["membres"]
    if not membres:
        return "📊 Aucun membre classé pour l'instant !"
    sorted_m = sorted(membres.values(), key=lambda x: x["points"], reverse=True)[:10]
    msg = "🏆 *TOP 10 — ANIME ELITE*\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
    medailles = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    for i, m in enumerate(sorted_m):
        msg += f"{medailles[i]} @{m['nom']} — {m['points']} pts — {get_rang(m['points'])}\n"
    return msg

def lancer_quiz(data):
    q = random.choice(QUESTIONS_QUIZ)
    data["quiz_actif"] = {
        "question": q["q"],
        "reponse": q["r"],
        "pts": q["pts"],
        "expire": (datetime.now() + timedelta(minutes=5)).isoformat()
    }
    sauver(data)
    return (f"🎮 *QUIZ ANIME !*\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"❓ {q['q']}\n\n"
            f"⏱️ Vous avez 5 minutes !\n"
            f"🏆 Récompense : {q['pts']} points")

def verifier_quiz(data, uid, nom, texte):
    quiz = data.get("quiz_actif")
    if not quiz:
        return None
    if datetime.now() > datetime.fromisoformat(quiz["expire"]):
        data["quiz_actif"] = None
        sauver(data)
        return None
    if quiz["reponse"].lower() in texte.lower():
        m = get_membre(data, uid, nom)
        m["points"] += quiz["pts"]
        data["quiz_actif"] = None
        sauver(data)
        return (f"🎉 *@{nom} a trouvé la bonne réponse !*\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"✅ Réponse : {quiz['reponse'].capitalize()}\n"
                f"⭐ +{quiz['pts']} points ! Total : {m['points']} pts\n"
                f"🏅 Rang : {get_rang(m['points'])}")
    return None

def voter(data, uid_votant, nom_votant, nom_cible):
    mois = datetime.now().strftime("%Y-%m")
    if mois not in data.get("vote_mois", {}):
        data["vote_mois"] = {mois: {}}
    votes = data["vote_mois"][mois]
    if uid_votant in votes:
        return f"❌ @{nom_votant}, tu as déjà voté ce mois-ci !"
    votes[uid_votant] = nom_cible
    # Compte les votes pour la cible
    nb_votes = sum(1 for v in votes.values() if v.lower() == nom_cible.lower())
    sauver(data)
    return (f"🗳️ *@{nom_votant} a voté pour @{nom_cible}*\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"@{nom_cible} a maintenant {nb_votes} vote(s) ce mois ! 🌟")

# ─────────────────────────────────────────────
#  TRAITEMENT MESSAGE
# ─────────────────────────────────────────────

def traiter(uid, nom, texte, est_admin=False):
    data  = charger()
    m     = get_membre(data, uid, nom)

    if m["banni"]: return None
    if est_mute(m): return f"🔇 @{nom}, sourdine encore {min_restantes(m)} min."

    texte = texte.strip()

    # Ajoute des points pour chaque message
    m["messages"] += 1
    m["points"]   += 1
    sauver(data)

    # Vérifie si c'est une réponse au quiz
    rep_quiz = verifier_quiz(data, uid, nom, texte)
    if rep_quiz:
        return rep_quiz

    # ── Commandes ──
    if texte.startswith("/"):
        parties = texte.split()
        cmd     = parties[0].lower()
        cible   = parties[1].lstrip("@") if len(parties) > 1 else None

        # Commandes membres (tout le monde)
        if cmd == "/monrang":
            return mon_rang(data, uid, nom)

        if cmd == "/top":
            return top_classement(data)

        if cmd == "/quiz":
            if data.get("quiz_actif"):
                return f"🎮 Un quiz est déjà en cours ! Réponds à la question !"
            return lancer_quiz(data)

        if cmd == "/vote":
            if not cible:
                return "❌ Précise qui tu veux voter. Ex : /vote @pseudo"
            return voter(data, uid, nom, cible)

        # Commandes admin uniquement
        if not est_admin:
            return "❌ Commandes réservées aux admins."

        if cmd.startswith("/@"):
            nom_cible = cmd[2:] or cible
            return appeler(nom_cible, nom) if nom_cible else "❌ Ex : /@pseudo"

        if not cible:
            return "❌ Précise un pseudo. Ex : /warn @pseudo"

        cuid = next((k for k, v in data["membres"].items() if v.get("nom","").lower() == cible.lower()), cible)

        if cmd == "/warn":   return avertir(data, cuid, cible)
        if cmd == "/mute":   return muter(data, cuid, cible)
        if cmd == "/ban":    return bannir(data, cuid, cible)
        if cmd == "/pardon": return gracier(data, cuid, cible, nom)
        if cmd == "/stop":   return stop_cmd(data, cuid, cible, nom)
        if cmd == "/stats":  return stats(data, cuid, cible)

        return ("❓ *Commandes disponibles :*\n"
                "👮 Admin : /warn /mute /ban /stop /pardon /stats /@pseudo\n"
                "👥 Membres : /monrang /top /quiz /vote")

    # ── Détection insultes ──
    if a_insulte(texte):
        return avertir(data, uid, nom)

    return None

# ─────────────────────────────────────────────
#  SERVEUR FLASK (WEBHOOK)
# ─────────────────────────────────────────────

app = Flask(__name__)

@app.route("/webhook", methods=["GET"])
def verify_webhook():
    """Vérification du webhook par Meta"""
    mode      = request.args.get("hub.mode")
    token     = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        print("✅ Webhook vérifié !")
        return challenge, 200
    return "❌ Token invalide", 403

@app.route("/webhook", methods=["POST"])
def webhook():
    """Reçoit les messages WhatsApp"""
    data = request.get_json()
    print(f"[WEBHOOK] Reçu: {json.dumps(data)[:200]}")

    try:
        entry    = data["entry"][0]
        changes  = entry["changes"][0]
        value    = changes["value"]

        if "messages" not in value:
            return jsonify({"status": "ok"})

        message  = value["messages"][0]
        uid      = message["from"]
        texte    = message.get("text", {}).get("body", "")
        nom      = value.get("contacts", [{}])[0].get("profile", {}).get("name", uid)
        est_admin = False  # À améliorer avec l'API Groups

        if not texte:
            return jsonify({"status": "ok"})

        print(f"[MSG] {nom} ({uid}): {texte[:80]}")

        reponse = traiter(uid, nom, texte, est_admin)
        if reponse:
            envoyer_message(uid, reponse)
            print(f"[BOT] ➜ {reponse[:60]}")

    except Exception as e:
        print(f"⚠️ Erreur: {e}")
        import traceback
        traceback.print_exc()

    return jsonify({"status": "ok"})

@app.route("/", methods=["GET"])
def home():
    return "🤖 Bot ANIME ELITE actif !", 200

# ─────────────────────────────────────────────
#  LANCEMENT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  BOT 👑 ANIME ELITE ⛩️🏯 — META API")
    print("=" * 55)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
