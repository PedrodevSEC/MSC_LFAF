# Recuperar preparação interrompida sem concluir a sessão

POST /sessions agora responde HTTP 409, error_code=session_closing e collection_allowed=false quando existe encerramento pendente. O lobby já bloqueava esse estado. Os últimos lotes de batimentos continuam aceitos enquanto o app ainda não confirmou a drenagem, preservando o encerramento coordenado.

O comando administrativo abaixo NÃO é uma rota pública e usa a configuração de banco do ambiente:

python -m flask --app run recover-pre-exposure-session --session-id 3 --user-name inacio2 --section 1 --operation-id recovery-inacio2-session3-20261231 --reason "Repetir preparação interrompida"

Sem --apply faz apenas conferência. Acrescente --apply para executar após conferir os dados e fechar app/jogo. O encerramento antigo é copiado integralmente para o evento session_recovered_before_exposure; somente seu bloqueio ativo em session_closures é removido. Os registros de batimentos, lotes, eventos anteriores, tentativas e amostras de baseline permanecem. Uma nova tentativa pending é criada, mantendo o mesmo session_id e section. A tentativa anterior continua interrompida; ended_at permanece nulo. O novo baseline precisa de sinal recente e de uma janela válida antes da exposição.

O comando recusa identidade/etapa incompatível, sessão concluída, exposição já iniciada, tentativa não interrompida/pendente e ausência de encerramento. A mesma operation_id é idempotente. Não usar para limpar dados ou repetir uma exposição concluída.

Testes: test_session_recovery, test_closure, test_session_protocol, test_baseline_protocol e test_lobby (26 testes). Incluem preservação dos registros e bloqueio da sessão 2 após recuperar a sessão 1.
