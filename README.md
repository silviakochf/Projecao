Sistema para projeção de alunos utilizando como base os dados exportados do sistema EducarWeb

FUNCIONALIDADES PRINCIPAIS
Modulo de Progressão. Este módulo é utilizado para realizar a progressão dos alunos automaticamente integrado com uma IA para auxiliar no remanejamento dos alunos para escolas.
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

BAIRROS: para corrigir o bairro de uma escola que não foi reconhecida, edite OVERRIDES_BAIRRO em app/logic/bairros.py.
