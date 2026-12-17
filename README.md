# Tiny Country Tales — FFmpeg Cloud Renderer

Motor de montagem audiovisual de código aberto, sem Shotstack ou Renderster.

## Funções
- Montar até 18 cenas (MP4), com duração fixa por cena, formato 9:16 ou 16:9.
- Preservar o áudio original de uma cena ou silenciá-lo.
- Inserir falas externas WAV em momentos específicos.
- Exportar MP4 H.264/AAC em 720×1280 ou 1280×720, sem adicionar marca-d'água.
- Validar URLs HTTPS públicas, duração, quantidade de cenas e volumes.

## Executar

Pré-requisitos: Python 3.11+, FFmpeg e FFprobe.

```bash
python -m unittest discover -s tests -v
python render.py sample.json episode.mp4
```

O arquivo `sample.json` contém URLs fictícias e serve apenas de exemplo.

## Integração n8n Cloud

**Status atual:** este repositório disponibiliza o motor de renderização, mas ainda não é um serviço hospedado. Um host com FFmpeg, memória e disco adequados deverá oferecer um endpoint autenticado para o n8n enviar trabalhos e receber o MP4 final. Não coloque segredos neste repositório.

O GitHub Actions deste repositório será usado exclusivamente para testar o software, **não para renderizar episódios recorrentes**, respeitando as regras de uso do GitHub.

Nenhuma cobrança, compra de créditos, publicação no YouTube ou geração por IA é executada por este código.

## Segurança e limitações

O motor recusa URLs HTTP e destinos privados, bloqueia redirecionamentos e limita tamanho de downloads. Uma hospedagem de produção deve também aplicar isolamento de rede, autenticação e limites de uso. A rotina atual não faz lip-sync nem remove marcas-d'água já presentes na fonte.

## Implantação experimental no Render

O arquivo `render.yaml` define um serviço web **Free** usando `Dockerfile` e cria automaticamente o segredo `TCT_API_KEY` dentro do Render. O servidor `api.py` disponibiliza:

- `GET /health`: verifica se o processo está funcionando.
- `POST /jobs`: envia o JSON do episódio, com os cabeçalhos `X-TCT-Key` e `Idempotency-Key`.
- `GET /jobs/{id}`: consulta o processamento; no status `completed`, devolve um link assinado em `output_url`.

O JSON deve seguir `sample.json`. Em `POST /jobs`, `clips` e `voiceovers` ficam diretamente na raiz do objeto, não em `background.slides` ou `audio.voiceovers`.

### Atenção: limitações do plano gratuito

A instância gratuita do Render tem memória e CPU limitadas, suspende serviços ociosos e usa disco temporário. Vídeos longos podem falhar ou perder o resultado após uma suspensão/reinicialização. O serviço bloqueia jobs simultâneos e não faz nova tentativa automática. Uma implantação grátis serve para **validar vídeos pequenos**, não garante produção contínua de 60 segundos ou mais.

Para conectar ao n8n, será necessário conhecer a URL efetiva do serviço implantado e criar no n8n uma credencial Header Auth `X-TCT-Key` com o valor secreto mostrado nas variáveis do Render. **Nunca publique esse segredo no GitHub nem nesta conversa.** O n8n precisa baixar o MP4 assim que ficar pronto e enviá-lo ao Drive.

O GitHub sozinho **não implanta** o serviço: o responsável pela conta precisa conectar/autorizar o provedor de hospedagem. A criação de uma conta de cobrança ou a migração para plano pago não é autorizada por este projeto.
