import time, json, random, os
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import pyttsx3


class FacebookAlertSystem:
    def __init__(self, email, password):
        self.email = email
        self.password = password
        self.driver = None
        self.data_file = "facebook_posts_history.json"
        self.tts_engine = pyttsx3.init()
        self.setup_voice()
        
    def setup_voice(self):
        """Configure la voix pour les annonces"""
        self.tts_engine.setProperty('rate', 150)  # Vitesse de parole
        self.tts_engine.setProperty('volume', 0.9)  # Volume
        voices = self.tts_engine.getProperty('voices')
        # Essaie de trouver une voix française
        for voice in voices:
            if 'french' in voice.name.lower() or 'fr' in voice.id.lower():
                self.tts_engine.setProperty('voice', voice.id)
                break

    def announce(self, message):
        """Annonce un message vocalement"""
        print(f"🔊 ANNONCE: {message}")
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
        print(f"✓ Historique sauvegardé ({len(history)} comptes)")

    def setup_driver(self):
        options = Options()
        options.add_argument("--disable-notifications")
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--log-level=3")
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
        """Crée un ID unique pour chaque post basé sur l'URL ou le contenu"""
        if post_data["url"]:
            return post_data["url"].split('/')[-1].split('?')[0]
        return hash(post_data["texte"][:100] + post_data["date"])

    def check_page_for_new_posts(self, page_url, num_scrolls=3):
        """Vérifie une page et détecte les nouvelles publications"""
        print(f"\n{'='*80}")
        print(f"📍 VÉRIFICATION: {page_url}")
        print('='*80)
        
        self.driver.get(page_url)
        time.sleep(4)
        self.scroll_page(num_scrolls)
        
        posts = self.driver.find_elements(By.CSS_SELECTOR, "div[role='article']")
        print(f"   Posts trouvés: {len(posts)}")
        
        # Charge l'historique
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
        
        for post in posts[:10]:  # Limite aux 10 premiers posts
            post_data = self.extract_post_data(post)
            
            if post_data["texte"]:
                post_id = str(self.create_post_id(post_data))
                
                # Vérifie si c'est un nouveau post
                if post_id not in existing_post_ids:
                    new_posts.append(post_data)
                    history[page_key]["posts"][post_id] = post_data
                    print(f"\n   🆕 NOUVEAU POST détecté!")
                    print(f"      Auteur: {post_data['auteur']}")
                    print(f"      Date: {post_data['date']}")
                    print(f"      Aperçu: {post_data['texte'][:100]}...")
        
        history[page_key]["last_check"] = datetime.now().isoformat()
        self.save_history(history)
        
        return new_posts

    def monitor_accounts(self, accounts_list, check_interval=300):
        """
        Surveille en continu une liste de comptes
        
        accounts_list: Liste d'URLs de pages/profils Facebook
        check_interval: Intervalle entre chaque vérification (en secondes, défaut 5 min)
        """
        print("\n" + "="*80)
        print("🚨 SYSTÈME D'ALERTE ACTIVÉ 🚨")
        print("="*80)
        self.announce("Système d'alerte Facebook activé")
        
        cycle = 0
        
        try:
            while True:
                cycle += 1
                print(f"\n{'='*80}")
                print(f"🔄 CYCLE DE VÉRIFICATION #{cycle} - {datetime.now().strftime('%H:%M:%S')}")
                print('='*80)
                
                total_new_posts = 0
                
                for account_url in accounts_list:
                    try:
                        new_posts = self.check_page_for_new_posts(account_url, num_scrolls=2)
                        
                        if new_posts:
                            total_new_posts += len(new_posts)
                            
                            for post in new_posts:
                                # Annonce vocale
                                message = f"Nouvelle publication de {post['auteur']}"
                                self.announce(message)
                                time.sleep(1)
                        
                        self.human_delay(3, 5)
                        
                    except Exception as e:
                        print(f"   ⚠️ Erreur sur {account_url}: {str(e)}")
                        continue
                
                if total_new_posts > 0:
                    summary = f"{total_new_posts} nouvelle{'s' if total_new_posts > 1 else ''} publication{'s' if total_new_posts > 1 else ''} détectée{'s' if total_new_posts > 1 else ''}"
                    print(f"\n🎉 {summary.upper()}")
                    self.announce(summary)
                else:
                    print(f"\n✓ Aucune nouvelle publication")
                
                print(f"\n⏰ Prochaine vérification dans {check_interval//60} minutes...")
                time.sleep(check_interval)
                
        except KeyboardInterrupt:
            print("\n\n🛑 Surveillance arrêtée par l'utilisateur")
            self.announce("Surveillance arrêtée")

    def initial_scan(self, accounts_list):
        """Scan initial pour créer l'historique de base"""
        print("\n" + "="*80)
        print("📊 SCAN INITIAL - Création de l'historique")
        print("="*80)
        self.announce("Scan initial démarré")
        
        for account_url in accounts_list:
            try:
                self.check_page_for_new_posts(account_url, num_scrolls=3)
                self.human_delay(3, 5)
            except Exception as e:
                print(f"⚠️ Erreur: {str(e)}")
        
        print("\n✓ Scan initial terminé")
        self.announce("Scan initial terminé. Surveillance démarrée.")

    def close(self):
        print("\n✓ Fermeture du navigateur")
        if self.driver:
            self.driver.quit()


