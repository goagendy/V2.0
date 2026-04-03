# Guia Visual Goagendy

## 1) Cores base
- `--azul-base`: `#02083f` (acao principal, titulos, foco).
- `--azul-escuro`: `#22243a` (header, areas de destaque).
- `--destaque`: `#e6b45a` (detalhes e icones de ênfase).
- Fundo claro principal: gradiente cinza claro (`#c9c9c9` a `#e0e0e0`).
- Texto primario: `#1f2433`.
- Texto secundario: `#4f5562` / `#525a68`.

## 2) Tipografia
- Fonte padrao: `"Segoe UI", Tahoma, Geneva, Verdana, sans-serif`.
- Titulos de secao: `22px` a `28px`.
- Texto base: `14px` a `16px`.
- Texto auxiliar: `12px` a `13px`.
- Line-height recomendado:
  - Texto comum: `1.45` a `1.5`.
  - Labels curtas: `1.2` a `1.35`.

## 3) Espacamento e forma
- Padding interno de cards/paineis: `20px` a `24px`.
- Gap entre blocos principais: `18px` a `30px`.
- Border-radius:
  - Cards/paineis: `14px` a `20px`.
  - Inputs/botoes pequenos: `8px` a `12px`.
  - Botoes pill principais: `24px+`.

## 4) Estados de interacao
- `hover`: movimento sutil (`translateY(-2px a -6px)`) e sombra moderada.
- `focus-visible`: sempre exibir contorno:
  - `outline: 2px solid #1e4dd8;`
  - `outline-offset: 2px;`
- `disabled`: reduzir contraste e bloquear pointer events quando aplicavel.

## 5) Componentes padrao
- Card:
  - Fundo claro (`#ffffffc9` ou `#ffffffd4`).
  - Borda fina azul com baixa opacidade.
  - Sombra suave.
- Input/select:
  - Fundo branco.
  - Borda cinza clara.
  - Foco com borda azul + outline visivel.
- Botao principal:
  - Fundo `#02083f`.
  - Texto branco.
  - Hover com leve elevacao.

## 6) Responsividade (obrigatorio)
- Breakpoints ativos:
  - `1024px` (reorganizar colunas grandes).
  - `768px` (stack principal em coluna).
  - `480px` (compactacao geral).
  - `360px` (micro-ajustes de padding, fonte, botoes fixos).
- Em `360px`:
  - Evitar 2 colunas em cards.
  - Preferir `grid-template-columns: 1fr`.
  - Reduzir paddings para `10px` a `16px`.

## 7) Camadas (z-index)
- Evitar valores extremos.
- Faixa recomendada:
  - overlays/menu: `50` a `200`.
  - modais: `1000+`.
  - widgets fixos: ate `9000`.
- Nao usar `2147483647`.

## 8) Checklist rapido para nova tela
1. Usa as cores e fonte padrao?
2. Tem `focus-visible` em botoes/links/inputs?
3. Contraste de texto secundario esta legivel?
4. Funciona em `360px` sem sobreposicao?
5. Hover e sombras estao sutis (sem excesso)?
6. Z-index nao estoura acima do necessario?
