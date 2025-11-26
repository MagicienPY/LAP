import streamlit as st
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
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from threading import Thread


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
        
        # État de surveillance
        self.is_monitoring = False
        self.stats = {
            "total_posts": 0,
            "critical_posts": 0,
            "geo_alerts": 0,
            "fake_polls": 0
        }
        
        # Mots-clés suspects
        self.suspect_keywords = {
            "manifestation": 10, "marche": 8, "insurrection": 15,
            "révolution": 12, "protestation": 9, "grève": 7,
            "rassemblement": 8, "émeute": 14, "soulèvement": 13,
            "boycott": 6, "débrayage": 7, "blocage": 8,
            "occupation": 9, "résistance": 10, "mobilisation": 8,
            "meeting": 5, "sit-in": 7,"massivement": 6, "urgence": 5,
        }
        
        # Indicateurs de faux sondages
        self.fake_poll_indicators = [
            "sondage", "qui vote", "qui gagne", "quel candidat",
            "votre choix", "ton choix", "votez pour", "vote pour",
            "selon vous", "d'après vous", "percentage", "pourcentage"
        ]
        
        # Localités camerounaises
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
        """Configure la voix"""
        try:
            self.tts_engine.setProperty('rate', 150)
            self.tts_engine.setProperty('volume', 0.9)
            voices = self.tts_engine.getProperty('voices')
            for voice in voices:
                if 'french' in voice.name.lower() or 'fr' in voice.id.lower():
                    self.tts_engine.setProperty('voice', voice.id)
                    break
        except:
            pass

    def announce(self, message, priority="normal"):
        """Annonce vocalement"""
        try:
            if priority == "critical":
                for _ in range(2):
                    self.tts_engine.say(message)
                    self.tts_engine.runAndWait()
                    time.sleep(0.5)
            else:
                self.tts_engine.say(message)
                self.tts_engine.runAndWait()
        except:
            pass

    def load_history(self):
        if os.path.exists(self.data_file):
            with open(self.data_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def save_history(self, history):
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(history, f, indent=4, ensure_ascii=False)

    def log_alert(self, alert_data):
        alerts = []
        if os.path.exists(self.alerts_file):
            with open(self.alerts_file, 'r', encoding='utf-8') as f:
                alerts = json.load(f)
        
        alert_data["timestamp"] = datetime.now().isoformat()
        alerts.append(alert_data)
        
        with open(self.alerts_file, 'w', encoding='utf-8') as f:
            json.dump(alerts, f, indent=4, ensure_ascii=False)

    def detect_location(self, text):
        detected_locations = []
        text_lower = text.lower()
        
        for region, cities in self.geo_locations.items():
            for city in cities:
                if city.lower() in text_lower:
                    detected_locations.append({"ville": city, "region": region})
        
        return detected_locations

    def analyze_suspect_keywords(self, text):
        text_lower = text.lower()
        detected = {}
        total_score = 0
        
        for keyword, score in self.suspect_keywords.items():
            count = len(re.findall(r'\b' + re.escape(keyword) + r'\b', text_lower))
            if count > 0:
                detected[keyword] = {"count": count, "score": score * count}
                total_score += score * count
        
        return detected, total_score

    def detect_fake_poll(self, text):
        text_lower = text.lower()
        indicators_found = []
        
        for indicator in self.fake_poll_indicators:
            if indicator in text_lower:
                indicators_found.append(indicator)
        
        has_numbers = bool(re.search(r'\d+%|\d+\s*pour\s*cent', text_lower))
        return len(indicators_found) >= 2 or (len(indicators_found) >= 1 and has_numbers), indicators_found

    def setup_driver(self):
        options = Options()
        options.add_argument("--disable-notifications")
        options.add_argument("--headless")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--log-level=3")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=options)

    def login(self):
        self.driver.get("https://www.facebook.com/")
        time.sleep(3)
        self.driver.find_element(By.ID, "email").send_keys(self.email)
        self.driver.find_element(By.ID, "pass").send_keys(self.password)
        self.driver.find_element(By.NAME, "login").click()
        time.sleep(8)

    def scroll_page(self, num_scrolls=3):
        for i in range(num_scrolls):
            self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.END)
            time.sleep(2)

    def extract_post_data(self, post):
        try:
            text_element = post.find_element(By.XPATH, ".//div[contains(@data-ad-comet-preview,'message')]")
            text = text_element.text.strip()
        except:
            text = ""

        try:
            author = post.find_element(By.XPATH, ".//h2//span//strong//span").text
        except:
            author = "Inconnu"

        try:
            date = post.find_element(By.XPATH, ".//a[contains(@href,'/posts/')]/abbr").get_attribute("aria-label")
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

    def analyze_post(self, post_data):
        analysis = {
            "locations": [],
            "suspect_keywords": {},
            "risk_score": 0,
            "is_fake_poll": False,
            "poll_indicators": [],
            "alerts": []
        }
        
        text = post_data["texte"]
        
        locations = self.detect_location(text)
        analysis["locations"] = locations
        
        keywords, score = self.analyze_suspect_keywords(text)
        analysis["suspect_keywords"] = keywords
        analysis["risk_score"] = score
        
        is_poll, indicators = self.detect_fake_poll(text)
        analysis["is_fake_poll"] = is_poll
        analysis["poll_indicators"] = indicators
        
        if score >= 20:
            analysis["alerts"].append(f"⚠️ RISQUE ÉLEVÉ (Score: {score})")
            
        if is_poll:
            analysis["alerts"].append("🚨 SONDAGE SUSPECT")
            self.stats["fake_polls"] += 1
        
        if locations and keywords:
            for loc in locations:
                self.geo_alerts[loc["region"]][loc["ville"]] += score
                
                for kw in keywords.keys():
                    self.keyword_trends[loc["ville"]][kw].append(datetime.now())
                
                analysis["alerts"].append(f"📍 Activité à {loc['ville']} ({loc['region']})")
        
        return analysis

    def check_page_for_new_posts(self, page_url, progress_callback=None):
        self.driver.get(page_url)
        time.sleep(4)
        self.scroll_page(2)
        
        posts = self.driver.find_elements(By.CSS_SELECTOR, "div[role='article']")
        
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
        
        for idx, post in enumerate(posts[:10]):
            if progress_callback:
                progress_callback(idx + 1, len(posts[:10]))
            
            post_data = self.extract_post_data(post)
            
            if post_data["texte"]:
                post_id = str(hash(post_data["texte"][:100] + post_data["date"]))
                
                if post_id not in existing_post_ids:
                    analysis = self.analyze_post(post_data)
                    post_data["analysis"] = analysis
                    
                    new_posts.append(post_data)
                    history[page_key]["posts"][post_id] = post_data
                    
                    self.stats["total_posts"] += 1
                    if analysis["risk_score"] >= 20:
                        self.stats["critical_posts"] += 1
                    
                    for alert in analysis["alerts"]:
                        priority = "critical" if analysis["risk_score"] >= 30 else "normal"
                        self.announce(f"{post_data['auteur']}: {alert}", priority)
                        self.log_alert({
                            "post_id": post_id,
                            "author": post_data['auteur'],
                            "alert": alert,
                            "analysis": analysis
                        })
        
        history[page_key]["last_check"] = datetime.now().isoformat()
        self.save_history(history)
        
        return new_posts

    def close(self):
        if self.driver:
            self.driver.quit()


