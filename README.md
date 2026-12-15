# Controle do YouTube pelo celular

O PC toca o vídeo (no telão, na caixa de som), e você escolhe e controla tudo pelo celular, de qualquer lugar do salão. Feito pensando no uso na igreja: ninguém precisa ficar na frente do computador.

- Busca no YouTube ou cola um link direto do celular
- Tocar, pausar, voltar e avançar 10 segundos, pular para qualquer ponto, volume e mudo
- Fila: o próximo vídeo começa sozinho quando o atual termina
- QR code na tela do PC para conectar o celular na hora
- Código de acesso: só quem escaneou o QR (ou sabe o código) consegue controlar, mesmo com todo mundo no mesmo Wi-Fi
- Não precisa instalar nada além do Python, e não precisa de chave de API do YouTube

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
| `server.py` | O servidor (só usa a biblioteca padrão do Python) |
| `static/player.html` | A tela que toca os vídeos no PC |
| `static/controle.html` | A tela de controle do celular |

Criados ao usar, e que não vão para o GitHub: `config.json` (o código de acesso deste PC) e `perfil-player/` (o navegador do player, com o login do YouTube).

Porta padrão: `8765`. Para trocar, defina a variável de ambiente `PORT` antes de rodar.
