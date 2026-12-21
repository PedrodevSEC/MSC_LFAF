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

## Abrir ou retomar sessão

O Flutter envia o nome cadastrado do voluntário.

```http
POST /sessions
```

```json
{"user_name":"teste_neon"}
```

A API retorna HTTP 201 ao criar a sessão e HTTP 200 ao retomar uma sessão
aberta. A resposta inclui `session_id`, `section` e `map_id`. O Flutter
e o Unity usam o mesmo `session_id`. O Unity usa `map_id` para carregar o mapa.

Para definir a ordem das etapas, configure no ambiente do backend:

```dotenv
SESSION_MAP_ORDER='["mapa_arac_tarefas"]'
```

O valor é uma lista JSON, com um ID de mapa por etapa. No painel do Render,
cole o JSON sem as aspas simples externas. Acrescente os próximos mapas na
ordem em que devem ser executados. Com o protocolo configurado, uma etapa
concluída não é repetida e a API responde HTTP 409 quando o voluntário já
concluiu a última. Sem a variável, a API mantém a seleção anterior de mapas
por etapa. Sessões existentes continuam registradas com sua etapa e mapa.

Quando o jogo terminar, o Unity chama `POST /sessions/{id}/finish`. A próxima
abertura avança uma etapa. Repetir a chamada de encerramento retorna o horário
já registrado.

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
Selecione o mapa no `POST /sessions` com
`{"user_name":"joao","map_id":"mapa_arac_tarefas"}`.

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
