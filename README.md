# Little Fear Adaptive Framework — Backend

Backend e infraestrutura de dados do **Little Fear Adaptive Framework (LFAF)**, projeto de mestrado voltado ao desenvolvimento de uma arquitetura adaptativa para experiências de exposição em realidade virtual, utilizando dados fisiológicos do usuário.

> **Status:** Em desenvolvimento — versão inicial da infraestrutura

---

## Sobre o projeto

O **Little Fear Adaptive Framework (LFAF)** tem como objetivo investigar uma arquitetura capaz de utilizar informações fisiológicas e comportamentais do usuário para apoiar a adaptação dinâmica de ambientes de realidade virtual durante experiências de exposição.

Nesta etapa do projeto, o foco está na construção da infraestrutura responsável por:

* receber dados fisiológicos provenientes do aplicativo de monitoramento;
* gerenciar sessões experimentais;
* armazenar as medições de frequência cardíaca;
* disponibilizar uma API para comunicação com aplicações externas;
* preparar a infraestrutura para o processamento dos dados por agentes;
* fornecer uma base para futuras integrações com o ambiente de realidade virtual.

A arquitetura está sendo desenvolvida de forma modular para permitir a evolução gradual do sistema.

---

# Arquitetura

A arquitetura inicial do LFAF é composta por diferentes componentes, desenvolvidos separadamente:

```text
┌───────────────────────┐
│   Heart Rate Sensor   │
│        HS500          │
└───────────┬───────────┘
            │
            │ Bluetooth
            ▼
┌───────────────────────┐
│    Flutter App        │
│  Heart Rate Monitor   │
└───────────┬───────────┘
            │
            │ HTTP
            ▼
┌───────────────────────┐
│      Flask API        │
│       LFAF            │
└───────┬─────────┬─────┘
        │         │
        │         │
        ▼         ▼
┌────────────┐ ┌────────────┐
│ PostgreSQL │ │   Redis    │
│            │ │            │
│ Dados      │ │ Mensagens  │
│ persistidos│ │ / agentes  │
└────────────┘ └─────┬──────┘
                     │
                     ▼
              ┌──────────────┐
              │ Multi-Agent  │
              │    System    │
              └──────┬───────┘
                     │
                     ▼
              ┌──────────────┐
              │     Unity    │
              │   VR / Map   │
              └──────────────┘
```

### Estado atual

Nesta primeira etapa, o fluxo implementado é:

```text
Flutter
   │
   │ HTTP
   ▼
Flask
   │
   ▼
PostgreSQL
```

A API pode executar os agentes na própria requisição ou distribuir as etapas por Redis Streams. O modo Redis exige os consumidores descritos em Comunicação em tempo real.

---

# Tecnologias

## Backend

* **Python**
* **Flask**
* **Flask-SQLAlchemy**
* **psycopg**

## Banco de dados

* **PostgreSQL 16**
* **pgAdmin**

## Infraestrutura

* **Docker**
* **Docker Compose**
* **Redis 7**

## Cliente

O aplicativo de monitoramento cardíaco é desenvolvido separadamente em:

* **Flutter**
* **Bluetooth Low Energy (BLE)**
* Sensor cardíaco **HS500**

O aplicativo Flutter **não faz parte deste repositório**.

---

# Estrutura do projeto

```text
backend/
│
├── app/
│   ├── __init__.py
│   └── extensions.py
│
├── agents/
│
├── config/
│   └── config.py
│
├── gateway/
│
├── models/
│   ├── __init__.py
│   ├── user.py
│   ├── phobia.py
│   ├── session.py
│   └── heart_rate.py
│
├── routes/
│   ├── __init__.py
│   ├── health.py
│   ├── sessions.py
│   └── heart_rates.py
│
├── services/
│   ├── __init__.py
│   ├── session_service.py
│   └── heart_rate_service.py
│
├── .env
├── requirements.txt
└── run.py
```

---

