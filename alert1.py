import time, json, random, os, re, requests
from datetime import datetime, timedelta
from collections import Counter, defaultdict
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import pyttsx3


class AdvancedFacebookAlertSystem:
    def __init__(self, email, password, api_key=None, cx=None):
        self.email = email
        self.password = password
        self.driver = None
        self.data_file = "facebook_posts_history.json"
        self.alerts_file = "alerts_log.json"
        self.tts_engine = pyttsx3.init()
        
        # Configuration API Google Custom Search
        self.api_key = api_key
        self.cx = cx
        
        # Mots-clés suspects à surveiller
        self.suspect_keywords = {
            "manifestation": 10,  # Score de criticité
            "marche": 8,
            "insurrection": 15,
            "révolution": 12,
            "protestation": 9,
            "grève": 7,
            "rassemblement": 8,
            "émeute": 14,
            "soulèvement": 13,
            "boycott": 6,
            "débrayage": 7,
            "blocage": 8,
            "occupation": 9,
            "résistance": 10,
            "mobilisation": 8,
            "meeting": 5,
            "sit-in": 7,
        }
        
        # Mots-clés pour détection de sondages suspects
        self.fake_poll_indicators = [
            "sondage", "qui vote", "qui gagne", "quel candidat",
            "votre choix", "ton choix", "votez pour", "vote pour",
            "selon vous", "d'après vous", "percentage", "pourcentage"
        ]
        
        # Localités camerounaises par région
        self.geo_locations = {
            "Centre": ["Yaoundé", "Mbalmayo", "Obala", "Akonolinga", "Bafia", "Mfou", "Ngoumou"],
            "Littoral": ["Douala", "Edéa", "Nkongsamba", "Dibombari", "Manoka"],
            "Ouest": ["Bafoussam", "Dschang", "Mbouda", "Bandjoun", "Foumban", "Bafang"],
            "Nord-Ouest": ["Bamenda", "Kumbo", "Wum", "Ndop", "Bali"],
            "Sud-Ouest": ["Buea", "Limbe", "Kumba", "Mamfe", "Tiko"],
            "Adamaoua": ["Ngaoundéré", "Meiganga", "Tibati", "Banyo"],
            "Nord": ["Garoua", "Guider", "Figuil", "Lagdo"],
            "Extrême-Nord": ["Maroua", "Mokolo", "Kousseri", "Yagoua", "Mora"],
            "Est": ["Bertoua", "Batouri", "Abong-Mbang", "Yokadouma"],
            "Sud": ["Ebolowa", "Kribi", "Sangmélima", "Ambam", "Campo"]
        }
        
        # Compteurs géographiques
        self.geo_alerts = defaultdict(lambda: defaultdict(int))
        self.keyword_trends = defaultdict(lambda: defaultdict(list))
        
        self.setup_voice()
        
    def setup_voice(self):
        """Configure la voix pour les annonces"""
        self.tts_engine.setProperty('rate', 150)
        self.tts_engine.setProperty('volume', 0.9)
        voices = self.tts_engine.getProperty('voices')
        for voice in voices:
            if 'french' in voice.name.lower() or 'fr' in voice.id.lower():
                self.tts_engine.setProperty('voice', voice.id)
                break

    def announce(self, message, priority="normal"):
        """Annonce un message vocalement avec priorité"""
        prefix = "🚨 ALERTE CRITIQUE" if priority == "critical" else "🔊 ANNONCE"
        print(f"{prefix}: {message}")
        
        if priority == "critical":
            # Répéter 2 fois pour les alertes critiques
            for _ in range(2):
                self.tts_engine.say(message)
                self.tts_engine.runAndWait()
                time.sleep(0.5)
        else:
            self.tts_engine.say(message)
            self.tts_engine.runAndWait()

    def load_history(self):
        """Charge l'historique des publications"""
        if os.path.exists(self.data_file):
            with open(self.data_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def save_history(self, history):
        """Sauvegarde l'historique des publications"""
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(history, f, indent=4, ensure_ascii=False)

    def log_alert(self, alert_data):
        """Enregistre une alerte dans le fichier de logs"""
        alerts = []
        if os.path.exists(self.alerts_file):
            with open(self.alerts_file, 'r', encoding='utf-8') as f:
                alerts = json.load(f)
        
        alert_data["timestamp"] = datetime.now().isoformat()
        alerts.append(alert_data)
        
        with open(self.alerts_file, 'w', encoding='utf-8') as f:
            json.dump(alerts, f, indent=4, ensure_ascii=False)

    def detect_location(self, text):
        """Détecte les localités mentionnées dans le texte"""
        detected_locations = []
        text_lower = text.lower()
        
        for region, cities in self.geo_locations.items():
            for city in cities:
                if city.lower() in text_lower:
                    detected_locations.append({
                        "ville": city,
                        "region": region
                    })
        
        return detected_locations

    def analyze_suspect_keywords(self, text):
        """Analyse le texte pour détecter les mots-clés suspects"""
        text_lower = text.lower()
        detected = {}
        total_score = 0
        
        for keyword, score in self.suspect_keywords.items():
            count = len(re.findall(r'\b' + re.escape(keyword) + r'\b', text_lower))
            if count > 0:
                detected[keyword] = {
                    "count": count,
                    "score": score * count
                }
                total_score += score * count
        
        return detected, total_score

    def detect_fake_poll(self, text):
        """Détecte si le post contient un sondage suspect"""
        text_lower = text.lower()
        indicators_found = []
        
        for indicator in self.fake_poll_indicators:
            if indicator in text_lower:
                indicators_found.append(indicator)
        
        # Vérifier la présence de pourcentages ou chiffres
        has_numbers = bool(re.search(r'\d+%|\d+\s*pour\s*cent', text_lower))
        
        return len(indicators_found) >= 2 or (len(indicators_found) >= 1 and has_numbers), indicators_found

    def search_google_custom(self, query, date_restrict="w1"):
        """Recherche sur Google Custom Search API"""
        if not self.api_key or not self.cx:
            return []
        
        url = "https://www.googleapis.com/customsearch/v1"
        params = {
            "key": self.api_key,
            "cx": self.cx,
            "q": query,
            "dateRestrict": date_restrict,
            "num": 10
        }
        
        try:
            response = requests.get(url, params=params, timeout=10)
            data = response.json()
            
            if "error" in data:
                print(f"⚠️ Erreur API: {data['error']['message']}")
                return []
            
            results = []
            social_domains = ["facebook.com", "twitter.com", "instagram.com"]
            
            for item in data.get("items", []):
                link = item.get("link", "")
                if any(domain in link for domain in social_domains):
                    results.append({
                        "title": item.get("title"),
                        "link": link,
                        "snippet": item.get("snippet"),
                    })
            
            return results
        except Exception as e:
            print(f"⚠️ Erreur recherche Google: {str(e)}")
            return []

    def setup_driver(self):
        options = Options()
        options.add_argument("--disable-notifications")
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--log-level=3")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=options)
        print("✓ Driver initialisé")

    def human_delay(self, a=2, b=5):
        time.sleep(random.uniform(a, b))

    def login(self):
        self.driver.get("https://www.facebook.com/")
        time.sleep(3)
        print("🔐 Connexion à Facebook...")
        self.driver.find_element(By.ID, "email").send_keys(self.email)
        self.driver.find_element(By.ID, "pass").send_keys(self.password)
        self.driver.find_element(By.NAME, "login").click()
        time.sleep(8)
        print("✓ Connecté avec succès!\n")

    def scroll_page(self, num_scrolls=3):
        for i in range(num_scrolls):
            self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.END)
            time.sleep(2)

    def extract_post_data(self, post):
        try:
            text_element = post.find_element(By.XPATH, ".//div[contains(@data-ad-comet-preview,'message') or @data-ad-preview='message']")
            text = text_element.text.strip()
        except:
            text = ""

        try:
            author = post.find_element(By.XPATH, ".//h2//span//strong//span").text
        except:
            author = "Inconnu"

        try:
            date = post.find_element(By.XPATH, ".//a[contains(@href,'/posts/') or contains(@aria-label,'')]/abbr").get_attribute("aria-label")
        except:
            date = "Non disponible"

        try:
            url = post.find_element(By.XPATH, ".//a[contains(@href,'/posts/')]").get_attribute("href")
        except:
            url = ""

        return {
            "auteur": author,
            "texte": text,
            "date": date,
            "url": url,
            "timestamp": datetime.now().isoformat()
        }

    def create_post_id(self, post_data):
        """Crée un ID unique pour chaque post"""
        if post_data["url"]:
            return post_data["url"].split('/')[-1].split('?')[0]
        return str(hash(post_data["texte"][:100] + post_data["date"]))

    def analyze_post(self, post_data):
        """Analyse complète d'un post"""
        analysis = {
            "locations": [],
            "suspect_keywords": {},
            "risk_score": 0,
            "is_fake_poll": False,
            "poll_indicators": [],
            "alerts": []
        }
        
        text = post_data["texte"]
        
        # 1. Détection géographique
        locations = self.detect_location(text)
        analysis["locations"] = locations
        
        # 2. Analyse des mots-clés suspects
        keywords, score = self.analyze_suspect_keywords(text)
        analysis["suspect_keywords"] = keywords
        analysis["risk_score"] = score
        
        # 3. Détection de faux sondages
        is_poll, indicators = self.detect_fake_poll(text)
        analysis["is_fake_poll"] = is_poll
        analysis["poll_indicators"] = indicators
        
        # 4. Génération d'alertes
        if score >= 20:
            alert_msg = f"⚠️ NIVEAU DE RISQUE ÉLEVÉ (Score: {score})"
            analysis["alerts"].append(alert_msg)
            
        if is_poll:
            alert_msg = "🚨 SONDAGE SUSPECT DÉTECTÉ"
            analysis["alerts"].append(alert_msg)
        
        if locations and keywords:
            for loc in locations:
                # Incrémenter le compteur géographique
                self.geo_alerts[loc["region"]][loc["ville"]] += score
                
                # Enregistrer la tendance
                for kw in keywords.keys():
                    self.keyword_trends[loc["ville"]][kw].append(datetime.now())
                
                alert_msg = f"📍 ALERTE GÉOGRAPHIQUE: Activité suspecte à {loc['ville']} ({loc['region']})"
                analysis["alerts"].append(alert_msg)
        
        return analysis

    def check_geographic_trends(self):
        """Vérifie les tendances géographiques et génère des alertes"""
        critical_alerts = []
        
        for region, cities in self.geo_alerts.items():
            for city, score in cities.items():
                if score >= 50:  # Seuil critique
                    # Vérifier la fréquence récente
                    recent_keywords = []
                    for kw, timestamps in self.keyword_trends[city].items():
                        # Compter les occurrences dans les dernières 2 heures
                        recent = [t for t in timestamps if datetime.now() - t < timedelta(hours=2)]
                        if len(recent) >= 3:
                            recent_keywords.append(kw)
                    
                    if recent_keywords:
                        alert = {
                            "type": "geographic_trend",
                            "city": city,
                            "region": region,
                            "score": score,
                            "keywords": recent_keywords,
                            "message": f"ALERTE CRITIQUE: Activité anormale à {city} ({region}). Mots-clés répétés: {', '.join(recent_keywords)}"
                        }
                        critical_alerts.append(alert)
        
        return critical_alerts

    def check_page_for_new_posts(self, page_url, num_scrolls=3):
        """Vérifie une page et analyse les nouvelles publications"""
        print(f"\n{'='*80}")
        print(f"📍 VÉRIFICATION: {page_url}")
        print('='*80)
        
        self.driver.get(page_url)
        time.sleep(4)
        self.scroll_page(num_scrolls)
        
        posts = self.driver.find_elements(By.CSS_SELECTOR, "div[role='article']")
        print(f"   Posts trouvés: {len(posts)}")
        
        history = self.load_history()
        page_key = page_url.split('/')[-1].split('?')[0]
        
        if page_key not in history:
            history[page_key] = {
                "url": page_url,
                "posts": {},
                "last_check": datetime.now().isoformat()
            }
        
        new_posts = []
        existing_post_ids = set(history[page_key]["posts"].keys())
        
        for post in posts[:10]:
            post_data = self.extract_post_data(post)
            
            if post_data["texte"]:
                post_id = self.create_post_id(post_data)
                
                if post_id not in existing_post_ids:
                    # Analyse complète du post
                    analysis = self.analyze_post(post_data)
                    post_data["analysis"] = analysis
                    
                    new_posts.append(post_data)
                    history[page_key]["posts"][post_id] = post_data
                    
                    # Affichage et annonces
                    print(f"\n   🆕 NOUVEAU POST détecté!")
                    print(f"      Auteur: {post_data['auteur']}")
                    print(f"      Date: {post_data['date']}")
                    print(f"      Aperçu: {post_data['texte'][:100]}...")
                    
                    # Afficher l'analyse
                    if analysis["risk_score"] > 0:
                        print(f"      ⚠️ Score de risque: {analysis['risk_score']}")
                        print(f"      🔍 Mots-clés: {list(analysis['suspect_keywords'].keys())}")
                    
                    if analysis["locations"]:
                        locs = [f"{l['ville']} ({l['region']})" for l in analysis["locations"]]
                        print(f"      📍 Localités: {', '.join(locs)}")
                    
                    if analysis["is_fake_poll"]:
                        print(f"      🚨 SONDAGE SUSPECT")
                    
                    # Annonces vocales
                    for alert in analysis["alerts"]:
                        priority = "critical" if "CRITIQUE" in alert or analysis["risk_score"] >= 30 else "normal"
                        self.announce(alert, priority)
                        self.log_alert({
                            "post_id": post_id,
                            "author": post_data['auteur'],
                            "alert": alert,
                            "analysis": analysis
                        })
                        time.sleep(1)
        
        history[page_key]["last_check"] = datetime.now().isoformat()
        self.save_history(history)
        
        return new_posts

    def monitor_accounts(self, accounts_list, check_interval=300, keywords_to_search=None):
        """
        Surveille en continu avec analyse avancée
        
        accounts_list: Liste d'URLs de pages/profils Facebook
        check_interval: Intervalle entre vérifications (secondes)
        keywords_to_search: Liste de mots-clés pour recherche Google (optionnel)
        """
        print("\n" + "="*80)
        print("🚨 SYSTÈME D'ALERTE AVANCÉ ACTIVÉ 🚨")
        print("="*80)
        self.announce("Système d'alerte Facebook avancé activé")
        
        cycle = 0
        
        try:
            while True:
                cycle += 1
                print(f"\n{'='*80}")
                print(f"🔄 CYCLE #{cycle} - {datetime.now().strftime('%H:%M:%S')}")
                print('='*80)
                
                total_new_posts = 0
                critical_posts = 0
                
                # 1. Surveillance Facebook
                for account_url in accounts_list:
                    try:
                        new_posts = self.check_page_for_new_posts(account_url, num_scrolls=2)
                        total_new_posts += len(new_posts)
                        
                        for post in new_posts:
                            if post.get("analysis", {}).get("risk_score", 0) >= 20:
                                critical_posts += 1
                        
                        self.human_delay(3, 5)
                    except Exception as e:
                        print(f"   ⚠️ Erreur sur {account_url}: {str(e)}")
                        continue
                
                # 2. Vérification des tendances géographiques
                geo_alerts = self.check_geographic_trends()
                if geo_alerts:
                    print(f"\n{'='*80}")
                    print("🗺️ ALERTES GÉOGRAPHIQUES CRITIQUES")
                    print('='*80)
                    for alert in geo_alerts:
                        print(f"\n{alert['message']}")
                        print(f"Score cumulé: {alert['score']}")
                        self.announce(alert['message'], priority="critical")
                        self.log_alert(alert)
                
                # 3. Recherche Google (si API configurée)
                if self.api_key and keywords_to_search:
                    print(f"\n{'='*80}")
                    print("🔍 RECHERCHE GOOGLE CUSTOM")
                    print('='*80)
                    for keyword in keywords_to_search:
                        results = self.search_google_custom(keyword)
                        if results:
                            print(f"\n📌 Résultats pour '{keyword}': {len(results)} trouvés")
                            for r in results[:3]:
                                print(f"   - {r['title']}")
                                print(f"     {r['link']}")
                
                # 4. Résumé du cycle
                print(f"\n{'='*80}")
                print("📊 RÉSUMÉ DU CYCLE")
                print('='*80)
                print(f"✓ Nouveaux posts: {total_new_posts}")
                print(f"⚠️ Posts critiques: {critical_posts}")
                print(f"🗺️ Alertes géographiques: {len(geo_alerts)}")
                
                if critical_posts > 0:
                    summary = f"{critical_posts} publication{'s' if critical_posts > 1 else ''} critique{'s' if critical_posts > 1 else ''} détectée{'s' if critical_posts > 1 else ''}"
                    self.announce(summary, priority="critical")
                
                print(f"\n⏰ Prochaine vérification dans {check_interval//60} minutes...")
                time.sleep(check_interval)
                
        except KeyboardInterrupt:
            print("\n\n🛑 Surveillance arrêtée par l'utilisateur")
            self.announce("Surveillance arrêtée")
            self.generate_report()

    def generate_report(self):
        """Génère un rapport des alertes"""
        if not os.path.exists(self.alerts_file):
            return
        
        with open(self.alerts_file, 'r', encoding='utf-8') as f:
            alerts = json.load(f)
        
        print("\n" + "="*80)
        print("📋 RAPPORT DES ALERTES")
        print("="*80)
        print(f"Total d'alertes: {len(alerts)}")
        
        # Top localités
        locations_counter = Counter()
        for alert in alerts:
            if "analysis" in alert and "locations" in alert["analysis"]:
                for loc in alert["analysis"]["locations"]:
                    locations_counter[f"{loc['ville']} ({loc['region']})"] += 1
        
        if locations_counter:
            print("\n🗺️ Top 5 des localités surveillées:")
            for loc, count in locations_counter.most_common(5):
                print(f"   {loc}: {count} mentions")

    def close(self):
        print("\n✓ Fermeture du navigateur")
        if self.driver:
            self.driver.quit()


