# Baseline por sessão integrado à cinta e à Unity

Cada abertura de sessão do protocolo cria uma tentativa pendente. Sessões
abertas anteriores são preparadas na inicialização da implantação; o histórico
encerrado não é reescrito. O mesmo session_id acompanha lobby, sala neutra,
exposição e fechamento. A referência nunca é herdada de outra sessão.

## Fluxo

App com cinta envia lotes reais para /sessions/{id}/heart-rate. O lobby recebe
baseline_required e baseline_status ao consultar a sessão autorizada. A cápsula
leva a Baseline Fisiologico quando a exposição ainda não foi autorizada. Na sala,
Iniciar abre uma tentativa no servidor; Interromper invalida a coleta;
Entrar no mapa confirma novamente a autorização no backend e carrega o destino
original. O encerramento entre app/Unity continua valendo e não ocorre na
passagem baseline > mapa nem sala TV > porão.

A sala é a mesma nas quatro sessões: ambiente, aquário e áudio consistentes,
com o número da etapa no painel. A TV e seu controle permanecem disponíveis
na familiarização; a coleta exige TV desligada. Repetir um ambiente neutro é
uma escolha para padronizar a implementação, não uma variação de desafio.

## Validade técnica da coleta

Configuração atual (snapshot salvo em cada tentativa): 90 s de janela,
30 amostras distintas no mínimo, BPM entre 30 e 220 e lacunas máximas de 10 s
na captura e na recepção. O intervalo inteiro é verificado, incluindo início
e final; a quantidade de amostras sozinha não basta. Há tolerância de chegada
do lote final igual à lacuna máxima. Capturas em UTC devem ser compatíveis
com a recepção; relógios incompatíveis não autorizam coleta/exposição.

Esses valores reaproveitam a duração de FC e faixa de BPM do projeto e
introduzem parâmetros operacionais explícitos; não constituem validação clínica
nem atestam repouso/ausência de ansiedade. O protocolo experimental precisa
fixar familiarização, postura, recuperação entre exposições e critérios de
qualidade. Esta entrega usa FC em BPM, sem calcular VFC ou validar RR/NN.

Variáveis do servidor: BASELINE_DURATION_SECONDS (90), BASELINE_MIN_SAMPLES (30)
e BASELINE_MAX_GAP_SECONDS (10). BASELINE_PROTOCOL_ENABLED é true por padrão.
Os fixtures de testes legados explicitamente desativam o protocolo novo para
continuar verificando compatibilidade; os testes novos usam o bloqueio real.
Não permita que o cliente escolha duração ou pule a validação.

## Persistência e endpoints

baseline_attempts conserva a tentativa, versão, janela, quantidade, referência,
resultado e motivo, além de marcas de recepção/captura e início da exposição.
baseline_samples vincula as medições efetivamente usadas à tentativa.
A migração 004_session_baseline.sql pode provisionar as tabelas novas;
create_all também as cria na implantação atual.

GET /sessions/{id}/baseline retorna estado, tentativa, janela, progresso,
sensor_recent e exposure_allowed. POST /sessions/{id}/baseline/start, /complete,
/interrupt e /exposure recebem attempt_id. Reenvios com a mesma tentativa são
idempotentes; tentativas antigas não comandam a atual. /exposure exige uma
referência válida e sinal recente; sessão em fechamento não aceita autorização.

Antes de exposição, todos os batimentos continuam registrados, mas não são
usados para decidir adaptação. Na autorização há uma fronteira de ID de amostra
e timestamp: preparação, baseline e espera não entram nas janelas dos agentes.
O cálculo legado das primeiras 30 amostras fica somente para registros sem o
protocolo novo. Sessões novas sempre usam a janela confirmada na sala.

## Teste real

Instale o APK atualizado. Habilite data/hora automáticas no celular e PC,
conecte a cinta e inicie a etapa 1. No lobby, selecione o participante e entre
na cápsula. Na sala neutra, desligue a TV, aguarde a acomodação prevista no
protocolo e selecione Iniciar. Permaneça sentado durante a janela. Se perder o
sinal ou interromper, repita; o mapa fica bloqueado. Quando a sala informar
Baseline validado, selecione Entrar no mapa. O ID deve ser o mesmo no painel,
no app, no executor e nos eventos. Repita nas quatro etapas.

O app mostra a fase recebida do backend, sem assumir a validação na tela.
Unity usa BaselineDoBackend automaticamente; FonteDoBaseline e o painel
LFAF/Baseline/Operador continuam disponíveis para a integração C# anterior.
Nenhuma referência manual precisa ser criada nas cenas. Para inspecionar
somente a sala sem sessão autorizada, o bloqueio sem fonte continua ativo.

Não feche os aplicativos enquanto houver envio pendente. A reconciliação das
filas após matar os processos ainda é uma limitação do fluxo existente.
A pista neutra tem calibração de FC; a adaptação de Puzzles continua pendente
e a política dos agentes não foi alterada nesta entrega.