# Modelo de dados

A primeira versão do banco possui quatro entidades principais:

```text
Phobia
   │
   │ 1:N
   ▼
User
   │
   │ 1:N
   ▼
Session
   │
   │ 1:N
   ▼
HeartRate
```

## `phobias`

Armazena as fobias consideradas pelo sistema.

| Campo  | Tipo    | Descrição     |
| ------ | ------- | ------------- |
| `id`   | Integer | Identificador |
| `name` | String  | Nome da fobia |

Exemplos:

```text
1 → Aracnofobia
2 → Acrofobia
```

---

## `users`

Representa os participantes do experimento.

Cada registro de usuário está associado a uma fobia específica.

| Campo       | Tipo    | Descrição            |
| ----------- | ------- | -------------------- |
| `id`        | Integer | Identificador        |
| `name`      | String  | Nome do participante |
| `age`       | Integer | Idade                |
| `phobia_id` | Integer | Fobia associada      |

A decisão de associar a fobia ao usuário foi tomada considerando o desenho experimental atual: caso o mesmo participante participe de experimentos relacionados a outra fobia, será utilizado outro registro de participante.

---

## `sessions`

Representa uma execução/teste do ambiente de realidade virtual.

> **Uma sessão corresponde a uma execução de um mapa por um participante.**

| Campo        | Tipo     | Descrição        |
| ------------ | -------- | ---------------- |
| `id`         | Integer  | Identificador    |
| `user_id`    | Integer  | Participante     |
| `map_name`   | String   | Mapa executado   |
| `started_at` | DateTime | Início da sessão |
| `ended_at`   | DateTime | Fim da sessão    |

Exemplo:

```text
Session #3
├── User: 1
├── Phobia: Aracnofobia
├── Map: spider_room_01
├── Started: 14:30:00
└── Ended: 14:42:37
```

---

## `heart_rates`

Armazena as medições fisiológicas coletadas durante uma sessão.

| Campo        | Tipo     | Descrição           |
| ------------ | -------- | ------------------- |
| `id`         | Integer  | Identificador       |
| `session_id` | Integer  | Sessão associada    |
| `bpm`        | Float    | Frequência cardíaca |
| `timestamp`  | DateTime | Momento da medição  |

Cada medição é armazenada individualmente:

```text
Session 3

14:30:01 → 82 BPM
14:30:02 → 83 BPM
14:30:03 → 84 BPM
14:30:04 → 86 BPM
14:30:05 → 89 BPM
```

Isso permite reconstruir posteriormente toda a evolução fisiológica do participante durante uma sessão.

---

# Comunicação com o aplicativo

O aplicativo Flutter recebe continuamente as medições do sensor cardíaco.

Para reduzir a quantidade de requisições HTTP, as medições são agrupadas em pequenos lotes.

Inicialmente, será utilizado um **buffer de 5 medições**:

```text
HS500
 │
 ├── 82 BPM
 ├── 83 BPM
 ├── 84 BPM
 ├── 86 BPM
 └── 89 BPM
        │
        ▼
   Buffer = 5
        │
        ▼
     Flask API
```

O servidor recebe o lote, mas persiste cada medição individualmente no PostgreSQL.

### Exemplo de requisição

```http
POST /sessions/15/heart-rate
```

```json
{
  "measurements": [
    {
      "bpm": 82,
      "timestamp": "2026-08-11T16:00:01"
    },
    {
      "bpm": 83,
      "timestamp": "2026-08-11T16:00:02"
    },
    {
      "bpm": 84,
      "timestamp": "2026-08-11T16:00:03"
    },
    {
      "bpm": 86,
      "timestamp": "2026-08-11T16:00:04"
    },
    {
      "bpm": 89,
      "timestamp": "2026-08-11T16:00:05"
    }
  ]
}
```

Resposta:

```json
{
  "status": "ok",
  "session_id": 3,
  "received": 5
}
```

---

# API

## Health Check

