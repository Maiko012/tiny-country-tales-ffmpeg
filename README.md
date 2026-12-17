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
