# Controle do YouTube pelo celular

O PC toca o vídeo (no telão, na caixa de som), e você escolhe e controla tudo pelo celular, de qualquer lugar do salão. Feito pensando no uso na igreja: ninguém precisa ficar na frente do computador.

- Busca no YouTube ou cola um link direto do celular
- Tocar, pausar, voltar e avançar 10 segundos, pular para qualquer ponto, volume e mudo
- Fila: o próximo vídeo começa sozinho quando o atual termina
- Salvar vídeos no PC (até 1080p, em MP4) com um toque no celular
- QR code na tela do PC para conectar o celular na hora
- Código de acesso: só quem escaneou o QR (ou sabe o código) consegue controlar, mesmo com todo mundo no mesmo Wi-Fi
- Não precisa de chave de API do YouTube. O `iniciar.bat` instala sozinho o que falta

## O que precisa

- Um PC com Windows ligado na mesma rede (Wi-Fi ou cabo) que o celular
- [Python 3](https://www.python.org/downloads/). Na instalação, marque **"Add python.exe to PATH"**
- Microsoft Edge (já vem no Windows) ou Google Chrome
- Internet no PC

## Como usar

1. Baixe o projeto (botão verde **Code → Download ZIP** no GitHub) e descompacte numa pasta, por exemplo `C:\ControleYouTube`.
2. Dê dois cliques em **`iniciar.bat`**.
   - Abre uma janela preta: é o servidor. **Deixe ela aberta** (pode minimizar).
   - Abre o player em tela cheia, já pronto para tocar com som.
   - Na primeira vez, o Windows pode perguntar sobre o firewall: clique em **Permitir**.
3. No celular, aponte a câmera para o **QR code** que aparece na tela do PC e abra o link.
4. Busque o vídeo e toque em **▶** para tocar agora ou em **+** para pôr na fila.

O celular fica conectado por 1 ano. Nas próximas vezes é só abrir o mesmo endereço (dica: adicione à tela inicial do celular).

Para fechar tudo: feche a janela do player e a janela preta do servidor.

## Salvar vídeos no PC

Toque em **⬇** num resultado da busca, ou em **"Salvar este vídeo no PC"** com um vídeo tocando. O progresso aparece no celular, em **Salvos no PC**.

- Os vídeos vão para a pasta **Vídeos\Controle YouTube** do usuário do PC. Para usar outra pasta, defina a variável de ambiente `PASTA_VIDEOS`.
- Qualidade de até 1080p, em MP4 (abre no PowerPoint, no Holyrics, no VLC etc.).
- Transmissões ao vivo não podem ser salvas.
- Usa o [yt-dlp](https://github.com/yt-dlp/yt-dlp), com o ffmpeg e o Deno instalados pelo pip. O `iniciar.bat` instala e atualiza os três a cada início, porque o YouTube muda com frequência e versões antigas param de funcionar. Na primeira vez isso demora um pouco.

Atenção: baixar vídeos vai contra os termos de uso do YouTube. Use para vídeos que vocês têm direito de usar, como os do próprio canal da igreja, os liberados pelo autor ou os de licença Creative Commons.

## Dicas para a igreja

**Iniciar junto com o Windows.** Aperte `Win + R`, digite `shell:startup` e dê Enter. Na pasta que abrir, crie um atalho para o `iniciar.bat`.

**Deixar o endereço sempre igual.** O QR aponta para o IP do PC na rede (ex.: `192.168.0.195`). Se o roteador trocar esse IP, o celular precisa escanear de novo. Para evitar, reserve um IP fixo para o PC no roteador (opção "Reserva de DHCP" ou "IP fixo").

**Não deixar o PC dormir.** Em Configurações → Sistema → Energia, coloque "Suspender" como **Nunca** enquanto estiver ligado na tomada.

**Sem anúncios.** Rode **`entrar-no-youtube.bat`** uma vez (com o player fechado) e entre numa conta com YouTube Premium. O player usa essa conta dali em diante.

**Trocar o código de acesso.** Feche o servidor, apague o arquivo `config.json` e abra de novo. Um novo código e um novo QR são criados, e quem estava conectado precisa escanear de novo.

**Controlar de fora da rede da igreja.** Instale o [Tailscale](https://tailscale.com/) no PC e no celular. O endereço do Tailscale aparece na tela do player junto com o da rede local.

## Limitações

- Alguns vídeos não tocam fora do site do YouTube porque o dono bloqueou (é comum em clipes de grandes gravadoras). O celular mostra um aviso e o player pula para o próximo da fila.
- Sem YouTube Premium, pode aparecer propaganda. Não dá para saber antes se um vídeo vai ter.
- A busca lê a página de resultados do YouTube. Se o YouTube mudar o site, ela pode parar de funcionar, mas colar o link continua funcionando.
- Se o player abrir no navegador padrão (sem Edge nem Chrome no PC), é preciso clicar uma vez na tela dele para liberar o som.

## Arquivos

| Arquivo | O que é |
|---|---|
| `iniciar.bat` | Liga o servidor e abre o player |
| `entrar-no-youtube.bat` | Abre o YouTube no navegador do player para entrar na conta |
| `server.py` | O servidor (só usa a biblioteca padrão do Python, menos para salvar vídeos) |
| `requirements.txt` | O que o botão "Salvar no PC" precisa (yt-dlp, ffmpeg, Deno) |
| `static/player.html` | A tela que toca os vídeos no PC |
| `static/controle.html` | A tela de controle do celular |

Criados ao usar, e que não vão para o GitHub: `config.json` (o código de acesso deste PC) e `perfil-player/` (o navegador do player, com o login do YouTube).

Porta padrão: `8765`. Para trocar, defina a variável de ambiente `PORT` antes de rodar.
