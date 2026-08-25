"""
utils.py
Funções compartilhadas pelas duas soluções de scraping (requests/bs4 e scrapy).
"""

import re
import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; EducacionalBot/1.0; +https://example.com)"}

# ---------------------------------------------------------------------------
# Stopwords em português.
# Tentamos usar o NLTK (mais completo). Se o download falhar (sem internet
# no ambiente, por exemplo), caímos numa lista manual razoavelmente completa,
# para o app nunca quebrar por causa disso.
# ---------------------------------------------------------------------------
def _load_stopwords():
    try:
        import nltk
        from nltk.corpus import stopwords
        try:
            return set(stopwords.words("portuguese"))
        except LookupError:
            nltk.download("stopwords", quiet=True)
            return set(stopwords.words("portuguese"))
    except Exception:
        # Fallback manual caso o NLTK/download não esteja disponível
        return {
            "a", "à", "ao", "aos", "aquela", "aquelas", "aquele", "aqueles", "aquilo",
            "as", "às", "até", "com", "como", "da", "das", "de", "dela", "delas",
            "dele", "deles", "depois", "do", "dos", "e", "é", "ela", "elas", "ele",
            "eles", "em", "entre", "era", "eram", "essa", "essas", "esse", "esses",
            "esta", "está", "estamos", "estas", "estava", "estavam", "este", "esteja",
            "estejam", "estes", "esteve", "estive", "estivemos", "estiveram", "estou",
            "eu", "foi", "fomos", "for", "foram", "fosse", "fossem", "fui", "há",
            "isso", "isto", "já", "lhe", "lhes", "mais", "mas", "me", "mesmo", "meu",
            "meus", "minha", "minhas", "muito", "na", "não", "nas", "nem", "no",
            "nos", "nós", "nossa", "nossas", "nosso", "nossos", "num", "numa", "o",
            "os", "ou", "para", "pela", "pelas", "pelo", "pelos", "por", "qual",
            "quando", "que", "quem", "são", "se", "seja", "sejam", "sem", "ser",
            "será", "seu", "seus", "só", "somos", "sua", "suas", "também", "te",
            "tem", "têm", "tenho", "ter", "teu", "teus", "tinha", "tinham", "tive",
            "tivemos", "tiveram", "tu", "tua", "tuas", "um", "uma", "você", "vocês",
            "vos", "vosso", "vossos",
        }


STOPWORDS_PT = _load_stopwords()


def build_wiki_url(term: str) -> str:
    """Converte um termo digitado pelo usuário na URL da Wikipédia em pt (best-effort)."""
    term_fmt = term.strip().replace(" ", "_")
    return f"https://pt.wikipedia.org/wiki/{term_fmt}"


def resolve_wiki_url(term: str) -> str:
    """
    Usa a API de busca da Wikipédia (MediaWiki API) para encontrar o título
    EXATO do artigo, evitando 404 por causa de maiúscula/minúscula errada
    (ex.: usuário digita "Ciência de Dados", mas o artigo real é
    "Ciência de dados", com "d" minúsculo).

    Se a busca falhar por qualquer motivo (sem internet, API fora do ar etc.),
    cai de volta no comportamento simples de build_wiki_url().
    """
    try:
        api_url = "https://pt.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": term,
            "format": "json",
            "srlimit": 1,
        }
        resp = requests.get(api_url, params=params, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        results = data.get("query", {}).get("search", [])
        if results:
            titulo_exato = results[0]["title"]
            titulo_fmt = titulo_exato.strip().replace(" ", "_")
            return f"https://pt.wikipedia.org/wiki/{titulo_fmt}"
        
    except Exception:
        pass

    return build_wiki_url(term)


def extract_text_requests(url: str) -> str:
    """Solução 1: baixa a página com requests e extrai os parágrafos com BeautifulSoup."""
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, "html.parser")

    content_div = soup.find("div", {"id": "mw-content-text"})
    if not content_div:
        return ""

    paragraphs = content_div.find_all("p")
    texto = " ".join(p.get_text() for p in paragraphs)
    return texto


def clean_text(texto: str) -> str:
    """
    Limpa o texto:
    - minúsculas
    - remove marcações de referência tipo [1], [nota 2]
    - remove pontuação/números
    - remove stopwords e palavras muito curtas
    """
    texto = texto.lower()
    texto = re.sub(r"\[[^\]]*\]", " ", texto)          # remove [1], [carece de fontes] etc.
    texto = re.sub(r"[^a-zà-ÿ\s]", " ", texto)         # mantém letras (com acento) e espaços
    palavras = texto.split()
    palavras_limpas = [
        p for p in palavras
        if p not in STOPWORDS_PT and len(p) > 2
    ]
    return " ".join(palavras_limpas)


def count_word(texto_limpo: str, palavra: str) -> int:
    """Conta quantas vezes uma palavra aparece no texto já limpo."""
    palavra = palavra.strip().lower()
    if not palavra:
        return 0
    palavras = texto_limpo.split()
    return palavras.count(palavra)
