"""Publica no máximo um Reel por execução, pela API oficial do Instagram."""
import datetime as dt
import os
import sys
import time

import requests

from comum import Drive, agora, config

API = f"https://graph.instagram.com/{os.environ.get('GRAPH_VERSION') or 'v21.0'}"


def chamar(metodo, caminho, **dados):
    dados["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    r = requests.request(metodo, f"{API}/{caminho}", timeout=60,
                         **({"params": dados} if metodo == "GET" else {"data": dados}))
    if r.status_code != 200:
        raise RuntimeError(f"Instagram HTTP {r.status_code}: {r.text[:500]}")
    return r.json()


# Comentário de convite: sai logo depois do post, pra você fixar no app.
# (A API não tem como fixar comentário; isso continua manual.)
SEP = "\nㅤ\n"
_ABERTURAS = [("Gostou?", "Liked it?"), ("Curtiu?", "Enjoyed it?"), ("Que onda! 🌊", "What a wave! 🌊")]
_CONVITES = [
    ("Manda pra aquele amigo que surfa e segue o {a} 🤙", "Send it to your surf buddy and follow {a} 🤙"),
    ("Compartilha com quem ama o mar e segue o {a} 🌊", "Share it with someone who loves the ocean and follow {a} 🌊"),
    ("Segue o {a} pra não perder a próxima onda 🔥", "Follow {a} so you don't miss the next wave 🔥"),
    ("Marca quem teria coragem de dropar essa 👇", "Tag someone who would drop in on this one 👇"),
    ("Manda pro grupo do surf e segue o {a} 🏄", "Send it to your surf crew and follow {a} 🏄"),
    ("Compartilha esse e segue o {a} 💪", "Share this and follow {a} 💪"),
    ("Segue o {a} e marca um amigo aí embaixo 🤙", "Follow {a} and tag a friend below 🤙"),
]


def comentario_convite(arroba, sorteio=None):
    import random
    r = sorteio or random
    (pt0, en0), (pt1, en1) = r.choice(_ABERTURAS), r.choice(_CONVITES)
    return f"🇧🇷 {pt0} {pt1.format(a=arroba)}{SEP}🇺🇸 {en0} {en1.format(a=arroba)}"


def comentar(midia, cfg, chamar):
    """Falha aqui nunca derruba o post."""
    if not cfg.get("comentario_fixo"):
        return None
    try:
        cid = chamar("POST", f"{midia}/comments", message=comentario_convite(cfg["arroba"]))["id"]
        print(f"Comentário de convite publicado ({cid}). Fixe pelo app.")
        return cid
    except Exception as e:
        print(f"AVISO: comentário de convite falhou: {e}")
        return None


def inicio_da_janela(t, cfg):
    i = t.replace(hour=cfg["hora_inicio_utc"], minute=0, second=0, microsecond=0)
    return i if i <= t else i - dt.timedelta(days=1)


def pode_postar(t, publicados, cfg):
    ini, fim = cfg["hora_inicio_utc"], cfg["hora_fim_utc"]
    dentro = ini <= t.hour < fim if ini < fim else t.hour >= ini or t.hour < fim
    if not dentro:
        return False, "fora do horário"
    hoje = [p for p in publicados if p >= inicio_da_janela(t, cfg)]
    if len(hoje) >= cfg["posts_por_dia"]:
        return False, "meta do dia batida"
    if publicados and (t - max(publicados)).total_seconds() < cfg["intervalo_minimo_min"] * 60:
        return False, "último post muito recente"
    return True, f"{len(hoje)}/{cfg['posts_por_dia']} hoje"


def main(drive=None, cfg=None, chamar=chamar, forcar=False, espera=10):
    cfg, drive = cfg or config(), drive or Drive()
    feitos = [dt.datetime.fromisoformat(f["appProperties"]["postado_em"]) for f in drive.listar("postados")
              if (f.get("appProperties") or {}).get("postado_em")]
    fila = []
    for f in drive.listar("fila"):
        if (f.get("appProperties") or {}).get("estado") == "publicando":
            # Morreu no meio: pode já estar no ar. Na dúvida, não posta de novo.
            print(f"AVISO: {f['name']} foi para 'erro'; confira no Instagram se saiu.")
            drive.mover(f["id"], "fila", "erro")
        elif not (f.get("description") or "").strip():
            print(f"AVISO: {f['name']} sem legenda; coloque na pasta 'entrada', não na 'fila'.")
        else:
            fila.append(f)
    ok, motivo = pode_postar(agora(), feitos, cfg)
    print(f"Ritmo: {motivo}")
    if not (ok or forcar):
        return 0
    if not fila:
        print("Fila vazia.")
        return 0
    f, conta = fila[0], os.environ["IG_USER_ID"]
    url = drive.abrir_link(f["id"])
    try:
        cont = chamar("POST", f"{conta}/media", media_type="REELS", video_url=url, caption=f["description"])["id"]
        for _ in range(60):
            s = chamar("GET", cont, fields="status_code,status")
            if s["status_code"] == "FINISHED":
                break
            if s["status_code"] == "ERROR":
                drive.mover(f["id"], "fila", "erro")
                raise RuntimeError(f"Instagram recusou o vídeo: {s.get('status')}")
            time.sleep(espera)
        else:
            raise RuntimeError("Instagram demorou demais; tenta de novo na próxima rodada")
        drive.marcar(f["id"], estado="publicando")
        midia = chamar("POST", f"{conta}/media_publish", creation_id=cont)["id"]
        drive.marcar(f["id"], estado="postado", media_id=str(midia), postado_em=agora().isoformat())
        drive.mover(f["id"], "fila", "postados")
        print(f"No ar: {f['name']} ({midia})")
        comentar(midia, cfg, chamar)
    finally:
        try:
            drive.fechar_link(f["id"])
        except Exception as e:
            print(f"AVISO: link público não foi fechado: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main(forcar=os.environ.get("FORCAR") == "true"))
