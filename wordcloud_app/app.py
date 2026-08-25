"""
app.py
Data App em Streamlit para o exercício de webscraping em Wikipédia (pt).

Coleta as 5 páginas correspondentes aos termos digitados, concatena o texto,
limpa stopwords, mede/registra o tempo de execução e permite contar quantas
vezes uma palavra aparece no texto final. O método de coleta (requests+bs4
ou Scrapy+crochet) é escolhido pelo usuário.
"""

import time
from datetime import datetime

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from wordcloud import WordCloud

from scraper_scrapy import run_spider_sync
from utils import resolve_wiki_url, clean_text, count_word, extract_text_requests

st.set_page_config(page_title="Nuvem de Palavras - Wikipédia", layout="wide")
st.title("🔎 Webscraping — 5 termos da Wikipédia (PT)")
st.caption(
    "Digite 5 termos, escolha o método de coleta (requests+BeautifulSoup ou "
    "Scrapy+crochet), e o app junta o texto das 5 páginas, limpa as stopwords, "
    "gera a nuvem de palavras e permite contar a frequência de uma palavra."
)


def plot_wordcloud(texto_limpo: str):
    if not texto_limpo.strip():
        st.warning("Não sobrou texto suficiente após a limpeza para gerar a nuvem.")
        return
    wc = WordCloud(width=1000, height=500, background_color="white", colormap="viridis")
    wc.generate(texto_limpo)
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    st.pyplot(fig)

# ---------------------------------------------------------------------------
# Registro de tempo de execução — guarda o histórico na sessão para
# comparar as duas soluções (requests+bs4 vs Scrapy+crochet) ao longo
# de várias buscas, em vez de mostrar o tempo só uma vez e perder.
# ---------------------------------------------------------------------------
if "historico_tempos" not in st.session_state:
    st.session_state["historico_tempos"] = []


def registrar_tempo(metodo: str, termo: str, tempo_s: float, n_paginas: int = 1, n_palavras: int = None):
    st.session_state["historico_tempos"].append(
        {
            "horário": datetime.now().strftime("%H:%M:%S"),
            "método": metodo,
            "termo(s)": termo,
            "páginas": n_paginas,
            "tempo (s)": round(tempo_s, 3),
            "palavras após limpeza": n_palavras,
        }
    )


# ---------------------------------------------------------------------------
# Coleta das 5 páginas
# ---------------------------------------------------------------------------
st.header("Coletar as 5 páginas")

termos_str = st.text_input(
    "Digite 5 termos separados por vírgula",
    placeholder=(
        "Universidade Federal do Rio Grande do Norte, Ciência de Dados, "
        "Aprendizado de Máquina, Engenharia de Software, Armazém de Dados"
    ),
)
metodo = st.radio("Método de coleta", ["requests + BeautifulSoup", "Scrapy + crochet"], horizontal=True)

if st.button("Coletar as 5 páginas e limpar texto"):
    termos = [t.strip() for t in termos_str.split(",") if t.strip()]
    if len(termos) != 5:
        st.error(f"Você digitou {len(termos)} termo(s). Digite exatamente 5, separados por vírgula.")
    else:
        textos = []
        progress = st.progress(0.0)
        status = st.empty()
        erro_em_algum_termo = False
        inicio = time.time()
        for i, termo in enumerate(termos):
            url = resolve_wiki_url(termo)
            status.write(f"Coletando: **{termo}** → {url}")
            try:
                if metodo == "requests + BeautifulSoup":
                    texto = extract_text_requests(url)
                else:
                    texto = run_spider_sync(url)
            except Exception as e:
                st.error(f"Falha ao coletar '{termo}' ({url}): {e}")
                texto = ""
                erro_em_algum_termo = True
            textos.append(texto)
            progress.progress((i + 1) / 5)
        tempo_total = time.time() - inicio

        if erro_em_algum_termo:
            st.warning("Algum termo falhou — o texto final seguirá sem essa página.")

        texto_completo = " ".join(textos)
        texto_limpo = clean_text(texto_completo)

        # Guardamos tudo no session_state para que a página inteira
        # (resumo + nuvem) sobreviva a reruns causados por OUTROS
        # botões, como o de "Contar ocorrências" mais abaixo.
        st.session_state["texto_limpo_5"] = texto_limpo
        st.session_state["resumo_coleta_5"] = (
            f"⏱️ Tempo total de coleta das 5 páginas ({metodo}): {tempo_total:.3f} segundos\n\n"
            f"Texto final: {len(texto_completo)} caracteres brutos → "
            f"{len(texto_limpo.split())} palavras após remover stopwords"
        )
        registrar_tempo(metodo, termos_str, tempo_total, n_paginas=5, n_palavras=len(texto_limpo.split()))

# Tudo abaixo depende só do session_state, não do clique do botão acima,
# então continua na tela mesmo depois de clicar em "Contar ocorrências".
if "texto_limpo_5" in st.session_state:
    st.success(st.session_state["resumo_coleta_5"])
    with st.expander("Ver amostra do texto limpo"):
        texto_limpo = st.session_state["texto_limpo_5"]
        st.write(texto_limpo[:2000] + ("..." if len(texto_limpo) > 2000 else ""))

    st.subheader("☁️ Nuvem de palavras (texto conjunto das 5 páginas)")
    plot_wordcloud(st.session_state["texto_limpo_5"])

    st.divider()
    st.subheader("Contar ocorrências de uma palavra")
    palavra = st.text_input("Palavra a contar", key="palavra_busca")
    if st.button("Contar ocorrências"):
        qtd = count_word(st.session_state["texto_limpo_5"], palavra)
        st.metric(f"Ocorrências de '{palavra}' nas 5 páginas", qtd)

# ---------------------------------------------------------------------------
# Registro de tempos de execução (histórico da sessão)
# ---------------------------------------------------------------------------
st.divider()
st.header("📊 Registro de tempos de execução")

if not st.session_state["historico_tempos"]:
    st.caption("Nenhuma busca registrada ainda nesta sessão. Faça uma busca acima.")
else:
    df_tempos = pd.DataFrame(st.session_state["historico_tempos"])
    st.dataframe(df_tempos, use_container_width=True, hide_index=True)

    media_por_metodo = df_tempos.groupby("método")["tempo (s)"].mean().round(3)
    cols = st.columns(len(media_por_metodo))
    for col, (metodo_nome, media) in zip(cols, media_por_metodo.items()):
        col.metric(f"Média — {metodo_nome}", f"{media} s")

    col_a, col_b = st.columns(2)
    with col_a:
        csv = df_tempos.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Baixar registro em CSV",
            data=csv,
            file_name="registro_tempos_execucao.csv",
            mime="text/csv",
        )
    with col_b:
        if st.button("🗑️ Limpar registro"):
            st.session_state["historico_tempos"] = []
            st.rerun()
