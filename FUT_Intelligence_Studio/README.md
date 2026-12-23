# FUT Intelligence Studio — protótipo local v0.1

Criado para Windows 11, 16 GB RAM, NVIDIA GTX/RTX. Projeto de código aberto para uso pessoal; você pode editar o código.

## Instalação (grátis, sem assinatura)

1. Instale **Python 3.11 ou 3.12**, marcando "Add Python to PATH" (https://www.python.org/downloads/).
2. Extraia o ZIP para uma pasta (não rode dentro do ZIP).
3. Execute **INSTALAR_WINDOWS.bat**. O instalador baixa dependências Python gratuitamente pela internet.
4. Execute **INICIAR_WINDOWS.bat**. No navegador, abra http://127.0.0.1:8501.
5. Os dados ficam no SQLite local em `data/studio.sqlite3`. Faça backup dessa pasta.

### Módulos

- **Analytics**: métricas reais por vídeo, CSV e formulário, filtros, visualizações e diagnóstico com limites explícitos. O CSV de modelo possui uma linha rotulada como EXEMPLO; ela não é inserida automaticamente.
- **Radar YouTube**: YouTube Data API v3 oficial; exige uma chave gratuita fornecida por você. Os resultados são ordenados por views/dia e comparados à mediana da mesma busca (não à média histórica dos canais). Não confirma que todos são Shorts.
- **Editor local**: remove pausas por áudio com FFmpeg, preserva vídeo+áudio e exporta MP4. Precisa do FFmpeg instalado no Windows e adicionado ao PATH. Funciona sem GPU e não consome créditos.
- **Legendas de IA (opcional)**: execute **INSTALAR_IA_OPCIONAL_WINDOWS.bat** e, no app, selecione CPU e modelo base. Baixa pesos gratuitos na primeira execução. NVIDIA CUDA é opcional e requer dependências compatíveis.
- **Hook Doctor**: regras transparentes; com Ollama instalado, pode produzir crítica textual local de roteiro.

### FFmpeg no Windows

No Windows 11 com `winget`, tente no PowerShell: `winget install --id Gyan.FFmpeg -e` e reabra o terminal. Se não funcionar, use https://ffmpeg.org/download.html e configure o PATH. Confira `ffmpeg -version` e `ffprobe -version`.

### API YouTube

1. Entre em https://console.cloud.google.com/ e crie um projeto.
2. Habilite YouTube Data API v3.
3. Gere uma API key na área Credentials; restrinja a chave à API e guarde com segurança.
4. Cole a chave na aba Radar. O aplicativo não grava a chave no SQLite.

API oficial usa cotas grátis e limites diários; a cota pode mudar. Não há cobrança de tokens de IA nesta aplicação.

### Ollama local (opcional)

1. Instale de https://ollama.com/download/windows
2. Abra um terminal: `ollama pull llama3.2:3b`
3. Deixe o serviço Ollama rodando e abra Hook Doctor no aplicativo.

### Limitações e segurança

- Rodar em `127.0.0.1` restringe o servidor à máquina. **Não publique** como serviço aberto; a aplicação não possui login.
- Não realiza coleta automatizada de Instagram/TikTok concorrentes; adicione seus dados via CSV.
- Não estima chances reais de viralização. Diagnósticos são hipóteses que precisam de testes e curva de retenção.
- Edição funciona por detecção de silêncios e não substitui um editor completo com timeline. Revise sempre o MP4 antes de publicar.
- Em filmes com música contínua, detecção de silêncio pode não encontrar pausas.
- API do Google só é contatada quando você usa o Radar; Ollama e Whisper podem baixar modelos na primeira instalação/execução.
- 16 GB RAM e GTX/RTX permitem usar a versão básica, mas velocidade de IA dependerá do modelo de GPU/VRAM.

### Projeto

`app.py` interface; `core.py` lógica testável; `tests/` testes; scripts BAT instalador/iniciador.
