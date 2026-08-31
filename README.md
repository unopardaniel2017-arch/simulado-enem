# Gerador de Simulados ENEM

App completo (backend + site) que usa o banco `enem.db` (2749 questões auditadas,
2009–2023, com imagens) para montar simulados: você escolhe quantidade de questões
por área, intervalo de anos e número de versões (cores, como nos cadernos reais
do ENEM). Cada simulado pode ser:

- **Respondido online**, com correção automática, gauge de nota e desempenho por área; ou
- **Baixado em PDF**, em duas colunas no estilo do caderno oficial do ENEM; ou
- **Baixado em Word (.docx)**, editável, também em duas colunas — pra ajustar
  questões, adicionar o logo do colégio, etc. antes de imprimir.

Tanto o caderno de questões quanto o gabarito saem em PDF e em Word.

## Como rodar (localmente, no seu computador)

Pré-requisitos: Python 3.9+ instalado.

```bash
# 1. entrar na pasta
cd enem-app

# 2. instalar dependências
pip install -r requirements.txt

# 3. rodar o servidor
python app.py
```

Depois abra **http://localhost:5000** no navegador.

## Estrutura

```
enem-app/
├── app.py            # backend Flask (API + geração de PDF/Word)
├── enem.db           # banco SQLite com as questões
├── images/           # imagens das questões/alternativas
├── static/
│   ├── index.html    # página única do site
│   ├── style.css
│   └── app.js
├── generated/         # simulados gerados ficam salvos aqui (criado automaticamente)
└── requirements.txt
```

## Como usar

1. Na tela inicial, defina o título, o intervalo de anos e quantas questões
   de cada área você quer (Linguagens, Matemática, Ciências Humanas, Ciências
   da Natureza) — cada área tem uma cor própria, igual às provas oficiais.
2. Escolha quantas **versões/cores** diferentes você precisa (Amarela, Azul,
   Rosa, Cinza...). Cada versão embaralha a ordem das questões, como nas provas
   reais, pra dificultar cola. Se marcar "embaralhar alternativas", as opções
   A–E também trocam de posição por versão.
3. Clique em **Gerar simulado**.
4. Na tela seguinte, para cada versão você pode:
   - **Responder online** — abre o simulado no navegador com correção automática,
     progresso em tempo real e nota final com desempenho por área.
   - **Caderno · PDF / Word** — todas as questões com imagens, em duas colunas,
     pronto pra imprimir ou editar antes de imprimir.
   - **Gabarito · PDF / Word** — tabela com a resposta certa de cada questão.

## Qualidade dos dados

Os dados passaram por uma auditoria automática antes de entrar no banco:

- Imagens que apareciam no meio de uma frase (um valor, uma fórmula, um pequeno
  gráfico) são posicionadas exatamente onde apareciam na prova original, em vez
  de serem removidas.
- Resquícios de HTML e marcação Markdown (`**negrito**`, `_itálico_`) vindos da
  fonte original são convertidos em formatação de verdade — nada de asteriscos
  ou tags soltas no meio do texto.
- 8 questões (de 2757) vieram estruturalmente incompletas na fonte pública
  (alternativas faltando) e foram excluídas do banco ativo — restam 2749
  questões 100% verificadas (gabarito, alternativas e imagens conferidos).

## Próximos passos possíveis (quando quiser evoluir)

- Hospedar o app num serviço como Render, Railway ou PythonAnywhere pra ficar
  acessível por um link (como o site que você tinha no Manus).
- Adicionar login de professor/aluno e histórico de simulados feitos.
- Personalizar a capa do PDF/Word com o layout oficial do colégio (a mesma
  referência de logo/cabeçalho que você já usa nos simulados impressos).
- Gerar cartão-resposta em folha separada (formato ENEM) além do gabarito em tabela.

## Sobre os dados

As questões foram extraídas do acervo público
[yunger7/enem-api](https://github.com/yunger7/enem-api) (ENEM 2009–2023), cuja
fonte é o material oficial do INEP — de domínio público conforme o Art. 8º da
Lei de Direitos Autorais (Lei nº 9.610/1998). Todas as imagens de enunciado e
de alternativas foram copiadas localmente — nada depende de link externo,
então nenhuma imagem quebra.
