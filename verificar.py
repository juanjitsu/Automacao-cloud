"""Confere todas as chaves sem publicar nada. Rode este primeiro."""
import os
import sys


def drive():
    from comum import Drive
    d = Drive()
    d.ler_links()
    d.ler_historico()
    return "pastas criadas: " + ", ".join(d.pastas)


def instagram():
    from publicar import chamar
    r = chamar("GET", "me", fields="user_id,username")
    if str(r["user_id"]) != os.environ["IG_USER_ID"]:
        raise RuntimeError(f"IG_USER_ID deveria ser {r['user_id']}")
    return "@" + r["username"]


def ia():
    import anthropic
    from legenda import MODELO
    anthropic.Anthropic().messages.create(model=MODELO, max_tokens=50,
                                          messages=[{"role": "user", "content": "Responda ok"}])
    return MODELO


def conta_reserva():
    import fontes
    from comum import config
    perfis = config()["perfis_fonte"]
    if not perfis:
        return "nenhum perfil em perfis_fonte (config.json) ainda; pulei"
    achados = fontes.listar_perfil(perfis[0], 2)
    return f"logada; viu {len(achados)} reel(s) de @{perfis[0].strip('@ ')}"


falhas = 0
for nome, teste in (("Google Drive", drive), ("Instagram", instagram), ("IA", ia), ("Conta reserva", conta_reserva)):
    try:
        print(f"OK     {nome}: {teste()}")
    except Exception as e:
        falhas += 1
        print(f"FALTA  {nome}: {type(e).__name__}: {str(e)[:300]}")
sys.exit(1 if falhas else 0)
