import time
import random
from selenium import webdriver
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.by import By

# Configuration
termes_recherche = ["Paul Biya", "Paul Biya actualité", "Paul Biya Cameroun"]
nombre_recherches = 250
delai_min = 30  # secondes
delai_max = 120

# Initialiser le navigateur
driver = webdriver.Chrome()

for i in range(nombre_recherches):
    terme = random.choice(termes_recherche)
    
    try:
        # Aller sur Google
        driver.get("https://www.google.com")
        time.sleep(random.uniform(3, 7))
        
        # Trouver la barre de recherche et taper
        search_box = driver.find_element(By.NAME, "q")
        search_box.send_keys(terme)
        time.sleep(random.uniform(1, 3))
        search_box.send_keys(Keys.RETURN)
        
        # Simuler un comportement humain
        time.sleep(random.uniform(5, 15))
        
        print(f"Recherche {i+1}/{nombre_recherches}: {terme}")
        
        # Attendre avant la prochaine recherche
        attente = random.uniform(delai_min, delai_max)
        time.sleep(attente)
        
    except Exception as e:
        print(f"Erreur: {e}")

driver.quit()