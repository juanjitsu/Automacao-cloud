"""De onde vêm os vídeos. Cada fonte devolve dicts:
{chave, nome, texto, credito, baixar(destino)}  -- 'texto' é o que a IA pode afirmar."""
import json
import os
import re
import subprocess
import sys

import requests


def _salvar(url, destino, **kw):
    with requests.get(url, stream=True, timeout=120, **kw) as r:
        r.raise_for_status()
        with open(destino, "wb") as f:
            for bloco in r.iter_content(1 << 20):
                f.write(bloco)


def entrada(drive):
    """Vídeos que o Juan jogou na pasta 'entrada' pelo celular."""
    for f in drive.listar("entrada"):
        yield {"chave": f"drive:{f['id']}", "nome": f["name"], "texto": f.get("description") or "",
               "credito": "", "id_entrada": f["id"],
               "baixar": lambda d, i=f["id"]: drive.baixar(i, d)}


def interpretar_links(texto):
    """Uma linha por vídeo:  link | @credito | o que é o vídeo   (os dois últimos opcionais)"""
    for linha in texto.splitlines():
        partes = [p.strip() for p in linha.split("|")]
        if re.match(r"https?://\S+$", partes[0]):
            partes += ["", ""]
            yield partes[0], partes[1], partes[2]


def links(drive):
    for url, credito, nota in interpretar_links(drive.ler_links()):
        def baixar(destino, url=url):
            # Sem login e sem cookies, de propósito. Se o site exigir login,
            # falha e o vídeo entra pela pasta 'entrada'.
            r = subprocess.run(
                [sys.executable, "-m", "yt_dlp", "--no-playlist", "--force-overwrites",
                 "--max-filesize", "300M", "-f", "bv*[height<=1920]+ba/b",
                 "--merge-output-format", "mp4", "-o", str(destino), "--", url],
                capture_output=True, text=True, timeout=600)
            if r.returncode or not os.path.exists(destino):
                raise RuntimeError(f"não baixou: {(r.stderr or 'sem arquivo').strip()[-300:]}")
        yield {"chave": f"link:{url}", "nome": url, "texto": nota, "credito": credito, "baixar": baixar}


def nasa(buscas):
    for q in buscas:
        r = requests.get("https://images-api.nasa.gov/search",
                         params={"q": q, "media_type": "video", "page_size": 25}, timeout=60)
        r.raise_for_status()
        for item in r.json()["collection"]["items"]:
            d = item["data"][0]
            texto = f"{d.get('title', '')}\n{d.get('description', '')}"
            if re.search(r"copyright|©|courtesy", texto, re.I):
                continue  # material de terceiros dentro do acervo

            def baixar(destino, nid=d["nasa_id"]):
                a = requests.get(f"https://images-api.nasa.gov/asset/{requests.utils.quote(nid)}", timeout=60)
                a.raise_for_status()
                urls = [i["href"].replace("http://", "https://") for i in a.json()["collection"]["items"]]
                mp4 = [u for alvo in ("~large.mp4", "~medium.mp4", "~orig.mp4", "~mobile.mp4", ".mp4")
                       for u in urls if u.endswith(alvo)]
                if not mp4:
                    raise RuntimeError("sem mp4")
                _salvar(requests.utils.requote_uri(mp4[0]), destino)
            yield {"chave": f"nasa:{d['nasa_id']}", "nome": d.get("title", ""), "texto": texto[:3000],
                   "credito": "Vídeo: NASA", "baixar": baixar}


def pexels(buscas):
    chave = os.environ.get("PEXELS_API_KEY")
    if not chave:
        return
    for q in buscas:
        r = requests.get("https://api.pexels.com/v1/videos/search", headers={"Authorization": chave},
                         params={"query": q, "orientation": "portrait", "per_page": 20}, timeout=60)
        r.raise_for_status()
        for v in r.json()["videos"]:
            arqs = [a for a in v["video_files"] if a.get("file_type") == "video/mp4" and (a.get("width") or 0) <= 1440]
            if not arqs:
                continue
            melhor = max(arqs, key=lambda a: a.get("width") or 0)
            yield {"chave": f"pexels:{v['id']}", "nome": q,
                   "texto": f"Banco de imagens. Assunto buscado: {q}. Página: {v.get('url', '')}",
                   "credito": f"Vídeo: {v['user']['name']} / Pexels",
                   "baixar": lambda d, u=melhor["link"]: _salvar(u, d)}


COOKIES = os.environ.get("IG_COOKIES_FILE", "ig_cookies.txt")


class CookiesVencidos(RuntimeError):
    pass


def ler_dump(texto):
    """Lê a saída do 'gallery-dl -j' e devolve um reel (vídeo único) por post."""
    vistos = set()
    for msg in json.loads(texto or "[]"):
        if not (isinstance(msg, list) and len(msg) >= 3 and msg[0] == 3):
            continue
        url, m = msg[1], msg[2]
        sc = m.get("post_shortcode") or m.get("shortcode")
        if not sc or sc in vistos or m.get("extension") != "mp4" or (m.get("count") or 1) > 1:
            continue
        vistos.add(sc)
        yield {"shortcode": sc, "url": url, "texto": (m.get("description") or "")[:3000],
               "usuario": m.get("username") or "", "post_url": m.get("post_url") or f"https://www.instagram.com/reel/{sc}/"}


def listar_perfil(perfil, n):
    if not os.path.exists(COOKIES):
        raise CookiesVencidos("sem o arquivo de cookies da conta reserva (secret IG_COOKIES)")
    r = subprocess.run(
        [sys.executable, "-m", "gallery_dl", "-j", "-C", COOKIES, "--post-range", f"1-{n}",
         "--sleep-request", "2-5", f"https://www.instagram.com/{perfil.strip('@ ')}/reels/"],
        capture_output=True, text=True, timeout=900)
    erro = r.stderr.strip()
    if re.search(r"login|log in|401|redirect|checkpoint|challenge", erro, re.I):
        raise CookiesVencidos(f"Instagram pediu login: a conta reserva saiu ou foi bloqueada ({erro[-200:]})")
    if r.returncode and not r.stdout.strip():
        raise RuntimeError(erro[-300:] or "gallery-dl falhou sem mensagem")
    return list(ler_dump(r.stdout))


def perfil(nome, n):
    """Reels mais novos de um perfil-fonte, vistos pela conta reserva (nunca pela página)."""
    for p in listar_perfil(nome, n):
        def baixar(destino, p=p):
            try:
                _salvar(p["url"], destino)  # link direto do CDN, sem login
            except Exception:
                r = subprocess.run(
                    [sys.executable, "-m", "gallery_dl", "-C", COOKIES, "-D", os.path.dirname(destino),
                     "-f", os.path.basename(destino), p["post_url"]],
                    capture_output=True, text=True, timeout=600)
                if not os.path.exists(destino):
                    raise RuntimeError(f"não baixou: {r.stderr.strip()[-300:]}")
        credito = "@" + (p["usuario"] or nome.strip("@ "))
        yield {"chave": f"ig:{p['shortcode']}", "nome": f"{credito} {p['shortcode']}", "texto": p["texto"],
               "credito": f"🎥 {credito}", "baixar": baixar}
