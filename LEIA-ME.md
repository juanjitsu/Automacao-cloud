# Automação Cloud — página de fatos

Tudo roda no GitHub Actions. O PC só é usado uma vez, na configuração.

## Como funciona

```
perfis-fonte ──(conta reserva)──┐
pasta "entrada" no Drive ───────┼─> 2. Abastecer ─> pasta "revisar" ─(você move)─> "fila" ─> 3. Publicar ─> "postados"
doc "LINKS" no Drive ───────────┘     baixa, monta 1080x1920,                                 1 Reel por vez
                                      marca d'água, legenda IA
```

- **Conta reserva** só baixa. **A página** só posta. Nunca a mesma conta.
- `historico.json` no Drive guarda tudo que já entrou: nada é baixado duas vezes.
- Pasta `revisar`: só é usada com `revisar_antes_de_postar` = `true` (hoje está `false`: aprovação direta). Quando confiar, troque
  `revisar_antes_de_postar` para `false` no `config.json` e vai direto pra fila.
- Se o job cair no meio da publicação, o vídeo vai para `erro` em vez de ser
  postado de novo. Na dúvida, não posta duas vezes.
- Se a conta reserva perder o login, o job "Abastecer" fica vermelho e o
  GitHub te manda e-mail.

## Workflows

| workflow | quando | o que faz |
|---|---|---|
| 1. Verificar chaves | só manual | testa Drive, Instagram, IA e conta reserva, sem postar |
| 2. Abastecer | 09:17 e 20:43 UTC | baixa e prepara até 5 vídeos |
| 3. Publicar | 10x por dia | posta se couber na meta (6/dia, 100 min entre posts) |

Roda sozinho por padrão. Para pausar, crie a variável `LIGADO` = `false`
(Settings → Secrets and variables → Actions → aba Variables).
O botão "Run workflow" do Publicar posta na hora, ignorando horário e meta.

## Configuração (uma vez)

### 1. Contas
- [ ] Instagram da **página** (profissional: Criador de conteúdo ou Empresa)
- [ ] Instagram **reserva**, com e-mail diferente, sem seguir a página
- [ ] Uma conta Google nova para esta página (o Drive do BJJ já encheu uma vez)

### 2. Google Drive
1. Na conta Google nova, crie uma pasta (ex: `automacao_fatos`). Abra a pasta;
   o ID é o final do endereço, depois de `folders/`.
2. No Google Cloud, no projeto `bjj-creative-youtube` que já está em produção:
   APIs e serviços → Biblioteca → ative a **Google Drive API**.
3. Use o mesmo `client_secret.json` do YouTube (tipo Desktop), nesta pasta.
4. No PC: `py -m pip install google-auth-oauthlib` e `py obter_token_drive.py`.
   Quando o navegador abrir, entre com a **conta Google nova**.
5. O script mostra três valores. Cole direto nos secrets do GitHub.

As pastas `entrada`, `revisar`, `fila`, `postados`, `erro`, o doc `LINKS` e o
`historico.json` são criados sozinhos na primeira execução. Não apague essas
pastas depois: só os arquivos de dentro.

### 3. Instagram da página
No app da Meta "Automação Trading – IG" (Instagram → API setup with Instagram
login): adicione a página como Instagram Tester, aceite o convite no app do
Instagram, gere o token **já logado na página**. Copie o token e o ID da conta.

### 4. Conta reserva (cookies)
1. No Chrome, instale a extensão **Get cookies.txt LOCALLY**.
2. Entre no instagram.com com a **conta reserva** (de preferência numa janela
   de perfil separado do Chrome, para não misturar com a sua).
3. Clique na extensão → Export (formato Netscape). Abra o arquivo, copie tudo.
4. Cole no secret `IG_COOKIES`.
5. Não clique em "sair" nessa conta depois: sair invalida os cookies.

Quando o e-mail de "renove os cookies" chegar, repita os passos 2 a 4.

### 5. Secrets do GitHub
Settings → Secrets and variables → Actions → New repository secret.

| secret | de onde vem |
|---|---|
| `GDRIVE_CLIENT_ID` | passo 2 |
| `GDRIVE_CLIENT_SECRET` | passo 2 |
| `GDRIVE_REFRESH_TOKEN` | passo 2 |
| `GDRIVE_PASTA_BASE` | ID da pasta, passo 2.1 |
| `IG_USER_ID` | passo 3 |
| `IG_ACCESS_TOKEN` | passo 3 |
| `ANTHROPIC_API_KEY` | a mesma do projeto BJJ |
| `IG_COOKIES` | passo 4 |
| `PEXELS_API_KEY` | opcional, só se usar banco de vídeos |

### 6. config.json
Preencha `nome_da_pagina`, `arroba`, `tema` e a lista `perfis_fonte`
(sem @, ex: `["perfil1", "perfil2"]`). Para usar sua marca d'água em vez do
@ escrito, coloque um `logo.png` (fundo transparente) na pasta `marca/`. Para colar um clipe no fim de cada vídeo, coloque `marca/outro.mp4`.

### 7. Ligar
1. Actions → **1. Verificar chaves** → Run workflow. Tudo tem que dar `OK`.
2. Actions → **2. Abastecer** → Run workflow. Confira os vídeos na pasta `revisar`.
3. Mova um para `fila`, rode **3. Publicar** à mão e veja se saiu.
4. Crie a variável `LIGADO` = `true`.

## Outras formas de pôr vídeo na fila
- **Pasta `entrada`**: jogue um vídeo pelo app do Drive no celular. Ele passa
  pela montagem e pela legenda igual aos outros. Escreva na "descrição" do
  arquivo o que é o vídeo, se quiser que a legenda use isso.
- **Doc `LINKS`**: uma linha por vídeo, `link | @credito | o que é`. Os dois
  últimos são opcionais. Só funciona para sites que deixam baixar sem login.

## Regras herdadas do projeto BJJ
1. Alterar cron no máximo uma vez por dia, e esperar.
2. Minutos quebrados, nunca `:00` nem `:30`.
3. Nunca apagar as pastas do Drive, só os arquivos.
4. Para desligar um cron, comente a linha. Nunca `schedule: []`.
