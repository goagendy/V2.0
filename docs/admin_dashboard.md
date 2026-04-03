# Admin Dashboard - GoAgendy

## Visao Geral
O modulo Admin Dashboard oferece controle operacional, visibilidade analitica e governanca sobre o uso da plataforma GoAgendy.

## Objetivos do Produto
- Centralizar o gerenciamento da plataforma em um unico painel administrativo.
- Fornecer dados confiaveis para tomada de decisao.
- Monitorar uso, engajamento e crescimento do sistema.
- Garantir seguranca e segregacao de permissoes.

## Usuarios e Perfis
- Perfil: Administrador
- Acesso exclusivo via email padrao: `goagendy@hotmail.com`
- Permissoes completas sobre dados, metricas e usuarios.

## Escopo Funcional (Fase Atual)
### Gestao de usuarios
- Listagem de usuarios ativos e inativos.
- Visualizacao de status e dados basicos.

### Monitoramento de uso
- Paginas mais acessadas.
- Sessoes ativas (janela de 5 minutos).
- Frequencia de acesso por usuario.
- Tempo medio de navegacao (por sessao).
- Paginas por sessao.
- Retencao de usuarios (7 e 30 dias).

### Relatorios
- Dados consolidados por periodo (dia, semana, mes).
- Tempo real com atualizacao automatica.

### Seguranca
- Acesso restrito por autenticacao e autorizacao.
- Logs de acesso administrativo.

## Requisitos Nao Funcionais
- Performance: dashboards devem carregar em ate 2 segundos.
- Escalabilidade: suportar crescimento continuo de usuarios.
- Seguranca: dados acessiveis apenas ao admin.
- Auditabilidade: registros de acoes administrativas.

## Fora de Escopo (Fase Atual)
- Acesso multi-admin.
- Customizacao de dashboards por usuario.
- Integracoes externas de BI.
- Exportacao (fase posterior).

## KPIs e Metricas (Disponiveis)
- Total de acessos (logins).
- DAU (usuarios ativos diarios).
- MAU (usuarios ativos mensais).
- Tempo medio de sessao.
- Paginas por sessao.
- Sessoes ativas (ultimos 5 minutos).
- Paginas mais acessadas.
- Frequencia de acesso por usuario.
- Retencao 7 dias e 30 dias.

## Historias de Usuario (Principais)
- US-01 Acesso Administrativo
- US-02 Visualizar Usuarios Ativos
- US-03 Monitorar Uso de Paginas
- US-04 Analisar Sessoes
- US-05 Analise por Periodo
