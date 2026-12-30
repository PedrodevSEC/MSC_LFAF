# Comandos de exposição e registros por sessão

## Catálogo e estados iniciais

Os níveis do catálogo são índices técnicos, começando em zero. Não representam uma escala clínica validada.

| Mapa | Níveis (quantidade, escala, distância mínima em metros, velocidade em m/s) | Inicial |
| --- | --- | --- |
| Bancada, `spider_puzzles_01` | 0: (3, 1, 0, 0.075); 1: (4, 1, 0, 0.075); 2: (5, 1, 0, 0.075) | 1 |
| Labirinto, `spider_maze_01` | 0: (3, 0.85, 1.5, 0.06); 1: (5, 1, 1.2, 0.08); 2: (6, 1.15, 1, 0.10) | 1 |
| Porão, `spider_basement_01` | 0: (2, 1, 1, 0.08); 1: (3, 1, 1, 0.08); 2: (4, 1, 1, 0.08) | 1 |
| Quarto, `spider_night_room_01` | O backend solicita `reduce_intensity`. A Unity usa seus níveis de rota 2 → 1 → 0; aumento não está cadastrado. | 2 na configuração atual |

Na bancada, distância zero significa que o contrato não impõe afastamento mínimo; a proximidade é determinada pelas rotas existentes. Não significa contato obrigatório com o participante. Regiões permitidas, intervalo de passagem no puzzle e permissão de subir nas peças continuam sendo condições locais do Inspector. Um comando incompatível com essa versão é rejeitado, em vez de receber um ACK de sucesso silencioso.

A bancada muda somente a quantidade. O adaptador não altera a lógica dos desafios. O receptor usa o endereço e o `session_id` autorizados no lobby. Ao abrir a cena diretamente para ensaio local, não inicia uma conexão sem configuração.

No labirinto, a cena já declarava cinco aranhas iniciais; o padrão do script foi alinhado a esse valor. Os demais parâmetros iniciais já coincidiam com o catálogo. O porão inicia com três aranhas. A sala da TV continua sendo a preparação da mesma sessão do porão, com apresentação local própria.

`maintain` é uma decisão persistida no backend, sem novo comando de alteração e sem ACK obrigatório. Ao atingir o limite do catálogo, o backend mantém. A política fisiológica e os limiares não foram alterados nesta entrega.

## Diário local comum

`RegistroDaSessao` escreve eventos no formato JSONL:

`Application.persistentDataPath/LFAF/Sessions/session_<session_id>/<run_id>.jsonl`

Ensaios sem sessão identificada ficam em `Sessions/local`, sem inventar um ID de participante. Durante uma execução, o mesmo `run_id` acompanha a sessão entre baseline e exposição e entre sala da TV e porão. Reiniciar o aplicativo cria outro arquivo, na mesma pasta de sessão quando ela voltar a ser autorizada. Isso não restaura automaticamente o estado de exposição após reiniciar o aplicativo.

Cada linha contém:

- `schema_version`, `event_id` único e `timestamp_utc`;
- `session_id`, `run_id`, `map_id` e `scene_name`;
- `phase`: baseline, preparation ou exposure;
- `elapsed_seconds`: tempo desde o primeiro evento dessa sessão nesta execução;
- `event_type`, `object_id`, `command_id` e `details_json`.

`details_json` preserva o conteúdo específico do evento como uma string; o consumidor pode desserializá-la quando for JSON. Eventos de conexão podem usar esse campo para uma mensagem textual.

Fontes integradas ao diário: eventos existentes da bancada (incluindo encaixes e pincel), tarefas e estações concluídas do labirinto, eventos do quarto, eventos do porão, operações do baseline, recebimento/aplicação/rejeição de comandos e eventos da conexão SSE. Os arquivos específicos anteriores foram mantidos.

O tempo é contado desde o primeiro registro, não necessariamente desde o início clínico da tarefa; para essa medida, usar o evento de início da tarefa e seu evento final. No quarto, os dados específicos preservam também a rodada e o identificador da tentativa de baseline, quando disponível.

O diário comum é **local**. Esta alteração não implementa upload automático dos eventos detalhados nem uma fila de sincronização após reiniciar o jogo. Batimentos, baseline, decisões, comandos, ACKs, encerramento e as transições já integradas continuam usando os mecanismos atuais do backend. Não confundir um arquivo local gravado com um evento confirmado no Neon.

## Render e baseline

Na verificação, o último deploy de baseline estava marcado como Live. O log mostrou respostas de saúde 200 e encerramento normal do processo, sem traceback no trecho examinado. Após nova consulta, `/health` retornou 200, `database: connected` e o commit de baseline `ca52f9c`. O plano gratuito informa suspensão por inatividade. Isso é compatível com partida a frio, mas não prova a causa do 502 anterior. Nenhum plano foi alterado e não foi criado serviço de keep-alive.

O baseline por sessão continua habilitado por padrão: 90 segundos, mínimo de 30 amostras e lacuna máxima de 10 segundos. A exposição exige referência válida e sinal recente. As janelas de decisão excluem a preparação e a espera antes da exposição.

## Verificação e reprodução

- 25 testes existentes de baseline/protocolo/lobby/encerramento/cenas do porão passaram.
- Catálogo: comandos nos dois sentidos, limites e manutenção sem comando passaram.
- Novo teste HTTP da bancada: aumentar, reconectar duas vezes antes do ACK, reenviar o mesmo comando pendente, ACK, reduzir, ACK e manter, persistindo três decisões.
- Ensaio no Editor: bancada inicia com quatro aranhas, aplica 5 → 3 → 4, preserva tarefa e condição local, rejeita outro mapa e reconhece duplicidade. O arquivo de diário foi lido e conferido. Estados iniciais de labirinto e porão também conferidos.

Para repetir na Unity, fora do Play Mode, usar `LFAF > Validação > Comandos e registros dos mapas`. O ensaio abre cenas temporariamente, usa comandos locais e volta à cena anterior. Não usa dados de participantes nem o Render. Resultado: `Review/comandos_mapas.ok` ou `Review/comandos_mapas.erro`. Excluir/arquivar resultados anteriores antes de comparar uma nova execução.

Ainda depende de teste físico: cinta Bluetooth, aplicativo no celular, uso contínuo do Quest, alcance/interação, áudio e desempenho. O ensaio local não valida esses itens nem a eficácia clínica da adaptação.