Verifica o funcionamento da API e a conexão com o banco.

```http
GET /health
```

Resposta:

```json
{
  "status": "ok",
  "project": "LFAF",
  "version": "0.4",
  "database": "connected"
}
```

---

## Autorizar a coleta de uma das quatro sessões

O aplicativo envia o nome cadastrado e o número da sessão do participante.
Use `section` como inteiro entre 1 e 4. O servidor escolhe o mapa.

```http
POST /sessions
```

```json
{"user_name":"Pedro","section":2}
```

A resposta autorizada retorna HTTP 201 ao criar ou HTTP 200 ao retomar a
mesma etapa aberta. Inclui `collection_allowed: true`, `section`,
`session_id` e `map_id`. Por exemplo, a segunda sessão de Pedro pode
corresponder ao `session_id` interno 15. Maria também tem sua própria
sessão número 2, com outro identificador interno.

Depois da autorização, o app envia os batimentos para
`POST /sessions/{session_id}/heart-rate`. A Unity usa o mesmo ID interno
para SSE e ACK. O `map_id` devolvido corresponde à configuração do servidor.
O cliente deve aguardar a autorização antes de iniciar a coleta.

A tabela `maps` no PostgreSQL define a ordem do protocolo:

| session_number | name | map_key |
|---|---|---|
| 1 | Bancada de Puzzles | `spider_puzzles_01` |
| 2 | Labirinto | `spider_maze_01` |
| 3 | Quarto à Noite | `spider_night_room_01` |
| 4 | Porão | `spider_basement_01` |

`GET /maps` devolve a ordem cadastrada e indica se há perfil de adaptação
disponível. O backend consulta a tabela ao autorizar ou retomar a coleta.
`SESSION_MAP_ORDER` deixa de controlar a ordem. A configuração Python
`config/session_protocol.py` serve para preencher bancos novos.

Ao abrir a sessão, `sessions.map_id` referencia `maps.id`. Os campos
`section` e `map_name` preservam a etapa e o identificador usado na execução.
A resposta da API mantém `map_id` como string para a Unity e inclui
`map_record_id` como identificador relacional. A tabela precisa ter as
posições 1, 2, 3 e 4. Mapas históricos podem ter `session_number` nulo.
Históricos incompatíveis com a ordem do estudo são recusados para nova
coleta e continuam disponíveis para análise.

Para atualizar um banco existente, execute primeiro
`database/migrations/001_maps.sql` no banco conectado à API. A migração
cria o cadastro, vincula sessões antigas pelo `map_name`, adiciona a chave
estrangeira e verifica os vínculos em uma transação. O nome do mapa antigo
é preservado, inclusive quando ele não faz parte do protocolo atual.
A coluna relacional aceita nulos para permitir a transição enquanto a
versão anterior ainda está atendendo. A versão nova preenche o vínculo ao
criar sessões. Depois do deploy, a consulta final da migração permite
conferir se todas as sessões têm vínculo.

A Bancada de Puzzles está registrada para coleta e progressão. Seu controle
de exposição ainda é local na Unity. Até que receba um executor remoto,
o backend mantém a intensidade quando não há perfil executável desse mapa.

Para começar a etapa 2, a etapa 1 precisa estar concluída. A mesma regra
vale até a etapa 4. Uma etapa aberta pode ser retomada sem criar outra linha
no banco. Uma etapa concluída responde HTTP 409 com
`collection_allowed: false`. Em conflito de ordem, `expected_section`
indica a etapa que pode ser aberta ou retomada. Nome desconhecido retorna
404; nome ambíguo, histórico incompatível ou etapa fora de ordem retornam
409; número inválido ou tentativa de escolher `map_id` pelo app retorna 400.

