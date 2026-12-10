# Registo de alterações

[English](CHANGELOG.md)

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
