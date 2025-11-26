import streamlit as st
import time, json, random, os, re, requests
from datetime import datetime, timedelta
from collections import Counter, defaultdict
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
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
        self.tts_engine = None
        
        # Configuration API Google Custom Search
        self.api_key = api_key
        self.cx = cx
        
        # État de surveillance
        self.is_monitoring = False
        self.stats = {
            "total_posts": 0,
            "critical_posts": 0,
            "geo_alerts": 0,
            "fake_polls": 0,
            "errors": 0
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
            self.tts_engine = pyttsx3.init()
            self.tts_engine.setProperty('rate', 150)
            self.tts_engine.setProperty('volume', 0.9)
            voices = self.tts_engine.getProperty('voices')
            for voice in voices:
                if 'french' in voice.name.lower() or 'fr' in voice.id.lower():
                    self.tts_engine.setProperty('voice', voice.id)
                    break
        except Exception as e:
            print(f"Voice setup failed: {e}")
            self.tts_engine = None

    def announce(self, message, priority="normal"):
        """Annonce vocalement"""
        if not self.tts_engine:
            return
        try:
            if priority == "critical":
                for _ in range(2):
                    self.tts_engine.say(message)
                    self.tts_engine.runAndWait()
                    time.sleep(0.5)
            else:
                self.tts_engine.say(message)
                self.tts_engine.runAndWait()
        except Exception as e:
            print(f"Announce failed: {e}")

    def load_history(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError:
                return {}
        return {}

    def save_history(self, history):
        try:
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(history, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"Save history failed: {e}")

    def log_alert(self, alert_data):
        alerts = []
        if os.path.exists(self.alerts_file):
            try:
                with open(self.alerts_file, 'r', encoding='utf-8') as f:
                    alerts = json.load(f)
            except json.JSONDecodeError:
                alerts = []
        
        alert_data["timestamp"] = datetime.now().isoformat()
        alerts.append(alert_data)
        
        try:
            with open(self.alerts_file, 'w', encoding='utf-8') as f:
                json.dump(alerts, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"Log alert failed: {e}")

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
        """Setup Chrome driver with better error handling and timeouts"""
        options = Options()
        options.add_argument("--disable-notifications")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--log-level=3")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        
        # Add timeouts
        options.page_load_strategy = 'eager'
        
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)
            self.driver.set_page_load_timeout(30)
            self.driver.implicitly_wait(10)
        except Exception as e:
            raise Exception(f"Driver setup failed: {str(e)}")

    def login(self):
        """Login with better error handling"""
        try:
            self.driver.get("https://www.facebook.com/")
            time.sleep(3)
            
            email_field = self.driver.find_element(By.ID, "email")
            email_field.send_keys(self.email)
            
            pass_field = self.driver.find_element(By.ID, "pass")
            pass_field.send_keys(self.password)
            
            login_btn = self.driver.find_element(By.NAME, "login")
            login_btn.click()
            
            time.sleep(10)
            
            # Check if login was successful
            if "login" in self.driver.current_url.lower():
                raise Exception("Login failed - still on login page")
                
        except Exception as e:
            raise Exception(f"Login error: {str(e)}")

    def scroll_page(self, num_scrolls=3):
        """Scroll with error handling"""
        try:
            for i in range(num_scrolls):
                self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.END)
                time.sleep(2)
        except Exception as e:
            print(f"Scroll error: {e}")

    def extract_post_data(self, post):
        """Extract post data with better error handling"""
        data = {
            "auteur": "Inconnu",
            "texte": "",
            "date": "Non disponible",
            "url": "",
            "timestamp": datetime.now().isoformat()
        }
        
        try:
            text_element = post.find_element(By.XPATH, ".//div[contains(@data-ad-comet-preview,'message')]")
            data["texte"] = text_element.text.strip()
        except NoSuchElementException:
            try:
                text_element = post.find_element(By.CSS_SELECTOR, "[data-ad-preview='message']")
                data["texte"] = text_element.text.strip()
            except:
                pass

        try:
            author = post.find_element(By.XPATH, ".//h2//span//strong//span")
            data["auteur"] = author.text
        except:
            try:
                author = post.find_element(By.CSS_SELECTOR, "strong span")
                data["auteur"] = author.text
            except:
                pass

        try:
            date = post.find_element(By.XPATH, ".//a[contains(@href,'/posts/')]/abbr")
            data["date"] = date.get_attribute("aria-label")
        except:
            pass

        try:
            url = post.find_element(By.XPATH, ".//a[contains(@href,'/posts/')]")
            data["url"] = url.get_attribute("href")
        except:
            pass

        return data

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
        """Check page with better error handling and retry logic"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                self.driver.get(page_url)
                time.sleep(5)
                self.scroll_page(2)
                
                posts = self.driver.find_elements(By.CSS_SELECTOR, "div[role='article']")
                
                if not posts:
                    # Try alternative selector
                    posts = self.driver.find_elements(By.XPATH, "//div[@data-pagelet]")
                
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
                
            except TimeoutException:
                retry_count += 1
                self.stats["errors"] += 1
                if retry_count < max_retries:
                    time.sleep(5)
                    continue
                else:
                    raise Exception(f"Timeout après {max_retries} tentatives")
            
            except WebDriverException as e:
                retry_count += 1
                self.stats["errors"] += 1
                if retry_count < max_retries:
                    time.sleep(5)
                    continue
                else:
                    raise Exception(f"WebDriver error: {str(e)}")
            
            except Exception as e:
                self.stats["errors"] += 1
                raise Exception(f"Error checking page: {str(e)}")

    def close(self):
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass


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
    .error-box {background-color:#ff6b6b; padding:10px; border-radius:5px; color:white; margin:10px 0;}
    </style>
    """, unsafe_allow_html=True)
    
    st.markdown('<p class="big-font">🔔 Système d\'Alerte Facebook Avancé</p>', unsafe_allow_html=True)
    
    # Sidebar - Configuration
    with st.sidebar:
        st.header("⚙️ Configuration")
        
        with st.expander("🔐 Identifiants Facebook", expanded=True):
            email = st.text_input("Email", value="")
            password = st.text_input("Mot de passe", type="password", value="")
        
        with st.expander("🌐 API Google (optionnel)"):
            api_key = st.text_input("API Key", value="")
            cx = st.text_input("CX", value="")
        
        with st.expander("⏱️ Paramètres de surveillance"):
            check_interval = st.slider("Intervalle (minutes)", 1, 60, 5) * 60
            enable_voice = st.checkbox("Activer les annonces vocales", value=True)
            max_errors = st.number_input("Max erreurs avant arrêt", 1, 50, 10)
        
        st.markdown("---")
        
        # Comptes à surveiller
        st.subheader("👥 Comptes à surveiller")
        accounts_text = st.text_area(
            "URLs (une par ligne)",
            value="https://www.facebook.com/Maurice.kamto.officiel",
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
        
        col1, col2, col3, col4, col5 = st.columns(5)
        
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
        
        with col5:
            st.metric("❌ Erreurs", 
                     st.session_state.get('stats', {}).get('errors', 0),
                     delta_color="inverse")
        
        # Carte thermique des alertes
        if os.path.exists("alerts_log.json"):
            try:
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
            except json.JSONDecodeError:
                st.error("Erreur de lecture du fichier alerts_log.json")
    
    # Tab 2: Surveillance
    with tab2:
        st.header("🔍 Surveillance en temps réel")
        
        col1, col2 = st.columns([1, 1])
        
        with col1:
            if st.button("🚀 Démarrer la surveillance", type="primary", use_container_width=True):
                if not email or not password:
                    st.error("❌ Veuillez entrer vos identifiants Facebook")
                else:
                    if 'system' not in st.session_state:
                        with st.spinner("Initialisation du système..."):
                            try:
                                system = AdvancedFacebookAlertSystem(email, password, api_key, cx)
                                system.setup_driver()
                                system.login()
                                st.session_state.system = system
                                st.session_state.stats = system.stats
                                st.success("✅ Système initialisé!")
                            except Exception as e:
                                st.error(f"❌ Erreur d'initialisation: {str(e)}")
                                if 'system' in st.session_state:
                                    del st.session_state.system
                    
                    if 'system' in st.session_state:
                        st.session_state.monitoring = True
        
        with col2:
            if st.button("🛑 Arrêter", use_container_width=True):
                st.session_state.monitoring = False
                if 'system' in st.session_state:
                    st.session_state.system.close()
                    del st.session_state.system
                st.warning("⏸️ Surveillance arrêtée")
        
        # Zone de surveillance active
        if st.session_state.get('monitoring', False) and 'system' in st.session_state:
            st.markdown('<div class="alert-info">🔄 Surveillance active...</div>', unsafe_allow_html=True)
            
            progress_bar = st.progress(0)
            status_text = st.empty()
            alerts_container = st.container()
            error_container = st.container()
            
            cycle = 0
            consecutive_errors = 0
            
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
                        consecutive_errors = 0  # Reset on success
                        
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
                        
                        time.sleep(random.uniform(3, 7))
                    
                    except Exception as e:
                        consecutive_errors += 1
                        error_msg = str(e)
                        with error_container:
                            st.markdown(f'<div class="error-box">❌ Erreur sur {account[:50]}...<br>{error_msg[:200]}</div>', unsafe_allow_html=True)
                        
                        if consecutive_errors >= max_errors:
                            st.error(f"🛑 Arrêt automatique après {max_errors} erreurs consécutives")
                            st.session_state.monitoring = False
                            break
                        
                        time.sleep(10)  # Wait longer after error
                
                if 'system' in st.session_state:
                    st.session_state.stats = system.stats
                    
                status_text.text(f"⏰ Prochaine vérification dans {check_interval//60} min...")
                time.sleep(check_interval)
    
    # Tab 3: Statistiques
    with tab3:
        st.header("📊 Statistiques détaillées")
        
        if os.path.exists("alerts_log.json"):
            try:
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
            except json.JSONDecodeError:
                st.error("Erreur de lecture du fichier alerts_log.json")
        else:
            st.info("Aucune alerte enregistrée pour le moment.")
    
    # Tab 4: Alertes
    with tab4:
        st.header("📋 Historique des alertes")
        
        if os.path.exists("alerts_log.json"):
            try:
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
            except json.JSONDecodeError:
                st.error("Erreur de lecture du fichier alerts_log.json")
        else:
            st.info("Aucune alerte enregistrée.")


if __name__ == "__main__":
    if 'monitoring' not in st.session_state:
        st.session_state.monitoring = False
    
    main()