Ao encerrar a execução, registre a conclusão com
`POST /sessions/{session_id}/finish`. O backend usa essa conclusão para
autorizar o próximo número; receber o ACK de uma adaptação não conclui
a sessão. Sessões encerradas ou fora do protocolo também não recebem
novos batimentos. A validação considera as etapas de cada participante.
Históricos antigos com lacunas, duplicatas, sobreposição ou mapas divergentes
precisam ser revisados antes de continuar. Eles são preservados.
Esta autorização valida a etapa experimental; identificação apenas por
nome não é um mecanismo de autenticação.

---

## Consultar sessão

```http
GET /sessions/{session_id}
```

---

## Encerrar sessão

```http
POST /sessions/{session_id}/finish
```

Ao finalizar uma sessão, o campo `ended_at` é preenchido e novas medições não devem ser aceitas para aquela sessão.

---

# Execução local

## Pré-requisitos

É necessário possuir:

* Python 3.12+
* Docker
* Docker Compose
* PostgreSQL/pgAdmin opcionalmente para administração
* Git

---

## 1. Clonar o projeto

```bash
git clone <repository-url>
cd MSC_LFAF
```

---

## 2. Criar ambiente virtual

Dentro do backend:

```bash
cd backend
python3 -m venv venv
```

Ativar:

```bash
source venv/bin/activate
```

---

## 3. Instalar dependências

```bash
pip install -r requirements.txt
```

---

## 4. Configurar variáveis de ambiente

Criar `backend/.env`:

```env
FLASK_ENV=development
FLASK_DEBUG=true

HOST=0.0.0.0
PORT=5000

DATABASE_URL=postgresql+psycopg://lfaf_user:password@localhost:5432/lfaf
```

> **Não versionar o arquivo `.env`.**

---

# Banco de dados

O PostgreSQL é executado através do Docker.

Exemplo de configuração:

```text
PostgreSQL 16
    │
    └── Port: 5432

Redis 7
    │
    └── Port: 6379
```

Para iniciar os containers:

```bash
docker compose up -d
```

Verificar:

```bash
docker ps
```

Para parar:

```bash
docker compose down
```

---

# Executar o backend

Na pasta `backend`, com o ambiente virtual ativado:

```bash
gunicorn -c gunicorn.conf.py run:app
```

O Gunicorn usa um worker com oito threads por padrão. `HOST`, `PORT` e
`API_THREADS` podem ser definidos no `backend/.env`. Use `python run.py`
para depuração local com o servidor de desenvolvimento do Flask.

O servidor estará disponível em:

```text
http://localhost:5000
```

Teste:

```bash
curl http://localhost:5000/health
```

---

# Fluxo experimental

O fluxo previsto para uma sessão experimental é:

```text
1. Participante selecionado
        │
        ▼
2. Início da sessão
        │
        ▼
3. Aplicativo conecta ao HS500
        │
        ▼
4. Participante inicia o mapa
        │
        ▼
5. Coleta contínua de HR
        │
        ▼
6. Buffer de 5 medições
        │
        ▼
7. Envio para Flask
        │
        ├───────────────┐
        ▼               ▼
   PostgreSQL       Processamento
        │             futuro
        │
        ▼
8. Continuação da sessão
        │
        ▼
9. Finalização do mapa
        │
        ▼
10. Encerramento da sessão
```

---

# Evolução planejada

A infraestrutura atual representa apenas a primeira camada do LFAF.

As próximas etapas incluem:

### Processamento fisiológico

Implementação de componentes responsáveis por analisar os dados recebidos:

```text
Heart Rate
    ↓
Monitoring Agent
    ↓
Physiological State
```

### Arquitetura multiagente

Os dados fisiológicos são processados por agentes especializados:

```text
              Heart Rate
                   │
                   ▼
          ┌─────────────────┐
          │ MonitoringAgent │
          └────────┬────────┘
                   │
                   ▼
          ┌─────────────────┐
          │  EmotionAgent   │
          └────────┬────────┘
                   │
                   ▼
          ┌─────────────────┐
          │ AdaptationAgent │
          └────────┬────────┘
                   │
                   ▼
             Adaptation
```

