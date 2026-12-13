# Registo de alterações

[English](CHANGELOG.md)

## Extensão 0.13.7 — 2026-12-13

Alterações acumuladas desde a 0.13.1 para Chrome e Edge. O servidor, o Android e o Desktop mantêm as versões anteriores.

### Automação e modelos
- O painel oferece os modos Económico (Haiku), Inteligente (Haiku com passagem para Sonnet) e Máxima qualidade (Sonnet com passagem para Opus) quando o servidor disponibiliza os modelos necessários. O modo Adaptativo escolhe Haiku para tarefas simples e Opus para as complexas. A escolha direta e o modelo predefinido mantêm-se.
- Nos modos híbridos, a complexidade, decisões contraditórias ou duas falhas podem ativar o segundo modelo. A lista de modelos fica em memória durante a tarefa.
- O Haiku recebe subtarefas, exemplos, contexto reduzido, ações relevantes e instruções de recuperação. Ao mudar para Sonnet ou Opus, a extensão volta a fornecer o contexto e as ferramentas normais.
- A extensão acompanha valores observados entre separadores, apresenta a seleção atual e verifica sequências numéricas reconhecidas com até 12 campos. O Haiku recebe orientação adicional quando aparece um campo numa página sem texto.

### Fiabilidade e desempenho
- Verificação de escritas e seleções, incluindo nova leitura dos campos acompanhados antes de comunicar sucesso. A extensão pode interromper sequências ambíguas, alterações revertidas e conclusões prematuras.
- Deteção de consultas repetidas, alternância entre ações e mudanças de separador sem progresso. As consultas voltam a estar disponíveis quando a página muda.
- Esperas adaptativas e canceláveis, verificação do carregamento e reutilização da lista de separadores. Os resultados por site ajudam a escolher estratégias durante a sessão.
- Execuções separadas por janela e recuperação de contexto durante 30 minutos com retoma manual para reduzir o risco de repetir ações.

### Interface e atualizações
- 23 temas, incluindo Vento e Vidro. A seleção fica guardada e sincroniza o painel e as definições. Interface em português europeu e inglês.
- Removida a permissão genérica de acesso a todos os esquemas. A extensão continua a pedir acesso a páginas HTTP e HTTPS.
- O atualizador verifica o servidor, caminhos, versão e identidade da extensão. Transfere até quatro ficheiros em paralelo, valida os ficheiros JSON antes de escrever e grava o manifesto no fim. Uma falha de escrita em disco ainda pode exigir reinstalação manual.

Para atualizar manualmente, extrai o ZIP na pasta da instalação existente e recarrega a extensão em Chrome ou Edge. Revê o destino antes de executar ações externas.

## 1.8.0 — 2026-12-10

Downloads: Android 1.59 · Desktop 0.3.5 (Windows/Linux) · Extensão 0.13.1 — [release v1.8.0](https://github.com/Canoruss/odysseus-kit/releases/tag/v1.8.0)

- **Android 1.59**: lógica da app (voz, avisos, agente, política de segurança e guarda de sessão) passou para Rust, mais rápida e estável.
- O **Desktop 0.3.5** e a **Extensão 0.13.1** voltam a vir neste release, para todos os downloads ficarem no mesmo sítio.
- Nova aba **Diário**: entradas cifradas, exportar/importar, apagar entrada e confirmação ao guardar.
- Nova aba **Organizar e-mail**: sugere arquivar newsletters e promoções, com filtros por categoria e pesquisa. Nunca apaga.
- As abas **Saúde** e **Escrita** passam a estar agrupadas.
- Página das **Finanças** renovada: navegação por mês, orçamentos, previsão, despesas fixas, progresso das dívidas, exportação CSV e recibos em PDF.
- **Faturas**: lista sem data, montantes "1.234,50", total dos próximos 30 dias, calendário (.ics) e próxima data das recorrentes. Pagar ou remover uma fatura apaga também a dívida.
- **Glicose**: cartão do esquema diabético editável, separadores Registar/Histórico/Análise, últimos 7 dias, episódios abaixo de 70, "repetir última dose", idade da leitura, registo pós-treino, correlações, sugestões de dieta e exportação CSV. Os dados de glicose são só do dono.
- **Ciclo**: relatório para imprimir e levar ao médico, padrão de sintomas antes do período, ICS em inglês e melhor contraste.
- **Foco**: arranque de 2 min, gráfico de 7 dias e sugestão de tarefa. As sessões que acabam com a página fechada contam.
- **Jogos grátis**: filtro "a terminar em breve" e aviso "já não está grátis" nos guardados. Depois de guardar, voltas ao mesmo filtro.
- **Compor**: formatos Telegram, X, Threads, Instagram, Reddit e Discord, rascunho guardado e ditado.
- **Caixa de ideias**: prioridades, editar título, pesquisa e "copiar lista".
- **Rotina/Estudo**: hábitos com sequências e mapa de 12 semanas, editar tarefa, pomodoro pelo relógio e "próximos passos".
- **Estado**: resumo no topo, verificação dos serviços com tempo de resposta, estado dos contentores e tempo ligado.
- **Sonhos**: leituras mais longas na língua do sonho e etiquetas lúcido/recorrente. **Horas de silêncio**: estado visível, e o início e o fim não podem ser iguais.
- Correções: uma instalação nova já não falha sem `debts.json` e os dados do hub ficam no `hub_dir` configurado. As sondas do Estado vêm da configuração, e há mais de 600 traduções novas para inglês.

## 1.7.1 — 2026-11-27
- Código do Android 1.58, Desktop 0.3.5 e Extensão 0.13.1 no repositório.
- Aba Estado: RAM/swap como usado/total e linha de CPU. Novo README com tabela de downloads e capturas.

## 1.7.0 — 2026-11-27
- Nova aba **Estado** em janela flutuante: uso dos modelos para todos; disco/RAM/contentores para o dono.

## 1.6.0 — 2026-11-24
- Nova aba **Otimizar média**: reduz vídeos e imagens e, opcionalmente, amplia com IA (Real-ESRGAN, CPU).

## Anteriores
- 1.5.0 (2026-11-24): extensão do browser, guia, pesquisa, horas de silêncio, jogos por loja.
- 1.1.0 (2026-11-15): Prompts, barra de uso, botões de escolha, lembretes para todos.
- 1.0.0 (2026-11-14): primeira versão pública.
