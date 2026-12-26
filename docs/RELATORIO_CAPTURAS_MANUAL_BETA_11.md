# Relatório — capturas dos módulos no Manual do Usuário

**Data:** 26/12/2026  
**Versão documentada:** SmartFile 0.9.0-beta.11  
**Branch de origem:** `feat/smartfile-studio`

## Escopo

O Manual do Usuário foi atualizado com uma visão visual dos quatro módulos que
aparecem na navegação principal da aplicação: Documentos, Converter, Captura e
PDF, e Solicitações e Entregas. Cada imagem foi capturada da janela principal
montada com os widgets Qt atuais, no tema claro, usando conteúdo demonstrativo.

| Módulo | Arquivo | Conteúdo visível |
|---|---|---|
| Documentos | [documents.png](images/modulos/documents.png) | Pastas lógicas, documentos, busca e painel de detalhes |
| Converter | [converter.png](images/modulos/converter.png) | Arquivo de entrada e formato/arquivo de saída demonstrativos |
| Captura e PDF | [capture_pdf.png](images/modulos/capture_pdf.png) | Página demonstrativa no workspace, miniatura, preview e comandos |
| Solicitações e Entregas | [deliveries.png](images/modulos/deliveries.png) | Entrada e solicitação demonstrativa |

Os registros são fictícios e não correspondem a contas ou documentos reais. A
folha do screenshot de Captura e PDF foi desenhada para demonstração; nenhuma
imagem ou documento de usuário foi reutilizado. As capturas preservam a janela
de aplicação e não são montagens gráficas.

## Arquivos atualizados

- [Manual_Usuario.md](Manual_Usuario.md): mapa visual e capturas junto às seções de cada módulo.
- [assets/screenshots/README.md](../assets/screenshots/README.md): índice de capturas atuais e comando para recriá-las.
- [scripts/capture_manual_modules.py](../scripts/capture_manual_modules.py): rotina reproduzível de captura de widgets Qt com dados fictícios.

## Regeneração

Com o ambiente virtual do projeto preparado:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/capture_manual_modules.py
```

O script grava os quatro PNGs em `docs/images/modulos/`.