### Comunicação em tempo real

O backend oferece dois modos. `inline` (padrão) mantém a avaliação síncrona.
`redis` publica eventos em Redis Streams e executa cada etapa em um consumidor
separado. A calibração inicial continua respondendo no POST de batimentos.
Depois dela, o POST retorna `agents.status: queued` assim que grava as leituras
e o evento no banco. A decisão chega pelo SSE.

Para o modo Redis, inicie o serviço `redis` do Compose e configure na API e nos
consumidores a mesma `DATABASE_URL`, `AGENT_TRANSPORT=redis` e `REDIS_URL`
(padrão local `redis://127.0.0.1:6379/0`). Use o mesmo `REDIS_STREAM_PREFIX`
em todo o ambiente e um prefixo distinto em cada ambiente ou teste.
Escolha o modo antes de iniciar uma sessão. A API cria a tabela da outbox
na inicialização, antes de iniciar os consumidores.
No diretório `backend`, execute a API e abra quatro terminais:

```text
python agent_worker.py publisher
python agent_worker.py monitoring
python agent_worker.py emotion
python agent_worker.py adaptation
```

A API ou um consumidor grava o evento na tabela `agent_events` na mesma
transação das suas mudanças. O publicador envia ao Redis a referência do evento.
Monitoramento consome `medicoes_registradas` e `decisao_confirmada` e publica
`janela_analisada`; estimação publica `estimativa_atualizada`; adaptação
publica `decisao_registrada`. A rota SSE lê o resultado e a decisão pendente
no PostgreSQL, inclusive quando reconecta.

Cada etapa marca o evento como processado na mesma transação do seu resultado
e só então confirma no Redis. O consumidor recupera mensagens pendentes após
15 segundos sem confirmação. A confirmação do Redis pertence à etapa; o ACK
HTTP da Unity encerra o ciclo e permite usar novas amostras. O Compose guarda
os dados do Redis em volume com AOF. Planeje retenção para a tabela de eventos
e os streams antes de rodar sessões longas; esta configuração preserva
as mensagens pendentes e não aplica descarte automático.

Os testes podem rodar com `python -m unittest test_map_catalog test_ack_flow test_redis_agents`.
Use `LFAF_TEST_REDIS_URL` para rodar com Redis real. Sem essa variável, instale
`fakeredis==2.28.1` apenas no ambiente de teste. O teste usa SQLite de ensaio
e um prefixo Redis exclusivo, independente do banco configurado para a API.

### Integração com Unity

O Unity abre `GET /sessions/{session_id}/events` e processa o evento SSE
`intensity_change`. O JSON tem os campos externos `event`, `session_id` e
`data`. Leia `data.action` (`reduce_intensity` ou `increase_intensity`) e
aplique um passo no controlador de intensidade do cenário, uma vez por
`data.decision_id`. Guarde o ID e o resultado para reenviar a confirmação
se a conexão cair. O stream reenvia a decisão pendente ao reconectar.

Confirme em `POST /sessions/{session_id}/decisions/{decision_id}/ack` com
`{"outcome":"applied","applied_intensity":2}`, onde `applied_intensity` é o
nível efetivo do cenário. Use `"outcome":"at_limit"` se o cenário já estiver
no limite nessa direção, informando o nível atual. Repetir a mesma
confirmação preserva a janela em andamento.

Após confirmar, o backend espera `ADAPTATION_WINDOW_SAMPLES` medições
válidas recebidas depois da confirmação (padrão: 5). Use o campo
`timestamp` ISO 8601 em UTC no POST de batimentos quando as medições
puderem chegar com atraso. Sem esse campo, o backend usa a hora de
recebimento. Uma nova decisão pode repetir a direção anterior. Se houver
`at_limit`, o backend mantém a intensidade nessa direção até o jogo
confirmar uma mudança no sentido oposto.

