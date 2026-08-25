"""
scraper_scrapy.py
Solução 2: coleta via Scrapy, desacoplada do event loop do Streamlit/Colab
usando crochet (necessário porque o reactor do Twisted só pode ser
iniciado uma vez por processo, e tanto o Streamlit quanto o Colab
reexecutam código no mesmo processo).
"""

import crochet
crochet.setup()  # idempotente: pode ser chamado várias vezes sem problema

import scrapy
from scrapy.crawler import CrawlerRunner


class WikiSpider(scrapy.Spider):
    name = "wiki_spider"

    custom_settings = {
        "USER_AGENT": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "ROBOTSTXT_OBEY": False,
        # Antes estava LOG_ENABLED=False -> erros de rede ficavam invisíveis.
        # Agora só reduzimos o nível de log, sem escondê-lo por completo.
        "LOG_LEVEL": "ERROR",
        "RETRY_TIMES": 2,
        "DOWNLOAD_TIMEOUT": 20,
    }

    def __init__(self, url=None, result_holder=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_urls = [url]
        self.result_holder = result_holder
        if self.result_holder is not None:
            self.result_holder.setdefault("texto", "")
            self.result_holder.setdefault("erro", None)
            self.result_holder.setdefault("status", None)

    def start_requests(self):
        for url in self.start_urls:
            yield scrapy.Request(url, callback=self.parse, errback=self.handle_error)

    def parse(self, response):
        if self.result_holder is not None:
            self.result_holder["status"] = response.status

        paragraphs = response.css("#mw-content-text p::text").getall()
        texto = " ".join(paragraphs).strip()

        if self.result_holder is not None:
            self.result_holder["texto"] = texto
            if not texto:
                # Página respondeu, mas o seletor não achou nada — normalmente
                # indica página de desambiguação/redirecionamento incomum.
                self.result_holder["erro"] = (
                    f"Página respondeu (status {response.status}) mas nenhum "
                    "parágrafo foi encontrado em '#mw-content-text p'."
                )
        yield {"texto": texto}

    def handle_error(self, failure):
        """Chamado quando a requisição falha (timeout, DNS, SSL, conexão recusada etc.)."""
        if self.result_holder is not None:
            self.result_holder["erro"] = repr(failure.value)
            if failure.value and hasattr(failure.value, "response") and failure.value.response is not None:
                self.result_holder["status"] = failure.value.response.status


@crochet.wait_for(timeout=60)
def _run_spider(url: str):
    """
    Roda o CrawlerRunner (não o CrawlerProcess!) porque o Runner não
    tenta iniciar/parar o reactor sozinho — quem cuida disso é o crochet.   

    IMPORTANTE: Scrapy >= 2.7 por padrão exige o reactor asyncio
    (twisted.internet.asyncioreactor.AsyncioSelectorReactor), mas o
    crochet instala o reactor clássico do Twisted. Isso causa uma
    exceção síncrona ("does not match the requested one") assim que o
    Crawler é criado — ANTES de qualquer requisição HTTP ser feita.
    Por isso o texto vinha vazio sem nenhum erro de rede aparecer:
    a requisição nunca chegava a sair. TWISTED_REACTOR=None desativa
    essa exigência e deixa o Scrapy usar o reactor que já está rodando.
    """
    holder = {"texto": "", "erro": None, "status": None}
    try:
        runner = CrawlerRunner(settings={
            "TWISTED_REACTOR": None,
            "LOG_LEVEL": "ERROR",
        })
        deferred = runner.crawl(WikiSpider, url=url, result_holder=holder)
    except Exception as e:
        # Captura qualquer exceção síncrona (ex.: mismatch de reactor)
        # que aconteça ANTES do crawl virar um Deferred, para nunca
        # sumir silenciosamente.
        import traceback
        from twisted.internet import defer

        holder["erro"] = f"{type(e).__name__}: {e}"
        holder["traceback"] = traceback.format_exc()
        return defer.succeed(holder)

    deferred.addBoth(lambda _: holder)
    return deferred



def run_spider_sync(url: str) -> str:
    """
    Função síncrona que a interface Streamlit chama normalmente.
    Levanta RuntimeError com a causa real se a coleta falhou, em vez de
    devolver silenciosamente uma string vazia.
    """
    holder = _run_spider(url)
    texto = holder.get("texto", "")
    if not texto and holder.get("erro"):
        detalhe = holder["erro"]
        tb = holder.get("traceback")
        if tb:
            detalhe += "\n" + tb
        raise RuntimeError(
            f"Scrapy falhou ao coletar {url} (status={holder.get('status')}): {detalhe}"
        )
    return texto
