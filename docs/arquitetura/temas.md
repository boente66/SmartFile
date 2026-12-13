# Temas e tokens visuais

O `ThemeManager` mantém a preferência pessoal de tema e cor de destaque e reaplica a folha global do Qt sem reiniciar a aplicação. A paleta semântica fica em `app/ui/theme_manager.py`, em `ThemeManager.TOKENS` e `ThemeManager.tokens_for()`.

## Tokens

| Token | Uso |
| --- | --- |
| `window` | Fundo de janelas e diálogos |
| `surface` | Cartões e superfícies principais |
| `surface_alt` | Superfícies secundárias e linhas alternadas |
| `input` | Campos de edição e seleção |
| `text` / `muted` | Texto principal e texto auxiliar |
| `border` | Bordas de controles e painéis |
| `hover` | Fundo de controles sob o ponteiro |
| `selection` / `selection_text` | Seleções e navegação por abas |
| `accent` | Ações e estados ativos; varia independentemente do tema |

`_semantic_stylesheet()` aplica esses papéis aos controles Qt comuns. Novos widgets podem marcar superfícies com `themeRole="window"`, `"surface"` ou `"surfaceAlt"`, e rótulos auxiliares com `themeRole="muted"`.

## Migração de estilos antigos

A folha `assets/style.qss` ainda possui cores fixas e seletores específicos por tela. O adaptador `_transform()` mantém esses componentes legíveis durante a migração. Para novos componentes, usar tokens e papéis semânticos; ao alterar componentes existentes, migrar seus estilos e remover as regras específicas antigas depois de verificar os temas Claro e Escuro.

A tela Aparência oferece prévias independentes dos temas Automático, Claro e Escuro. Cada cartão mostra uma superfície, texto e ação com a paleta correspondente; selecioná-lo aplica a preferência à conta imediatamente.