A classificação do agente usa ativação alta para reduzir, baixa para
aumentar e moderada para manter. Configure `ADAPTATION_ALLOW_INCREASE=false`
para desativar o aumento automático.

Cada conexão SSE aberta ocupa uma thread. Dimensione `API_THREADS` para
as conexões simultâneas e reserve threads para receber batimentos e
confirmações. O worker único mantém o barramento em memória acessível a
todas as threads. No modo inline, os agentes rodam na própria requisição.
No modo Redis, os consumidores executam as etapas em processos separados. O SSE também consulta o banco para recuperar decisões pendentes
quando o Unity reconecta.

### Catálogo de comandos e histórico das decisões

Os comandos dos cinco mapas integrados ficam em `backend/config/map_profiles.py`.
O agente propõe a direção e o serviço resolve a ação no perfil da sessão.
Os perfis de sala, estufa e labirinto usam configurações completas por nível.
O Quarto à Noite aceita apenas a ação de redução.

No porão (`spider_basement_01`), os níveis 0, 1 e 2 pedem duas, três e quatro
aranhas. A cena inicia no nível 1. Cada passo muda apenas a quantidade. O
comando `set_spider_parameters` ainda envia todos os campos exigidos pela
Unity. Em sessões novas, escala 1, velocidade 0,08 m/s e distância mínima de
1 m são fixas. Se uma sessão já aplicou um comando de catálogo anterior,
os outros parâmetros desse último comando são preservados no passo seguinte.

`adaptation_decisions` guarda a decisão final e o motivo.
`adaptation_decision_audits` guarda a versão da política, o hash do perfil,
a proposta original, a janela e os níveis anterior e solicitado. A janela
inclui os IDs das amostras, preservados mesmo quando o ACK avança o cursor.
`map_adaptation_commands` guarda o comando solicitado quando existe, e
`adaptation_cycles` guarda o resultado e o nível confirmado no ACK. Uma
decisão de manter também tem registro de auditoria, sem comando. O Flask
cria a nova tabela na inicialização, preservando as decisões anteriores.
O ACK atual confirma o nível; a quantidade efetivamente visível deve ser
obtida dos recibos locais da Unity. A política fisiológica segue a mesma.

### Perfil do mapa `mapa_arac_tarefas`

Configure `ARAC_TAREFAS_LEVELS` no ambiente do backend como uma lista JSON
ordenada da menor para a maior intensidade. Cada item define `count`,
`scale_multiplier` e `minimum_player_distance_m`. Use os valores suportados
pelo mapa. Exemplo para teste:

```dotenv
ARAC_TAREFAS_LEVELS='[{"count":1,"scale_multiplier":0.8,"minimum_player_distance_m":3.0},{"count":2,"scale_multiplier":1.0,"minimum_player_distance_m":2.0}]'
ARAC_TAREFAS_INITIAL_LEVEL=1
```

O índice inicial começa em zero e deve corresponder ao estado em que o
Unity inicia o mapa. Mantenha a lista e a ordem dos níveis durante a sessão.
Inclua esse mapa na posição correspondente de `SESSION_MAP_ORDER`.
O aplicativo envia `{"user_name":"joao","section":1}` para a primeira etapa;
o servidor resolve o mapa da posição solicitada.

O agente avança ou recua um nível por decisão. Nesse mapa, o Unity deve
usar `data.command` e `data.parameters` do evento `intensity_change` para
aplicar os valores absolutos, com transição de dois segundos. Confirme
`applied` quando o nível solicitado for aplicado e `at_limit` quando o
jogo permanecer no nível atual. O backend grava o comando antes de
publicá-lo, para reenviar os mesmos valores se houver reconexão.

### Eventos do jogo

Envie cada evento do Unity para `POST /sessions/{id}/game-events`.
Esse é o registro para análise. O fluxo de comandos em tempo real continua
em `GET /sessions/{id}/events`.