if __name__ == "__main__":
    print("""
╔════════════════════════════════════════════════════════════════╗
║     🔔 SYSTÈME D'ALERTE FACEBOOK AVANCÉ AVEC ANALYSE 🔔       ║
╚════════════════════════════════════════════════════════════════╝

Fonctionnalités:
✓ Détection de mots-clés suspects (manifestation, insurrection, etc.)
✓ Analyse géographique en temps réel
✓ Détection de faux sondages
✓ Alertes vocales avec niveaux de priorité
✓ Intégration Google Custom Search (optionnel)
✓ Rapport détaillé des tendances

⚠️  AVERTISSEMENT: Usage strictement personnel et éducatif
    """)
    
    input("Appuyez sur Entrée pour démarrer...")

    # Configuration
    EMAIL = "bernadettemvogoprincesse@gmail.com"
    PASSWORD = "Root_-4415$4415fhdyz$"
    
    # API Google (optionnel - mettre None si pas d'API)
    API_KEY = "AIzaSyBoEz82E56luhlY-uJCY0-FQrNldKQmhL4"
    CX = "962ef61e4cd3740ec"
    
    # Mots-clés à rechercher sur Google (optionnel)
    GOOGLE_KEYWORDS = ["élection Cameroun", "manifestation Yaoundé", "grève Cameroun"]
    
    # Liste des comptes à surveiller
    ACCOUNTS_TO_MONITOR = [
        "https://www.facebook.com/kamoua.lapanthere.1",
        "https://www.facebook.com/chivas.chouta",
        "https://www.facebook.com/borisbertolt.vonsiandje",
        "https://www.facebook.com/Maurice.kamto.officiel",
        "https://www.facebook.com/Paulchouta",
        "https://www.facebook.com/elecamofficial",
        # ... ajoutez les autres comptes
    ]
    
    CHECK_INTERVAL = 300  # 5 minutes
    
    # Lancement
    alert_system = AdvancedFacebookAlertSystem(EMAIL, PASSWORD, API_KEY, CX)
    
    try:
        alert_system.setup_driver()
        alert_system.login()
        
        print("\nQue voulez-vous faire?")
        print("1. Scan initial (créer l'historique)")
        print("2. Surveillance continue avec analyse avancée")
        choice = input("\nVotre choix (1 ou 2): ").strip()
        
        if choice == "1":
            for account in ACCOUNTS_TO_MONITOR:
                alert_system.check_page_for_new_posts(account, num_scrolls=3)
                alert_system.human_delay(3, 5)
        else:
            alert_system.monitor_accounts(
                ACCOUNTS_TO_MONITOR, 
                CHECK_INTERVAL,
                GOOGLE_KEYWORDS
            )
            
    except Exception as e:
        print(f"\n❌ Erreur: {str(e)}")
    finally:
        alert_system.close()
        print("\n👋 Programme terminé")