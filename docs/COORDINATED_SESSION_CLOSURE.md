# Encerramento coordenado das quatro sessões

O app inicia com nome + section de 1 a 4. O backend define o mapa. O lobby
consulta a sessão ativa e recebe o ID interno, que é preservado entre sala
TV e porão. Cada nova etapa recebe outro ID.

O celular pode cadastrar um usuário com POST /participants {name, age}.
Esta primeira versão cadastra Aracnofobia; não muda o registro de um nome existente.

## Fechamento

GET /sessions/{id}/closure retorna closing, app_ready, unity_ready, finished.
POST na mesma rota recebe source (app ou unity) e ready (booleano).
Qualquer ponta solicita a parada. O app interrompe novas amostras, aguarda o
POST em andamento, envia o buffer final e confirma app_ready. A Unity retorna
ao lobby, aguarda a fila de eventos das cenas, grava exposure_ended e confirma
unity_ready. O banco só preenche ended_at quando ambas estão prontas.
O lobby esconde o mapa em encerramento; a próxima etapa permanece bloqueada.
Repetir as confirmações não muda os horários nem duplica dados.

POST /sessions/{id}/heart-rate aceita batch_id opcional. No app atualizado,
cada lote conserva seu ID nas tentativas. Uma repetição exata retorna 200;
primeira gravação retorna 201; usar o mesmo ID com outro conteúdo retorna 409.
Uma repetição já gravada é reconhecida inclusive após fechar a sessão.
Novos lotes são rejeitados após app_ready. O legado /finish é bloqueado
quando há fechamento coordenado aguardando uma das confirmações.

Persistência: session_closures e measurement_batches. Na implantação atual,
create_all cria essas tabelas novas. Para provisionamento separado, há
 database/migrations/003_session_closure.sql. Nenhuma linha de participante,
medição ou mapa existente é removida ou reescrita.

## Teste de um usuário novo

1. Instale o APK atualizado de hr_monitor, usando a API HTTPS do Render.
2. Informe nome, use Cadastrar usuário e preencha a idade. A sessão começa em 1.
3. Conecte a cinta, confirme BPM e toque Iniciar.
4. No lobby da Unity, selecione o mesmo participante e entre no único mapa.
5. Ao terminar o ensaio, segure B por 1 segundo para voltar ao lobby (Esc no
Editor). Os botões de saída já existentes também acionam o fechamento pela
mudança de cena. Alternativamente, Parar no app solicita retorno da Unity.
6. Aguarde a confirmação de encerramento nas duas pontas. O app preenche a
etapa seguinte; toque Iniciar quando estiver pronto. O Bluetooth pode continuar
conectado entre etapas. Não é necessário copiar nenhum session_id.
7. Repita Puzzles, Labirinto, Quarto à Noite e Porão. Na etapa 4 a passagem
sala TV > porão é interna e não encerra a coleta. Finalize retornando ao lobby.

Encerrar é uma ação explícita do operador/usuário; concluir um puzzle sozinho
não inicia a próxima coleta. Interromper pelo botão de parada encerra a etapa
no protocolo atual, mesmo sem completar todas as tarefas do mapa.

## Limites da entrega

Mantenha o celular com o app aberto e a Unity executando enquanto confirma o
fechamento. A fila do app e a intenção de envio da Unity sobrevivem a falhas
HTTP durante a execução, mas sua recuperação após matar os aplicativos ainda
não foi implementada. O estado das confirmações já recebidas fica no banco.
Esta entrega não acrescenta adaptação à Bancada de Puzzles nem altera os
critérios científicos dos agentes; a autorização/medição funciona nos quatro
mapas e os perfis de adaptação continuam os que já existiam.

Os testes usam banco isolado e batimentos sintéticos. A verificação com cinta
física, Bluetooth do celular e ergonomia do Quest depende do aparelho.