```json
{
  "event_id": "0579eb08-873e-482b-af8d-61c49cb1bd9c",
  "event_type": "spider_entered_view",
  "occurred_at": "2026-11-21T18:12:34.125Z",
  "data": {
    "spider_id": "spider-01",
    "distance_m": 2.4
  }
}
```

O Unity detecta e nomeia os eventos. Por exemplo, use
`spider_entered_view` e `spider_exited_view` para entrada e saída do
campo de visão e `spider_gaze_started` e `spider_gaze_ended` para início
e fim do olhar. Envie um horário ISO 8601 com fuso, de preferência UTC, e
gere um ID por ocorrência. Em tentativas de reenvio, preserve ID e conteúdo.
O backend registra também `received_at`, normaliza os horários para UTC e
responde HTTP 200 se já tiver gravado o mesmo evento, ou HTTP 201 quando
criar o registro. Envie os eventos pendentes antes de chamar `/finish`.

Para análise após a sessão, consulte
`GET /sessions/{id}/game-events?limit=100`. A resposta inclui `events` e
`next_after_id`. Use esse cursor como `after_id` na próxima consulta até
receber `null`. A consulta pagina pela ordem de gravação. Use `occurred_at`
para montar a linha do tempo do jogo, inclusive se algum evento chegou fora
de ordem. A tabela `game_events` é criada na inicialização do backend.

---

# Princípios da arquitetura

O desenvolvimento do backend segue alguns princípios:

### Separação de responsabilidades

A API, regras de negócio, persistência e agentes são mantidos em componentes separados.

```text
Routes
   ↓
Services
   ↓
Models / Database
```

### Dados fisiológicos como dados observados

Os valores de BPM são armazenados como dados brutos.

Interpretações como:

```text
baixo estresse
estresse elevado
recuperação
```

serão responsabilidades de componentes de processamento/agentes, e não propriedades do dado bruto.

### Sessões como unidade experimental

Toda coleta fisiológica está associada a uma sessão, permitindo posteriormente reconstruir e analisar uma experiência completa.

### Evolução incremental

A arquitetura será implementada gradualmente:

```text
v0.1 → Infraestrutura Docker
v0.2 → Flask API
v0.3 → PostgreSQL
v0.4 → Sessões + Heart Rate
v0.5 → Integração Flutter
v0.6 → Redis
v0.7 → Agentes
...
```

As versões podem ser alteradas conforme a evolução do projeto.

---

# Status atual

### Implementado

* [x] PostgreSQL em Docker
* [x] Redis em Docker
* [x] Backend Flask
* [x] Ambiente virtual Python
* [x] Configuração via `.env`
* [x] SQLAlchemy
* [x] Modelo de usuários
* [x] Modelo de fobias
* [x] Modelo de sessões
* [x] Modelo de frequência cardíaca
* [x] Health check
* [x] Criação de sessões
* [x] Consulta de sessões
* [x] Recebimento de lotes de HR
* [x] Persistência individual das medições
* [x] Encerramento de sessões
* [x] Bloqueio de novas medições após encerramento

### Em desenvolvimento

* [ ] Integração com aplicativo Flutter
* [ ] Buffer de 5 medições no cliente
* [ ] Comunicação Flutter → Flask
* [ ] Exportação/integração dos dados experimentais

### Planejado

* [x] Comunicação entre agentes com Redis Streams no modo `redis`
* [ ] MonitoringAgent
* [ ] Processamento fisiológico
* [ ] EmotionAgent
* [ ] AdaptationAgent
* [ ] Gateway de comunicação com Unity
* [ ] Eventos da simulação
* [ ] Registro das adaptações
* [ ] Integração completa com o ambiente VR

---

# Projeto de Mestrado

O LFAF está sendo desenvolvido como parte de uma pesquisa de **Mestrado em Modelagem Computacional**, com foco na aplicação de sistemas multiagentes e dados fisiológicos para apoiar a adaptação de experiências de exposição em realidade virtual.