if __name__ == "__main__":
    print("""
╔════════════════════════════════════════════════════════════════╗
║          🔔 SYSTÈME D'ALERTE FACEBOOK AVEC VOIX 🔔            ║
╚════════════════════════════════════════════════════════════════╝

Ce système va:
✓ Surveiller les comptes que vous définissez
✓ Détecter les nouvelles publications
✓ Vous alerter vocalement avec le nom de l'auteur
✓ Garder un historique de toutes les publications

⚠️  AVERTISSEMENT: Usage strictement personnel et éducatif
    """)
    
    input("Appuyez sur Entrée pour démarrer...")

    # Configuration
    EMAIL = "bernadettemvogoprincesse@gmail.com"
    PASSWORD = "Root_-4415$4415fhdyz$"
    
    # Liste des comptes à surveiller
    ACCOUNTS_TO_MONITOR = [
        # Comptes initiaux
        "https://www.facebook.com/kamoua.lapanthere.1",
        "https://www.facebook.com/chivas.chouta",
        "https://www.facebook.com/borisbertolt.vonsiandje",
        "https://www.facebook.com/profile.php?id=61557286190609",
        "https://www.facebook.com/VillageoiseDuKwatOfficiel",
        "https://www.facebook.com/emmanuel.kemta",
        "https://www.facebook.com/bondbrice",
        "https://www.facebook.com/profile.php?id=100082871017889",
        "https://www.facebook.com/PatriceNoumaOfficiel",
        "https://www.facebook.com/annie.flore.3348",
        "https://www.facebook.com/daniel.kome.16",
        "https://www.facebook.com/AmazonesResistance",
        "https://www.facebook.com/BobbiTanapOfficiel",
        "https://www.facebook.com/profile.php?id=61550202310848",
        "https://www.facebook.com/profile.php?id=100094565324510",
        "https://www.facebook.com/profile.php?id=100063463699634",
        "https://www.facebook.com/amerkmerdjay",
        "https://www.facebook.com/jacques.noumsi",
        "https://www.facebook.com/Maurice.kamto.officiel",
        "https://www.facebook.com/Paulchouta",
        "https://www.facebook.com/United4CameroonOfficiel",
        "https://www.facebook.com/donmarcoclassic",
        "https://www.facebook.com/calibricalibro",
        "https://www.facebook.com/profile.php?id=100067911664126",
        "https://www.facebook.com/profile.php?id=61572914768208",
        "https://www.facebook.com/search/top?q=gignacpierre",
        "https://www.facebook.com/profile.php?id=100095151281613",
        "https://www.facebook.com/borisbertolt1",
        "https://www.facebook.com/RemyNgonofficiel",
        "https://www.facebook.com/Biya2018",
        "https://www.facebook.com/Valserofficiel",
        "https://www.facebook.com/bobby.chris.10",
        "https://www.facebook.com/MbongMendzuiofficiel",
        "https://www.facebook.com/profile.php?id=100076334523214",
        "https://www.facebook.com/brunobidjangoffisial",
        "https://www.facebook.com/raoulchristophebia",
        "https://www.facebook.com/ramon.cotta.712",
        "https://www.facebook.com/profile.php?id=61573169580612",
        "https://www.facebook.com/elecamofficial",
        "https://www.facebook.com/donald.chaud",
        "https://www.facebook.com/groups/1005532250330188/",
    ]
    
    # Intervalle de vérification (en secondes)
    CHECK_INTERVAL = 300  # 5 minutes (300 secondes)
    
    # Lancement du système
    alert_system = FacebookAlertSystem(EMAIL, PASSWORD)
    
    try:
        alert_system.setup_driver()
        alert_system.login()
        
        # Choix de l'utilisateur
        print("\nQue voulez-vous faire?")
        print("1. Scan initial uniquement (créer l'historique)")
        print("2. Lancer la surveillance continue")
        choice = input("\nVotre choix (1 ou 2): ").strip()
        
        if choice == "1":
            alert_system.initial_scan(ACCOUNTS_TO_MONITOR)
        else:
            # Scan initial puis surveillance
            alert_system.initial_scan(ACCOUNTS_TO_MONITOR)
            print("\n" + "="*80)
            alert_system.monitor_accounts(ACCOUNTS_TO_MONITOR, CHECK_INTERVAL)
            
    except Exception as e:
        print(f"\n❌ Erreur: {str(e)}")
    finally:
        alert_system.close()
        print("\n👋 Programme terminé")