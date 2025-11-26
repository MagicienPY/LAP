
from selenium import webdriver # type: ignore
from selenium.webdriver.common.by import By # type: ignore
from selenium.webdriver.support.ui import WebDriverWait # type: ignore
from selenium.webdriver.support import expected_conditions as EC # type: ignore
from selenium.webdriver.chrome.options import Options # type: ignore
from selenium.common.exceptions import TimeoutException, NoSuchElementException # type: ignore
import time
import json
from datetime import datetime
import random


class FacebookSeleniumScraper:
    def __init__(self, email, password, headless=False):
        """
        Initialise le scraper Facebook avec Selenium
        
        Args:
            email: Votre email Facebook
            password: Votre mot de passe Facebook
            headless: True pour exécuter sans interface graphique
        """
        self.email = email
        self.password = password
        self.driver = None
        self.headless = headless
        self.posts_data = []
        
    def setup_driver(self):
        """Configure le driver Chrome avec options anti-détection"""
        chrome_options = Options()
        
        if self.headless:
            chrome_options.add_argument('--headless')
        
        # Options anti-détection
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-gpu')
        
        # User agent réaliste
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        self.driver = webdriver.Chrome(options=chrome_options)
        
        # Masquer les propriétés webdriver
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        self.driver.maximize_window()
        print("✓ Driver initialisé")
    
    def human_delay(self, min_seconds=2, max_seconds=5):
        """Pause aléatoire pour simuler un comportement humain"""
        time.sleep(random.uniform(min_seconds, max_seconds))
    
    def login(self):
        """Se connecte à Facebook"""
        try:
            print("Connexion à Facebook...")
            self.driver.get("https://www.facebook.com")
            self.human_delay(3, 5)
            
            # Accepter les cookies si présent
            try:
                cookie_button = self.driver.find_element(By.XPATH, "//button[@data-cookiebanner='accept_button']")
                cookie_button.click()
                self.human_delay(1, 2)
            except:
                pass
            
            # Remplir email
            email_field = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, "email"))
            )
            email_field.send_keys(self.email)
            self.human_delay(1, 2)
            
            # Remplir mot de passe
            password_field = self.driver.find_element(By.ID, "pass")
            password_field.send_keys(self.password)
            self.human_delay(1, 2)
            
            # Cliquer sur connexion
            login_button = self.driver.find_element(By.NAME, "login")
            login_button.click()
            
            print("Attente de la connexion...")
            self.human_delay(5, 8)
            
            # Vérifier la connexion
            if "login" in self.driver.current_url.lower():
                print("❌ Échec de connexion - Vérifiez vos identifiants")
                return False
            
            print("✓ Connecté avec succès!")
            return True
            
        except Exception as e:
            print(f"❌ Erreur lors de la connexion: {e}")
            return False
    
    def scroll_page(self, scrolls=5, scroll_pause=3):
        """Scroll la page pour charger plus de contenu"""
        print(f"Scroll de la page ({scrolls} fois)...")
        
        for i in range(scrolls):
            # Scroll vers le bas
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            print(f"  Scroll {i+1}/{scrolls}")
            self.human_delay(scroll_pause, scroll_pause + 2)
        
        print("✓ Scroll terminé")
    
    def scrape_newsfeed(self, num_scrolls=5):
        """
        Scrape le fil d'actualité
        
        Args:
            num_scrolls: Nombre de scrolls pour charger plus de posts
        """
        try:
            print("\n" + "="*80)
            print("SCRAPING DU FIL D'ACTUALITÉ")
            print("="*80 + "\n")
            
            self.driver.get("https://www.facebook.com")
            self.human_delay(3, 5)
            
            # Scroll pour charger plus de posts
            self.scroll_page(num_scrolls)
            
            # Trouver tous les articles/posts
            posts = self.driver.find_elements(By.CSS_SELECTOR, "div[data-pagelet^='FeedUnit']")
            
            print(f"Nombre de posts trouvés: {len(posts)}\n")
            
            for idx, post in enumerate(posts, 1):
                try:
                    post_data = self.extract_post_data(post, idx)
                    if post_data:
                        self.posts_data.append(post_data)
                        self.display_post_summary(post_data, idx)
                except Exception as e:
                    print(f"  ⚠ Erreur post {idx}: {e}")
                    continue
            
            print(f"\n✓ Scraping terminé: {len(self.posts_data)} posts extraits")
            
        except Exception as e:
            print(f"❌ Erreur lors du scraping du fil: {e}")
    
    def scrape_page_or_profile(self, page_url, num_scrolls=5):
        """
        Scrape une page ou un profil spécifique
        
        Args:
            page_url: URL de la page/profil (ex: https://www.facebook.com/pagename)
            num_scrolls: Nombre de scrolls
        """
        try:
            print("\n" + "="*80)
            print(f"SCRAPING DE: {page_url}")
            print("="*80 + "\n")
            
            self.driver.get(page_url)
            self.human_delay(3, 5)
            
            # Scroll pour charger plus de posts
            self.scroll_page(num_scrolls)
            
            # Trouver tous les posts
            posts = self.driver.find_elements(By.CSS_SELECTOR, "div[data-pagelet^='ProfileTimeline'], div[role='article']")
            
            print(f"Nombre de posts trouvés: {len(posts)}\n")
            
            for idx, post in enumerate(posts, 1):
                try:
                    post_data = self.extract_post_data(post, idx)
                    if post_data:
                        self.posts_data.append(post_data)
                        self.display_post_summary(post_data, idx)
                except Exception as e:
                    print(f"  ⚠ Erreur post {idx}: {e}")
                    continue
            
            print(f"\n✓ Scraping terminé: {len(self.posts_data)} posts extraits")
            
        except Exception as e:
            print(f"❌ Erreur lors du scraping de la page: {e}")
    
    def extract_post_data(self, post_element, index):
        """Extrait les données d'un post"""
        data = {
            'index': index,
            'timestamp': datetime.now().isoformat(),
            'author': None,
            'text': None,
            'reactions': None,
            'comments': None,
            'shares': None,
            'post_url': None
        }
        
        try:
            # Extraire l'auteur
            try:
                author = post_element.find_element(By.CSS_SELECTOR, "a[role='link'] strong, h2 strong, h3 strong, h4 strong")
                data['author'] = author.text
            except:
                pass
            
            # Extraire le texte du post
            try:
                # Plusieurs sélecteurs possibles selon la structure
                text_selectors = [
                    "div[data-ad-preview='message']",
                    "div[data-ad-comet-preview='message']",
                    "div[dir='auto'][style*='text-align']",
                    "[class*='userContent']",
                    "[data-testid='post_message']"
                ]
                
                for selector in text_selectors:
                    try:
                        text_elem = post_element.find_element(By.CSS_SELECTOR, selector)
                        data['text'] = text_elem.text
                        if data['text']:
                            break
                    except:
                        continue
                
                # Si aucun texte trouvé avec les sélecteurs, essayer une approche générale
                if not data['text']:
                    text_divs = post_element.find_elements(By.CSS_SELECTOR, "div[dir='auto']")
                    for div in text_divs:
                        text = div.text.strip()
                        if len(text) > 20:  # Éviter les courts snippets
                            data['text'] = text
                            break
                            
            except:
                data['text'] = "[Pas de texte détecté]"
            
            # Extraire les réactions, commentaires, partages
            try:
                stats = post_element.find_elements(By.CSS_SELECTOR, "span[aria-label], span[role='button']")
                for stat in stats:
                    aria_label = stat.get_attribute('aria-label')
                    if aria_label:
                        if 'réaction' in aria_label.lower() or 'reaction' in aria_label.lower():
                            data['reactions'] = aria_label
                        elif 'commentaire' in aria_label.lower() or 'comment' in aria_label.lower():
                            data['comments'] = aria_label
                        elif 'partage' in aria_label.lower() or 'share' in aria_label.lower():
                            data['shares'] = aria_label
            except:
                pass
            
            # Essayer d'extraire le lien du post
            try:
                link_elem = post_element.find_element(By.CSS_SELECTOR, "a[href*='/posts/'], a[href*='/permalink/']")
                data['post_url'] = link_elem.get_attribute('href')
            except:
                pass
            
            return data if data['text'] else None
            
        except Exception as e:
            return None
    
    def display_post_summary(self, post_data, index):
        """Affiche un résumé du post"""
        print(f"--- Post {index} ---")
        if post_data['author']:
            print(f"Auteur: {post_data['author']}")
        
        text = post_data['text'] or "[Pas de texte]"
        print(f"Texte: {text[:150]}{'...' if len(text) > 150 else ''}")
        
        if post_data['reactions']:
            print(f"Réactions: {post_data['reactions']}")
        if post_data['comments']:
            print(f"Commentaires: {post_data['comments']}")
        if post_data['shares']:
            print(f"Partages: {post_data['shares']}")
        if post_data['post_url']:
            print(f"URL: {post_data['post_url']}")
        print()
    
    def save_to_json(self, filename='facebook_scraped_data.json'):
        """Sauvegarde les données dans un fichier JSON"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.posts_data, f, ensure_ascii=False, indent=2)
        print(f"\n✓ Données sauvegardées dans {filename}")
    
    def close(self):
        """Ferme le navigateur"""
        if self.driver:
            self.driver.quit()
            print("✓ Navigateur fermé")


# ============================================
# EXEMPLE D'UTILISATION
# ============================================

if __name__ == "__main__":
    print("""
    ⚠️⚠️⚠️ AVERTISSEMENT FINAL ⚠️⚠️⚠️
    
    Ce script peut entraîner:
    - Le bannissement permanent de votre compte Facebook
    - Des poursuites légales
    - Un blocage IP
    
    Appuyez sur Entrée pour continuer ou Ctrl+C pour annuler...
    """)
    input()
    
    # VOS IDENTIFIANTS FACEBOOK
    EMAIL = "bernadettemvogoprincesse@gmail.com"
    PASSWORD = "Root_-4415$4415fhdyz$"
    
    # Créer le scraper
    scraper = FacebookSeleniumScraper(EMAIL, PASSWORD, headless=False)
    
    try:
        # Initialiser et se connecter
        scraper.setup_driver()
        
        if scraper.login():
            print("\n✓ Prêt à scraper!")
            
            # OPTION 1: Scraper le fil d'actualité
            #print("\n1. Scraping du fil d'actualité...")
            #scraper.scrape_newsfeed(num_scrolls=3)
            
            # OPTION 2: Scraper une page spécifique
            # Décommentez et modifiez l'URL ci-dessous
            print("\n2. Scraping d'une page spécifique...")
            scraper.scrape_page_or_profile("https://www.facebook.com/kamoua.lapanthere.1", num_scrolls=5)
            
            # OPTION 3: Scraper plusieurs pages
            pages_to_scrape = [
                 "https://www.facebook.com/chivas.chouta",
                 "https://www.facebook.com/kamoua.lapanthere.1",
             ]
            for page_url in pages_to_scrape:
                 scraper.scrape_page_or_profile(page_url, num_scrolls=3)
                 time.sleep(10)  # Pause entre les pages
            
            # Sauvegarder les données
            scraper.save_to_json()
            
            print("\n" + "="*80)
            print(f"RÉSUMÉ FINAL: {len(scraper.posts_data)} posts extraits au total")
            print("="*80)
            
        else:
            print("❌ Impossible de se connecter")
    
    except KeyboardInterrupt:
        print("\n\n⚠️ Scraping interrompu par l'utilisateur")
    
    except Exception as e:
        print(f"\n❌ Erreur globale: {e}")
    
    finally:
        # Toujours fermer le navigateur
        scraper.close()