O backend deste repositório constitui a infraestrutura responsável pela comunicação, gerenciamento das sessões experimentais e persistência dos dados utilizados pelo framework.

### Teste da sequência de coleta

Execute `python -m unittest test_session_protocol -v` no diretório backend.
A suíte usa SQLite temporário em memória e uma ordem de quatro mapas
exclusiva dos fixtures, sem acessar o banco configurado na implantação.
Ela cobre o cadastro relacional, a sequência 1–4, retomada, rejeições, participantes independentes
e bloqueio de batimentos fora da etapa autorizada.


### Duas cenas na sessão do Porão

O mapa `spider_basement_01` continua sendo a etapa 4 do protocolo. A tabela
`map_scenes` cadastra suas cenas: `basement_intro` (Sala TV - Porao Adaptativo,
ordem 1, preparation) e `basement` (Porao Adaptativo, ordem 2, exposure).
Consulte `GET /maps/spider_basement_01/scenes`.

Em bancos existentes, execute `database/migrations/002_map_scenes.sql` antes
de publicar esta versão: `create_all` não adiciona a coluna em tabelas existentes.
A migração acrescenta `game_events.scene_id`, preservando os registros anteriores.

A Unity envia `scene_entered`, `scene_exited` e `scene_transition` por
`POST /sessions/{session_id}/game-events`. Cada evento contém `event_id`,
`event_type`, `occurred_at` UTC e `data` com `map_id`, `scene_key`, `scene_name`,
`phase`, `run_id` e, na transição, `target_scene_key`. O servidor valida a cena
contra o mapa da sessão e associa sua chave estrangeira `scene_id`.
O mesmo evento reenviado retorna 200 sem duplicação; a primeira gravação retorna 201.

A passagem sala > porão > sala mantém o ID interno devolvido por `/sessions`.
Esse ID não é o número 4 da etapa: configure a Unity com o ID da execução.
A troca não chama `/sessions` nem `/finish`. O celular continua enviando
`heart-rate` ao mesmo ID, independentemente da cena ativa.

O registrador da Unity sobrevive à troca aditiva, guarda uma cópia JSONL local
e reenvia a fila com os mesmos IDs após falha de rede durante a execução.
A recuperação automática dessa fila após fechar o aplicativo ainda não está implementada.

Validação: `python -m unittest test_session_protocol test_basement_scenes -v`
no diretório backend. Usa SQLite isolado, sem gravar participantes no Neon.


### Lobby da Unity e sessão já autorizada no app

`GET /lobby/users` lista somente `user_id` e `user_name` dos participantes
cadastrados com Aracnofobia/Arachnophobia. O ID distingue nomes repetidos.
`GET /lobby/users/{user_id}/active-session` consulta a execução ativa, validando
o histórico contra a ordem de mapas do banco. Não abre, retoma ou encerra sessão.
Quem inicia a coleta continua sendo o app por `POST /sessions`.

Sem execução ativa: `collection_allowed:false`, `status:waiting_for_app` e
`expected_section`. Ao concluir as quatro, status `protocol_completed`.
Histórico incompatível retorna 409; protocolo ausente retorna 503.
Com execução válida, a resposta contém `user_id`, `user_name`, `session_id`,
`section`, `map_id`, `map_name`, `entry_scene`, status `authorized` e
`collection_allowed:true`. O Porão usa a primeira cena de `map_scenes`.

A Unity consulta o participante selecionado a cada 5 segundos e confere a
mesma autorização antes do teletransporte. Oculta os outros mapas e bloqueia
entrada em falha de rede, sessão encerrada ou cena ausente da build.
O ID é guardado em memória, sem alterar os assets. Sala da TV e porão usam
essa identidade para SSE, ACK e eventos, enquanto o app continua coletando.
Esses dados autorizam o mapa; não afirmam que o sensor está conectado naquele instante.

Execute `python -m unittest test_session_protocol test_basement_scenes test_lobby -v`
para verificar os contratos em banco isolado.
