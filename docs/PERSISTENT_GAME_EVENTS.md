# Envio persistente de eventos da Unity para a API

## Fluxo

1. O lobby autoriza uma sessão. Ao entrar na cena, o jogo guarda uma cópia do vínculo entre cena, mapa, `session_id` e endereço da API.
2. A tarefa gera um evento com `event_id` único. O diário comum continua recebendo a cópia local.
3. O serviço grava um pedido completo em `Application.persistentDataPath/LFAF/EventOutbox`. O pedido inclui o endereço e a sessão originais. A gravação usa temporário, flush e renomeação antes de disponibilizar o arquivo ao transporte.
4. Um objeto que sobrevive às trocas de cena envia o pedido para `POST /sessions/<session_id>/game-events`.
5. A API valida os identificadores, o mapa, a cena, a fase e o horário. A tabela existente `game_events` usa a restrição única `(session_id, event_id)`.
6. A primeira gravação retorna 201. Um reenvio idêntico retorna 200 com a mesma linha. Um mesmo ID com outro conteúdo retorna 409.
7. O jogo só apaga o arquivo pendente depois de receber 200/201 com ID de linha positivo, `session_id`, `event_id` e `event_type` correspondentes. O diário local não é apagado.

O transporte pode entregar várias vezes; a persistência do mesmo evento no banco ocorre uma vez. Não se promete que a rede entregue cada pedido uma única vez.

## Falhas e recuperação

- Rede indisponível, timeout, erro da API ou confirmação inesperada: o arquivo fica na fila.
- Reenvio com espera crescente, limitada a 60 segundos. Cada requisição tem timeout de 60 segundos, incluindo a possibilidade de partida a frio no Render.
- Reinício do jogo: os arquivos pendentes são lidos novamente, independentemente do participante atualmente selecionado.
- Falha depois do commit no Neon, antes de receber a confirmação: o mesmo pedido é reenviado e a API responde com a linha já existente.
- Falha depois da confirmação, antes de apagar o arquivo: o efeito é o mesmo, sem nova linha no banco.
- Um temporário completo é recuperado na inicialização. Um arquivo inconsistente é preservado e sinalizado; não é tratado como enviado.
- Uma falha de gravação em disco é sinalizada e mantém o evento em memória para nova tentativa. Não existe garantia de sobrevivência a desligamento enquanto o armazenamento estiver falhando.
- Um evento rejeitado não é descartado nem associado automaticamente a outra sessão. A fila continua pendente para diagnóstico; isso pode bloquear o encerramento até a causa ser corrigida.

Os arquivos são isolados por evento. A API e as análises devem usar os horários e o tempo decorrido para reconstruir a sequência; a ordem de chegada na rede não é uma medida de tempo da tarefa.

## Sessão correta

O pedido persistido contém uma cópia imutável do evento e do destino. Trocar a seleção no lobby não altera os eventos antigos. O vínculo da cena também evita que callbacks finais de uma cena antiga adotem a sessão recém-selecionada.

A API compara a sessão da URL com `data.session_id`, o mapa com o cadastro da sessão e a cena/fase com o protocolo atual. `Baseline Fisiologico` é aceito na fase baseline dos quatro mapas. A sessão do porão aceita `Sala TV - Porao Adaptativo` na preparação e `Porao Adaptativo` na exposição, mantendo o mesmo ID.

Ensaios diretos de cena, com ID digitado manualmente e sem autorização do lobby, continuam com registro local. Não são enviados automaticamente a uma sessão que pode pertencer a outra coleta. Os diários históricos produzidos antes desta integração não são importados automaticamente, pois não guardavam um destino de API autorizado.

## Encerramento

O coordenador da Unity espera a fila detalhada dessa sessão e os eventos de transição do porão antes de confirmar `unity_ready`. O aplicativo continua responsável por confirmar sua parte depois de enviar os últimos batimentos.

O jogo pode voltar ao lobby enquanto sincroniza, mas não considera a sessão concluída nem libera a próxima viagem antes da confirmação coordenada.

Para recuperação histórica, a API aceita um evento detalhado novo capturado durante uma sessão já encerrada, sem reabrir a coleta nem alterar `ended_at`. A validação tolera cinco segundos de diferença entre o relógio do headset e o servidor nas extremidades da sessão. Um evento fora desse intervalo é rejeitado e permanece na fila. Eventos já persistidos podem ser reenviados identicamente após o encerramento.

## Formato enviado

O envelope contém `event_id`, `event_type`, `occurred_at` e `data`. O objeto `data` é o evento do diário comum: versão, sessão, mapa, cena, fase, execução, tempo decorrido, objeto, comando e detalhes. `details_json` preserva o conteúdo específico como string, para ser interpretado conforme o tipo de evento. O nome do participante não precisa ser repetido: o banco o relaciona por `session_id`.

Não há tabela nova: os eventos usam `game_events`, com a sessão como chave estrangeira. Os registros fisiológicos, decisões, comandos e ACKs continuam nas tabelas próprias.

## Verificação

Testes de API: repetição idêntica, conflito de conteúdo, sessão incorreta, mapa/cena/fase incorretos, baseline, duas cenas do porão e entrega atrasada após encerramento.

Ensaio local de integração preparado em `Review/teste_fila_eventos_servidor.py` e `LFAF > Validação > Fila persistente de eventos (servidor local)`. Usa SQLite isolado e participantes sintéticos. Simula indisponibilidade, recuperação dos arquivos, troca de participante, erro depois do commit e confirmação com sessão incorreta. O relatório fica em `Review/fila_eventos_backend.json` e `Review/fila_eventos_unity.json`; o resultado termina em `.ok` ou `.erro`.

O teste reabre o armazenamento e reinicia o serviço de transporte no Editor. Não substitui o teste de encerrar o aplicativo e abrir novamente no Quest, nem a validação de rede e armazenamento físico do headset. Gerar uma nova build Android para usar o envio no Quest.

## Resultado verificado

O ensaio completo passou na Unity: um evento sintético A, um B e um evento atrasado de A foram encontrados exatamente uma vez cada, todos nas sessões corretas. Foram provocadas uma falha depois do commit e uma confirmação com sessão incorreta. A fila persistida foi reaberta, e um pedido já salvo no banco foi recolocado em disco depois do encerramento para verificar o reenvio idempotente. A sessão A permaneceu encerrada ao receber os eventos históricos.

Os 33 testes do conjunto atual da API passaram. Os relatórios JSON de integração e `Review/fila_eventos_unity.ok` registram o resultado. O servidor sintético executou somente em localhost, com SQLite; não foram usados batimentos reais nem participantes reais nesses testes.
