import streamlit as st
import time
import json
import os
import requests
from datetime import datetime
from collections import Counter, defaultdict
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


class GoogleSearchSystem:
    def __init__(self, api_key, cx):
        self.api_key = api_key
        self.cx = cx
        self.base_url = "https://www.googleapis.com/customsearch/v1"
        self.history_file = "search_history.json"
        self.results_file = "search_results.json"
        
        self.stats = {
            "total_searches": 0,
            "total_results": 0,
            "unique_domains": set(),
            "search_by_category": defaultdict(int)
        }
    
    def search_google(self, query, num_results=10, lang="fr", country="cm"):
        """
        Effectue une recherche Google via l'API Custom Search
        """
        try:
            params = {
                "key": self.api_key,
                "cx": self.cx,
                "q": query,
                "num": min(num_results, 10),  # Max 10 par requête
                "lr": f"lang_{lang}",
                "gl": country
            }
            
            response = requests.get(self.base_url, params=params)
            response.raise_for_status()
            
            data = response.json()
            
            results = []
            if "items" in data:
                for item in data["items"]:
                    result = {
                        "title": item.get("title", ""),
                        "link": item.get("link", ""),
                        "snippet": item.get("snippet", ""),
                        "displayLink": item.get("displayLink", ""),
                        "timestamp": datetime.now().isoformat()
                    }
                    results.append(result)
                    
                    # Mise à jour des stats
                    domain = item.get("displayLink", "")
                    if domain:
                        self.stats["unique_domains"].add(domain)
            
            self.stats["total_searches"] += 1
            self.stats["total_results"] += len(results)
            
            # Sauvegarde
            self.save_search(query, results)
            
            return {
                "query": query,
                "results": results,
                "total_results": data.get("searchInformation", {}).get("totalResults", 0),
                "search_time": data.get("searchInformation", {}).get("searchTime", 0)
            }
            
        except requests.exceptions.RequestException as e:
            return {
                "error": f"Erreur API: {str(e)}",
                "query": query,
                "results": []
            }
    
    def search_multiple_queries(self, queries, num_results=10):
        """
        Effectue plusieurs recherches
        """
        all_results = []
        
        for query in queries:
            result = self.search_google(query, num_results)
            all_results.append(result)
            time.sleep(1)  # Respecter les limites de l'API
        
        return all_results
    
    def save_search(self, query, results):
        """
        Sauvegarde l'historique des recherches
        """
        history = self.load_history()
        
        search_entry = {
            "query": query,
            "timestamp": datetime.now().isoformat(),
            "num_results": len(results),
            "results": results
        }
        
        if query not in history:
            history[query] = []
        
        history[query].append(search_entry)
        
        with open(self.history_file, 'w', encoding='utf-8') as f:
            json.dump(history, f, indent=4, ensure_ascii=False)
    
    def load_history(self):
        """
        Charge l'historique des recherches
        """
        if os.path.exists(self.history_file):
            with open(self.history_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def analyze_results(self, results):
        """
        Analyse les résultats de recherche
        """
        analysis = {
            "domains": Counter(),
            "keywords": Counter(),
            "total_results": len(results)
        }
        
        for result in results:
            # Compter les domaines
            domain = result.get("displayLink", "")
            if domain:
                analysis["domains"][domain] += 1
            
            # Extraire les mots clés du snippet
            snippet = result.get("snippet", "").lower()
            words = snippet.split()
            # Filtrer les mots courts
            keywords = [w for w in words if len(w) > 4]
            analysis["keywords"].update(keywords[:5])
        
        return analysis
    
    def compare_searches(self, query1, query2):
        """
        Compare deux recherches
        """
        results1 = self.search_google(query1)
        results2 = self.search_google(query2)
        
        domains1 = set([r.get("displayLink") for r in results1["results"]])
        domains2 = set([r.get("displayLink") for r in results2["results"]])
        
        comparison = {
            "query1": query1,
            "query2": query2,
            "common_domains": list(domains1.intersection(domains2)),
            "unique_to_query1": list(domains1 - domains2),
            "unique_to_query2": list(domains2 - domains1),
            "similarity_score": len(domains1.intersection(domains2)) / max(len(domains1), len(domains2)) if domains1 or domains2 else 0
        }
        
        return comparison


def main():
    st.set_page_config(
        page_title="🔍 Système de Recherche Google",
        page_icon="🔍",
        layout="wide"
    )
    
    # CSS personnalisé
    st.markdown("""
    <style>
    .big-font {font-size:30px !important; font-weight:bold; color:#4285f4;}
    .search-result {
        background-color:#f8f9fa; 
        padding:15px; 
        border-radius:8px; 
        margin:10px 0;
        border-left:4px solid #4285f4;
    }
    .result-title {
        font-size:18px; 
        font-weight:bold; 
        color:#1a73e8;
    }
    .result-link {
        color:#5f6368; 
        font-size:14px;
    }
    .result-snippet {
        color:#202124; 
        line-height:1.6;
    }
    .stat-box {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
        border-radius: 10px;
        color: white;
        text-align: center;
    }
    </style>
    """, unsafe_allow_html=True)
    
    st.markdown('<p class="big-font">🔍 Système de Recherche Google Avancé</p>', unsafe_allow_html=True)
    
    # Sidebar - Configuration
    with st.sidebar:
        st.header("⚙️ Configuration API")
        
        api_key = st.text_input(
            "Google API Key", 
            value="AIzaSyBoEz82E56luhlY-uJCY0-FQrNldKQmhL4",
            type="password"
        )
        
        cx = st.text_input(
            "Custom Search Engine ID (CX)", 
            value="962ef61e4cd3740ec",
            type="password"
        )
        
        st.markdown("---")
        
        st.subheader("🎯 Paramètres de recherche")
        num_results = st.slider("Nombre de résultats", 1, 10, 10)
        language = st.selectbox("Langue", ["fr", "en", "es", "de"], index=0)
        country = st.selectbox("Pays", ["cm", "fr", "us", "gb"], index=0)
        
        st.markdown("---")
        
        st.info("""
        **📌 Guide rapide:**
        - Entrez votre requête
        - Cliquez sur Rechercher
        - Analysez les résultats
        - Comparez plusieurs recherches
        """)
        
        if st.button("🗑️ Effacer l'historique"):
            if os.path.exists("search_history.json"):
                os.remove("search_history.json")
                st.success("✅ Historique effacé!")
    
    # Initialiser le système
    if 'search_system' not in st.session_state:
        st.session_state.search_system = GoogleSearchSystem(api_key, cx)
    
    # Tabs principales
    tab1, tab2, tab3, tab4 = st.tabs(["🔍 Recherche Simple", "🔄 Recherches Multiples", "📊 Analyse", "📜 Historique"])
    
    # Tab 1: Recherche Simple
    with tab1:
        st.header("🔎 Recherche Google")
        
        col1, col2 = st.columns([3, 1])
        
        with col1:
            search_query = st.text_input(
                "Entrez votre recherche", 
                placeholder="Ex: bon plat camerounais",
                key="simple_search"
            )
        
        with col2:
            st.write("")
            st.write("")
            search_button = st.button("🔍 Rechercher", type="primary", use_container_width=True)
        
        # Suggestions de recherche
        suggestions = [
            "🍲 bon plat camerounais",
            "🏨 meilleur hôtel Yaoundé",
            "📱 téléphone pas cher",
            "🎓 université au Cameroun",
            "⚽ résultats foot aujourd'hui"
        ]
        
        st.write("**💡 Suggestions:**")
        cols = st.columns(len(suggestions))
        for idx, suggestion in enumerate(suggestions):
            with cols[idx]:
                if st.button(suggestion, key=f"sugg_{idx}"):
                    search_query = suggestion.replace("🍲 ", "").replace("🏨 ", "").replace("📱 ", "").replace("🎓 ", "").replace("⚽ ", "")
                    st.session_state.simple_search = search_query
                    search_button = True
        
        if search_button and search_query:
            with st.spinner(f"🔍 Recherche en cours: '{search_query}'..."):
                system = st.session_state.search_system
                search_result = system.search_google(search_query, num_results, language, country)
                
                if "error" in search_result:
                    st.error(f"❌ {search_result['error']}")
                else:
                    st.success(f"✅ {len(search_result['results'])} résultats trouvés en {search_result['search_time']} secondes")
                    
                    # Métadonnées
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("📊 Total résultats", search_result.get("total_results", 0))
                    with col2:
                        st.metric("⏱️ Temps", f"{search_result.get('search_time', 0)} sec")
                    with col3:
                        st.metric("📄 Affichés", len(search_result['results']))
                    
                    st.markdown("---")
                    
                    # Affichage des résultats
                    for idx, result in enumerate(search_result['results'], 1):
                        st.markdown(f"""
                        <div class="search-result">
                            <div class="result-title">{idx}. {result['title']}</div>
                            <div class="result-link">🔗 {result['displayLink']} • <a href="{result['link']}" target="_blank">Ouvrir</a></div>
                            <div class="result-snippet">{result['snippet']}</div>
                        </div>
                        """, unsafe_allow_html=True)
                    
                    # Analyse rapide
                    st.markdown("---")
                    st.subheader("📈 Analyse rapide")
                    
                    analysis = system.analyze_results(search_result['results'])
                    
                    col1, col2 = st.columns(2)
                    
                    with col1:
                        st.write("**🌐 Domaines les plus fréquents:**")
                        for domain, count in analysis['domains'].most_common(5):
                            st.write(f"- {domain}: {count} résultat(s)")
                    
                    with col2:
                        st.write("**🔑 Mots-clés fréquents:**")
                        for keyword, count in analysis['keywords'].most_common(10):
                            st.write(f"- {keyword}: {count}")
    
    # Tab 2: Recherches Multiples
    with tab2:
        st.header("🔄 Recherches Multiples")
        
        st.info("💡 Entrez plusieurs requêtes (une par ligne) pour effectuer des recherches en série")
        
        queries_text = st.text_area(
            "Vos recherches",
            value="bon plat camerounais\nmeilleur restaurant Yaoundé\nrecette ndolé",
            height=150
        )
        
        if st.button("🚀 Lancer les recherches", type="primary"):
            queries = [q.strip() for q in queries_text.split('\n') if q.strip()]
            
            if queries:
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                system = st.session_state.search_system
                all_results = []
                
                for idx, query in enumerate(queries):
                    status_text.text(f"🔍 Recherche {idx+1}/{len(queries)}: {query}")
                    progress_bar.progress((idx + 1) / len(queries))
                    
                    result = system.search_google(query, num_results, language, country)
                    all_results.append(result)
                    
                    time.sleep(1)  # Pause entre les requêtes
                
                status_text.text("✅ Toutes les recherches terminées!")
                
                # Résumé
                st.markdown("---")
                st.subheader("📊 Résumé des recherches")
                
                total_results_found = sum([len(r.get('results', [])) for r in all_results])
                st.metric("📄 Total résultats", total_results_found)
                
                # Affichage par recherche
                for result in all_results:
                    with st.expander(f"🔍 {result['query']} ({len(result.get('results', []))} résultats)"):
                        for idx, item in enumerate(result.get('results', []), 1):
                            st.markdown(f"""
                            **{idx}. {item['title']}**  
                            🔗 [{item['displayLink']}]({item['link']})  
                            {item['snippet']}
                            """)
                            st.markdown("---")
    
    # Tab 3: Analyse
    with tab3:
        st.header("📊 Analyse et Comparaison")
        
        st.subheader("🔀 Comparer deux recherches")
        
        col1, col2 = st.columns(2)
        
        with col1:
            query1 = st.text_input("Première recherche", placeholder="Ex: restaurant Yaoundé")
        
        with col2:
            query2 = st.text_input("Deuxième recherche", placeholder="Ex: restaurant Douala")
        
        if st.button("⚖️ Comparer", type="primary"):
            if query1 and query2:
                with st.spinner("Comparaison en cours..."):
                    system = st.session_state.search_system
                    comparison = system.compare_searches(query1, query2)
                    
                    st.markdown("---")
                    
                    # Score de similarité
                    similarity = comparison['similarity_score'] * 100
                    st.metric("🎯 Score de similarité", f"{similarity:.1f}%")
                    
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        st.write(f"**🔵 Commun ({len(comparison['common_domains'])})**")
                        for domain in comparison['common_domains'][:5]:
                            st.write(f"- {domain}")
                    
                    with col2:
                        st.write(f"**🟢 Unique à '{query1}' ({len(comparison['unique_to_query1'])})**")
                        for domain in comparison['unique_to_query1'][:5]:
                            st.write(f"- {domain}")
                    
                    with col3:
                        st.write(f"**🟡 Unique à '{query2}' ({len(comparison['unique_to_query2'])})**")
                        for domain in comparison['unique_to_query2'][:5]:
                            st.write(f"- {domain}")
        
        # Statistiques globales
        st.markdown("---")
        st.subheader("📈 Statistiques globales")
        
        system = st.session_state.search_system
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown(f"""
            <div class="stat-box">
                <h2>{system.stats['total_searches']}</h2>
                <p>Recherches effectuées</p>
            </div>
            """, unsafe_allow_html=True)
        
        with col2:
            st.markdown(f"""
            <div class="stat-box">
                <h2>{system.stats['total_results']}</h2>
                <p>Résultats collectés</p>
            </div>
            """, unsafe_allow_html=True)
        
        with col3:
            st.markdown(f"""
            <div class="stat-box">
                <h2>{len(system.stats['unique_domains'])}</h2>
                <p>Domaines uniques</p>
            </div>
            """, unsafe_allow_html=True)
    
    # Tab 4: Historique
    with tab4:
        st.header("📜 Historique des recherches")
        
        system = st.session_state.search_system
        history = system.load_history()
        
        if history:
            st.info(f"📊 {len(history)} recherche(s) enregistrée(s)")
            
            # Filtre
            search_filter = st.text_input("🔍 Filtrer l'historique", placeholder="Mot-clé...")
            
            for query, searches in history.items():
                if search_filter.lower() in query.lower() or not search_filter:
                    with st.expander(f"🔍 {query} ({len(searches)} recherche(s))"):
                        for search in reversed(searches[-5:]):  # Dernières 5
                            st.write(f"**📅 {search['timestamp'][:19]}**")
                            st.write(f"📊 {search['num_results']} résultats")
                            
                            for idx, result in enumerate(search['results'][:3], 1):
                                st.markdown(f"**{idx}.** [{result['title']}]({result['link']})")
                            
                            st.markdown("---")
            
            # Export
            if st.button("💾 Exporter l'historique (JSON)"):
                json_str = json.dumps(history, indent=4, ensure_ascii=False)
                st.download_button(
                    label="📥 Télécharger",
                    data=json_str,
                    file_name=f"search_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                    mime="application/json"
                )
        else:
            st.info("Aucune recherche dans l'historique. Effectuez votre première recherche!")


if __name__ == "__main__":
    main()