# Interface Streamlit
def main():
    st.set_page_config(
        page_title="🔔 Système d'Alerte Facebook",
        page_icon="🔔",
        layout="wide"
    )
    
    # CSS personnalisé
    st.markdown("""
    <style>
    .big-font {font-size:30px !important; font-weight:bold;}
    .alert-critical {background-color:#ff4444; padding:10px; border-radius:5px; color:white;}
    .alert-warning {background-color:#ffaa00; padding:10px; border-radius:5px;}
    .alert-info {background-color:#0088ff; padding:10px; border-radius:5px; color:white;}
    </style>
    """, unsafe_allow_html=True)
    
    st.markdown('<p class="big-font">🔔 Système d\'Alerte Facebook Avancé</p>', unsafe_allow_html=True)
    
    # Sidebar - Configuration
    with st.sidebar:
        st.header("⚙️ Configuration")
        
        with st.expander("🔐 Identifiants Facebook", expanded=True):
            email = st.text_input("Email", value="johnabess71@gmail.com")#bernadettemvogoprincesse@gmail.com
            password = st.text_input("Mot de passe", type="password", value="carelle237")#Root_-4415$4415fhdyz$
        
        with st.expander("🌐 API Google (optionnel)"):
            api_key = st.text_input("API Key", value="AIzaSyBoEz82E56luhlY-uJCY0-FQrNldKQmhL4")
            cx = st.text_input("CX", value="962ef61e4cd3740ec")
        
        with st.expander("⏱️ Paramètres de surveillance"):
            check_interval = st.slider("Intervalle (minutes)", 1, 60, 5) * 60
            enable_voice = st.checkbox("Activer les annonces vocales", value=True)
        
        st.markdown("---")
        
        # Comptes à surveiller
        st.subheader("👥 Comptes à surveiller")
        accounts_text = st.text_area(
            "URLs (une par ligne)",
            value="""https://www.facebook.com/kreenlapuissance1
            https://www.facebook.com/people/Sandy-Boston-Officiel-3/100095151281613/
https://www.facebook.com/kamoua.lapanthere.1
https://www.facebook.com/MimiMefoInfoFrancais
https://www.facebook.com/profile.php?id=61573754708011
https://www.facebook.com/share/1DUBk7cA1S/b
https://www.facebook.com/BrigadeAntiSardinardsFrance
https://www.facebook.com/share/1HxfTgGLQc/?mibextid=wwXIfr
https://www.facebook.com/share/1D4SiYA6k6/
https://www.facebook.com/share/19ejK8Phka/
https://www.facebook.com/share/1GXeAtADV5/
https://www.facebook.com/share/1EgV5JEwYd/
https://www.facebook.com/share/1HtAqPB74a/?mibextid=wwXIfr
https://www.facebook.com/share/1CnBDjVWUh/?mibextid=wwXIfr
https://www.facebook.com/share/169F99BRQC/?mibextid=wwXIfr
https://www.facebook.com/share/1DTUxeqSo7/?mibextid=wwXIfr
https://www.facebook.com/share/1A6v6KGDuC/?mibextid=wwXIfr
https://www.facebook.com/share/17MbuHuojR/?mibextid=wwXIfr
https://www.facebook.com/share/1Fzj98T9J3/?mibextid=wwXIfr
https://www.facebook.com/share/17F2KHbPT2/?mibextid=wwXIfr
https://www.facebook.com/share/1GDfKam464/?mibextid=wwXIfr
https://www.facebook.com/share/1B8FzgbKFk/?mibextid=wwXIfr
https://www.facebook.com/share/17RgF2vcaj/?mibextid=wwXIfr
https://www.facebook.com/share/1GDfKam464/?mibextid=wwXIfr
https://www.facebook.com/share/1AJi672zcW/?mibextid=wwXIfr
https://www.facebook.com/share/1CpUNBuPKd/?mibextid=wwXIfr
https://www.facebook.com/share/1QbJWofS67/?mibextid=wwXIfr
https://www.facebook.com/share/1A8akzkmBP/?mibextid=wwXIfr
https://www.facebook.com/share/1ChA1nkGCA/?mibextid=wwXIfr
https://www.facebook.com/share/16p6ZBNAp6/?mibextid=wwXIfr
https://www.facebook.com/share/1Jfwq2fBWX/?mibextid=wwXIfr
https://www.facebook.com/share/1BpaBqGneE/?mibextid=wwXIfr
https://www.facebook.com/share/1CnBDjVWUh/?mibextid=wwXIfr
https://www.facebook.com/share/1EbVov2TzD/?mibextid=wwXIfr
https://www.facebook.com/share/1MBqNGUGzU/?mibextid=wwXIfr
https://www.facebook.com/share/1BKagKRxQE/?mibextid=wwXIfr
https://www.facebook.com/share/1D3fabt18R/?mibextid=wwXIfr
https://www.facebook.com/share/1CPPoxB5Hu/?mibextid=wwXIfr
https://www.facebook.com/share/1BhisHCRhr/?mibextid=wwXIfr
https://www.facebook.com/share/1ZfyTAzf89/?mibextid=wwXIfr
https://www.facebook.com/share/1B1z8RiwyB/?mibextid=wwXIfr
https://www.facebook.com/share/17ZbjfnZRK/?mibextid=wwXIfr
https://www.facebook.com/share/1K1FuKGT9P/?mibextid=wwXIfr
https://www.facebook.com/share/1B4HTmz32z/?mibextid=wwXIfr
https://www.facebook.com/share/1D4HBZmdKd/?mibextid=wwXIfr
https://www.facebook.com/share/17Rh5HW2SP/?mibextid=wwXIfr
https://www.facebook.com/share/1EphPYdWY8/?mibextid=wwXIfr
https://www.facebook.com/share/16VkPSuafy/?mibextid=wwXIfr
https://www.facebook.com/share/1PU3CXBR3L/?mibextid=wwXIfr
https://www.facebook.com/jeancrepin.nyamsi
https://www.facebook.com/chivas.chouta
https://www.facebook.com/borisbertolt.vonsiandje
https://www.facebook.com/profile.php?id=61557286190609
https://www.facebook.com/VillageoiseDuKwatOfficiel
https://www.facebook.com/emmanuel.kemta
https://www.facebook.com/bondbrice
https://www.facebook.com/profile.php?id=100082871017889
https://www.facebook.com/PatriceNoumaOfficiel
https://www.facebook.com/annie.flore.3348
https://www.facebook.com/daniel.kome.16
https://www.facebook.com/AmazonesResistance
https://www.facebook.com/BobbiTanapOfficiel
https://www.facebook.com/profile.php?id=61550202310848
https://www.facebook.com/profile.php?id=100094565324510
https://www.facebook.com/profile.php?id=100063463699634
https://www.facebook.com/amerkmerdjay
https://www.facebook.com/jacques.noumsi
https://www.facebook.com/Maurice.kamto.officiel
https://www.facebook.com/Paulchouta
https://www.facebook.com/United4CameroonOfficiel
https://www.facebook.com/donmarcoclassic
https://www.facebook.com/calibricalibro
https://www.facebook.com/profile.php?id=100067911664126
https://www.facebook.com/profile.php?id=61572914768208
https://www.facebook.com/search/top?q=gignacpierre
https://www.facebook.com/profile.php?id=100095151281613
https://www.facebook.com/borisbertolt1
https://www.facebook.com/RemyNgonofficiel
https://www.facebook.com/Biya2018
https://www.facebook.com/Valserofficiel
https://www.facebook.com/bobby.chris.10
https://www.facebook.com/MbongMendzuiofficiel
https://www.facebook.com/profile.php?id=100076334523214
https://www.facebook.com/brunobidjangoffisial
https://www.facebook.com/raoulchristophebia
https://www.facebook.com/ramon.cotta.712
https://www.facebook.com/profile.php?id=61573169580612
https://www.facebook.com/elecamofficial
https://www.facebook.com/donald.chaud
https://www.facebook.com/groups/1005532250330188/
https://www.facebook.com/kreenlapuissance1
https://www.facebook.com/donald.chaud
https://www.facebook.com/afristocrate
https://www.facebook.com/profile.php?id=100067911664126
https://www.facebook.com/brunobidjangoffisial
https://www.facebook.com/raoulchristophebia
https://www.facebook.com/profile.php?id=100095151281613
https://www.facebook.com/share/v/1FgzhaEbcQ/?mibextid=wwXIfr""",
            height=150
        )
        accounts_list = [url.strip() for url in accounts_text.split('\n') if url.strip()]
        st.info(f"📊 {len(accounts_list)} comptes configurés")
    
    # Tabs principales
    tab1, tab2, tab3, tab4 = st.tabs(["🏠 Tableau de bord", "🔍 Surveillance", "📊 Statistiques", "📋 Alertes"])
    
    # Tab 1: Tableau de bord
    with tab1:
        st.header("📊 Vue d'ensemble")
        
        if 'system' not in st.session_state:
            st.info("👉 Allez dans l'onglet **Surveillance** pour démarrer le système")
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("📝 Posts analysés", 
                     st.session_state.get('stats', {}).get('total_posts', 0))
        
        with col2:
            st.metric("⚠️ Posts critiques", 
                     st.session_state.get('stats', {}).get('critical_posts', 0))
        
        with col3:
            st.metric("📍 Alertes géo", 
                     st.session_state.get('stats', {}).get('geo_alerts', 0))
        
        with col4:
            st.metric("🚨 Faux sondages", 
                     st.session_state.get('stats', {}).get('fake_polls', 0))
        
        # Carte thermique des alertes
        if os.path.exists("alerts_log.json"):
            with open("alerts_log.json", 'r', encoding='utf-8') as f:
                alerts = json.load(f)
            
            if alerts:
                st.subheader("🗺️ Carte des alertes géographiques")
                
                locations = []
                for alert in alerts[-50:]:
                    if 'analysis' in alert and 'locations' in alert['analysis']:
                        for loc in alert['analysis']['locations']:
                            locations.append({
                                'ville': loc['ville'],
                                'region': loc['region'],
                                'score': alert['analysis'].get('risk_score', 0)
                            })
                
                if locations:
                    df_loc = pd.DataFrame(locations)
                    df_grouped = df_loc.groupby(['region', 'ville'])['score'].sum().reset_index()
                    
                    fig = px.bar(df_grouped, x='ville', y='score', color='region',
                                title='Score de risque par localité',
                                labels={'score': 'Score total', 'ville': 'Ville'})
                    st.plotly_chart(fig, use_container_width=True)
    
    # Tab 2: Surveillance
    with tab2:
        st.header("🔍 Surveillance en temps réel")
        
        col1, col2 = st.columns([1, 1])
        
        with col1:
            if st.button("🚀 Démarrer la surveillance", type="primary", use_container_width=True):
                if 'system' not in st.session_state:
                    with st.spinner("Initialisation du système..."):
                        system = AdvancedFacebookAlertSystem(email, password, api_key, cx)
                        system.setup_driver()
                        system.login()
                        st.session_state.system = system
                        st.session_state.stats = system.stats
                        st.success("✅ Système initialisé!")
                
                st.session_state.monitoring = True
        
        with col2:
            if st.button("🛑 Arrêter", use_container_width=True):
                st.session_state.monitoring = False
                if 'system' in st.session_state:
                    st.session_state.system.close()
                    del st.session_state.system
                st.warning("⏸️ Surveillance arrêtée")
        
        # Zone de surveillance active
        if st.session_state.get('monitoring', False):
            st.markdown('<div class="alert-info">🔄 Surveillance active...</div>', unsafe_allow_html=True)
            
            progress_bar = st.progress(0)
            status_text = st.empty()
            alerts_container = st.container()
            
            cycle = 0
            while st.session_state.get('monitoring', False):
                cycle += 1
                status_text.text(f"🔄 Cycle #{cycle} - {datetime.now().strftime('%H:%M:%S')}")
                
                for idx, account in enumerate(accounts_list):
                    progress_bar.progress((idx + 1) / len(accounts_list))
                    
                    try:
                        system = st.session_state.system
                        
                        def update_progress(current, total):
                            progress_bar.progress((idx + current/total) / len(accounts_list))
                        
                        new_posts = system.check_page_for_new_posts(account, update_progress)
                        
                        if new_posts:
                            with alerts_container:
                                for post in new_posts:
                                    analysis = post.get('analysis', {})
                                    risk_score = analysis.get('risk_score', 0)
                                    
                                    if risk_score >= 30:
                                        st.markdown(f'<div class="alert-critical">🚨 CRITIQUE: {post["auteur"]}<br>Score: {risk_score}</div>', unsafe_allow_html=True)
                                    elif risk_score >= 15:
                                        st.markdown(f'<div class="alert-warning">⚠️ Attention: {post["auteur"]}<br>Score: {risk_score}</div>', unsafe_allow_html=True)
                                    else:
                                        st.info(f"ℹ️ Nouveau post: {post['auteur']}")
                                    
                                    if analysis.get('locations'):
                                        locs = [f"{l['ville']} ({l['region']})" for l in analysis['locations']]
                                        st.write(f"📍 {', '.join(locs)}")
                                    
                                    if analysis.get('suspect_keywords'):
                                        st.write(f"🔍 Mots-clés: {list(analysis['suspect_keywords'].keys())}")
                        
                        time.sleep(random.uniform(3, 5))
                    
                    except Exception as e:
                        st.error(f"❌ Erreur sur {account}: {str(e)}")
                
                st.session_state.stats = system.stats
                status_text.text(f"⏰ Prochaine vérification dans {check_interval//60} min...")
                time.sleep(check_interval)
    
    # Tab 3: Statistiques
    with tab3:
        st.header("📊 Statistiques détaillées")
        
        if os.path.exists("alerts_log.json"):
            with open("alerts_log.json", 'r', encoding='utf-8') as f:
                alerts = json.load(f)
            
            if alerts:
                # Timeline des alertes
                df_alerts = pd.DataFrame(alerts)
                df_alerts['timestamp'] = pd.to_datetime(df_alerts['timestamp'])
                df_alerts['date'] = df_alerts['timestamp'].dt.date
                
                daily_counts = df_alerts.groupby('date').size().reset_index(name='count')
                
                fig = px.line(daily_counts, x='date', y='count',
                            title='📈 Évolution des alertes dans le temps',
                            labels={'date': 'Date', 'count': 'Nombre d\'alertes'})
                st.plotly_chart(fig, use_container_width=True)
                
                # Top mots-clés
                st.subheader("🔥 Mots-clés les plus détectés")
                keywords_list = []
                for alert in alerts:
                    if 'analysis' in alert and 'suspect_keywords' in alert['analysis']:
                        keywords_list.extend(alert['analysis']['suspect_keywords'].keys())
                
                if keywords_list:
                    kw_counter = Counter(keywords_list)
                    df_kw = pd.DataFrame(kw_counter.most_common(10), columns=['Mot-clé', 'Occurrences'])
                    
                    fig2 = px.bar(df_kw, x='Mot-clé', y='Occurrences',
                                color='Occurrences',
                                title='Top 10 des mots-clés suspects')
                    st.plotly_chart(fig2, use_container_width=True)
            else:
                st.info("Aucune donnée disponible. Lancez la surveillance d'abord.")
        else:
            st.info("Aucune alerte enregistrée pour le moment.")
    
    # Tab 4: Alertes
    with tab4:
        st.header("📋 Historique des alertes")
        
        if os.path.exists("alerts_log.json"):
            with open("alerts_log.json", 'r', encoding='utf-8') as f:
                alerts = json.load(f)
            
            # Filtres
            col1, col2, col3 = st.columns(3)
            
            with col1:
                filter_type = st.selectbox("Type", ["Tous", "Critiques", "Sondages", "Géographiques"])
            
            with col2:
                filter_date = st.date_input("Date")
            
            with col3:
                num_alerts = st.slider("Nombre à afficher", 10, 100, 50)
            
            # Affichage des alertes
            filtered_alerts = alerts[-num_alerts:]
            
            for alert in reversed(filtered_alerts):
                with st.expander(f"🔔 {alert.get('author', 'Inconnu')} - {alert.get('timestamp', '')[:16]}"):
                    st.write(f"**Alerte:** {alert.get('alert', 'N/A')}")
                    
                    if 'analysis' in alert:
                        analysis = alert['analysis']
                        st.write(f"**Score de risque:** {analysis.get('risk_score', 0)}")
                        
                        if analysis.get('locations'):
                            st.write(f"**Localités:** {', '.join([l['ville'] for l in analysis['locations']])}")
                        
                        if analysis.get('suspect_keywords'):
                            st.write(f"**Mots-clés:** {', '.join(analysis['suspect_keywords'].keys())}")
        else:
            st.info("Aucune alerte enregistrée.")


if __name__ == "__main__":
    if 'monitoring' not in st.session_state:
        st.session_state.monitoring = False
    
    main()