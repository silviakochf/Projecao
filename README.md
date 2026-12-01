Sistema para projeção de alunos utilizando como base os dados exportados do sistema EducarWeb

FUNCIONALIDADES PRINCIPAIS

**Modulo de Progressão:** Este módulo é utilizado para realizar a progressão dos alunos automaticamente integrado com uma IA para auxiliar no remanejamento dos alunos para escolas.
Importação: realiza o parseamento do arquivo pdf (lista de vagas) exportados do EducarWeb.

   COMO A PROGRESSÃO DECIDE O DESTINO
   1. Vagas estaduais: em vez de cadastrar escola por escola, envie a planilha .xlsx no passo 2.
      Formatos aceitos: (a) lista de estudantes com as colunas "Unidade Escolar" e "Etapa" — o sistema conta
      quantos há em cada escola/etapa e usa a contagem como vagas; (b) tabela com escolas nas linhas e séries
      nas colunas. Nome, CPF e nascimento dos estudantes são ignorados e nada é salvo no servidor.
      (app/logic/parser_vagas_estaduais.py)
   2. Ordem de alocação (app/logic/progressao_engine.py):
      - Fase 1: escolas ESTADUAIS — mesmo bairro, bairro próximo, depois as mais distantes.
      - Fase 2: só as turmas que não couberam em nenhuma vaga estadual vão para escola MUNICIPAL,
        e só no mesmo bairro ou em bairro próximo. Municipal distante nunca é sugerida.
      - A turma inteira vai para a mesma escola (nunca é dividida).
   3. Troca manual: antes de baixar o Excel, cada turma tem um seletor "Trocar destino" com todas as escolas
      que oferecem a série (mostrando vagas livres e proximidade). Só a turma trocada muda; as outras ficam
      como estão. Escolher uma escola sem vaga suficiente é permitido, mas aparece o aviso "passa N da vaga".
      "Desfazer minhas trocas" volta para a sugestão automática. O Excel sai com as trocas (coluna Observação).

**Modulo de Projeção:** Este módulo organiza as SALAS dentro de cada unidade: calcula quantos alunos cabem em cada sala e sugere que série cada sala deve atender no ano seguinte para 
os alunos da própria unidade caberem.

   COMO A PROJEÇÃO DE SALAS FUNCIONA: 
   1. Quantos cabem em cada sala: O parser do PDF guarda também a sala, a metragem (m²) e os excedentes de cada turma. A capacidade física da sala é (m² - 2,5) / 1,3.
      As vagas de uma sala numa série são o MENOR valor entre essa capacidade e o teto da série: GT 0 = 15 · GT 1 a GT 3 = 20 · GT 4 e GT 5 = 25 · 1º ao 5º ano = 30 · 6º ao 9º ano = 35.
      A tabela da tela mostra, para cada sala, as vagas do relatório e quanto cabe pela metragem; em amarelo, as salas em que os dois números são diferentes.
   2. Demanda do ano seguinte: Em cada unidade, os alunos que estão numa série hoje sobem para a série seguinte na própria unidade (usa a ocupação do relatório). Compara-se
      esse número com as vagas da série para onde eles vão. A série de entrada da unidade (a primeira que ela oferece, ex.: 1º ano numa escola de 1º ao 5º) não recebe
      ninguém de dentro: ali entram alunos de fora (ex.: do GT 5).
   3. O que a projeção faz: Quando faltam vagas numa série, procura salas que sobram em outra série da MESMA unidade e troca a série dessa sala. Regras:
         - A série de entrada SEMPRE mantém as salas que tem hoje (escola com 2 turmas de 1º ano continua com 2 salas de 1º ano).
         - A demanda interna das outras séries é calculada primeiro e só usa salas que sobram nelas.
         - Só troca uma sala se, sem ela, a série de origem ainda comporta todos os alunos que sobem para ela.
         - Nunca zera uma série que a unidade já oferece.
   4. Filtro de unidades: No passo 3 dá para marcar só algumas unidades (ex.: apenas o CAIC). A tela e o Excel mostram somente elas. Sem nenhuma marcada, a análise considera todas.
   5. Resultado: alunos que não cabem na própria unidade (antes e depois), salas sugeridas (com o motivo e de onde a sala sai), balanço por unidade e série, e o que ainda não cabe.
      O Excel  traz as abas Resumo, Salas convertidas, Balanço por unidade, Ainda não cabem e Capacidade das salas.
   6. Ligação com a Progressão: O que a projeção calcula pode ser entregue à Progressão pelo campo opcional "conversoes".
      Nenhuma tela envia isso hoje; sem esse campo a Progressão funciona exatamente como antes.
   

  

BAIRROS: para corrigir o bairro de uma escola que não foi reconhecida, edite OVERRIDES_BAIRRO em app/logic/bairros.py. 
  

