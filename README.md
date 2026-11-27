# Extração resiliente de API REST para CSV

> Estudo de caso de automação e engenharia de dados. O código desta pasta é uma **versão
> pública e higienizada** de uma automação real: nomes de serviços, endereços, chaves,
> pastas e clientes foram substituídos por equivalentes genéricos. A API usada nos demos e
> nos testes é **fictícia e roda localmente**; todos os dados são sintéticos.

| | |
|---|---|
| **Pilar** | Automação / Dados |
| **Stack** | Python (`http.client`, pandas, `logging`) · API REST · TLS · Windows Task Scheduler · pasta compartilhada |
| **Meu papel** | Desenvolvimento e manutenção de ponta a ponta |
| **Período** | 08/2025 - 11/2026 (em andamento) |
| **Status** | Em Produção |

## Contexto

Duas bases diárias, certificados **emitidos** e certificados **aprovados**, vêm de uma API REST
de um provedor de certificados digitais. A automação as extrai todos os dias, grava em CSV e
publica numa pasta compartilhada, de onde alimentam dashboards de BI.

## Desafio

- A API aceita **no máximo 31 dias por chamada**, e o período de interesse muda com o
  calendário: dia 1 do mês, virada de ano, fevereiro bissexto.
- Falhas transitórias (502, 429, conexão derrubada) são normais. Já erros de requisição (chave
  inválida, parâmetro ausente, período acima do limite) **não se resolvem repetindo**.
- A execução é sem supervisão: o agendador só enxerga o **código de saída** do processo.
- Quem lê a pasta compartilhada não pode encontrar um CSV pela metade.
- Segurança: chave de API fora do código e **TLS sempre verificado**, mesmo quando o servidor
  não envia a cadeia completa de certificados.

## Solução

```mermaid
flowchart LR
    A[Agendador<br/>executar.bat] --> B[main.py]
    B --> C[Janelas de data<br/>até 31 dias cada]
    C --> D[Cliente HTTP<br/>retry + backoff]
    D <--> E[(API REST)]
    D --> F[JSON → DataFrame]
    F --> G[CSV local<br/>gravação atômica]
    G --> H[Pasta compartilhada<br/>cópia atômica]
    H --> I[Dashboards de BI]
    D -. falha de uma base .-> J[Próxima base continua<br/>código de saída = 1]
```

## Funcionalidades principais

- Janelas de data calculadas por funções puras, com divisão automática de períodos longos
- Cliente HTTP que repete só o que é transitório, com backoff exponencial, jitter e `Retry-After`
- Erros que não se repetem sobem na hora, com a mensagem de erro da própria API
- Cada base é independente: uma falha não impede as outras, e o processo termina com código ≠ 0
- Gravação e publicação **atômicas** dos CSVs
- Log diário em arquivo e no console, sem a chave de API em nenhum lugar
- API fictícia local para demonstrar e testar tudo sem depender de um serviço real

## Decisões de projeto

| Decisão | Por quê |
|---|---|
| **Janelas como funções puras, com `hoje` como parâmetro** | Os casos de borda (dia 1, virada de ano, ano bissexto) são testados sem esperar o calendário. |
| **Divisão automática em janelas de até 31 dias** | O limite da API deixa de ser uma armadilha para períodos maiores. |
| **Só repete falha transitória** (conexão, timeout, 408, 425, 429, 5xx) | Repetir um 401 ou um 422 só atrasa o erro e consome a cota da API. |
| **Backoff exponencial com jitter e `Retry-After`** | Evita sobrecarregar um servidor que já está instável e respeita o ritmo que a API pede. |
| **Uma tarefa por base, com isolamento de falhas** | Se `EMITIDOS` falhar, `APROVADOS` ainda é gerado. |
| **Código de saída ≠ 0 quando algo falha** | É o único sinal que o agendador recebe; sem ele, a falha passa despercebida. |
| **Gravação e cópia atômicas (arquivo temporário + `os.replace`)** | Um dashboard nunca lê um arquivo incompleto. |
| **TLS sempre verificado, com `CA_BUNDLE` para certificados extras** | Se faltar a cadeia intermediária, a solução é fornecê-la, e não desligar a verificação. |
| **Erro de certificado não é repetido** | Não é falha transitória, e a mensagem diz o que fazer. |
| **Configuração por variáveis de ambiente, sem efeitos ao importar** | Nenhum segredo no repositório, e o código é testável. |
| **A chave nunca é logada** (`Config.__repr__` a mascara) | Evita vazamento por log ou traceback. |

## Estrutura do projeto

```
extracao-api-rest-resiliente/
│
├─ main.py                 → Orquestrador: tarefas, isolamento de falhas, código de saída
├─ config.py               → Configuração por variáveis de ambiente
├─ executar.bat            → Acionamento manual / Task Scheduler (propaga o código de saída)
│
├─ modules/
│   ├─ janelas.py          → Janelas de data (funções puras) e divisão em blocos de 31 dias
│   ├─ cliente_api.py      → Cliente HTTP: retry, backoff, classificação de erros, TLS
│   ├─ tratamento.py       → JSON → DataFrame, tratamento de nulos
│   ├─ saida.py            → CSV atômico e cópia atômica para a pasta compartilhada
│   └─ utils.py            → Logger com arquivo diário
│
├─ api_ficticia/
│   └─ servidor.py         → API fictícia local: auth, validação, falhas programadas
│
├─ testes/                 → 22 testes (janelas, cliente HTTP, TLS)
├─ demo_extracao_api.py    → Demo ponta a ponta em três cenários
├─ requirements.txt
└─ .env.example
```

## Execução do projeto

### Demo e testes (sem nenhum serviço real)

```bash
pip install -r requirements.txt
python demo_extracao_api.py                      # três cenários, com verificações
python -m unittest discover -s testes -t .       # 22 testes
```

O demo sobe a API fictícia e mostra: **(A)** uma API instável (502, conexão derrubada e 429),
em que só o transitório é repetido e todos os CSVs saem corretos, locais e na "rede";
**(B)** uma chave inválida, em que o 401 não é repetido e o processo termina com código 1;
**(C)** um período de 70 dias dividido em janelas de 31, 31 e 8 dias, sem lacunas nem sobreposição.
Os testes de TLS precisam do `openssl` na máquina; sem ele, são ignorados.
Verificado com Python 3.12 e pandas 3.0.

### Uso real

```bash
# defina as variáveis do .env.example e rode:
python main.py
```

No Windows, aponte o Agendador de Tarefas para o `executar.bat` (por exemplo, todo dia às 07:00).
O `.bat` repassa o código de saída, então o Agendador marca a execução como falha quando algo dá errado.

## Saída esperada

| Arquivo | Conteúdo |
|---|---|
| `EMITIDOS.csv` | Emitidos na janela atual (do dia 1 até ontem; no dia 1, o mês anterior completo) |
| `APROVADOS_<MÊS ANTERIOR>.csv` | Aprovados no mês anterior completo |
| `APROVADOS_<MÊS ATUAL>.csv` | Aprovados na janela atual |
| `logs/execucao_AAAAMMDD.log` | Log diário da execução |

Os CSVs ficam em `output/` e, se `REDE_DIR` estiver definido, também na pasta compartilhada.
Trecho de log de uma execução com instabilidade (dados fictícios):

```
INFO    | ========== INÍCIO DA EXECUÇÃO ==========
WARNING | Erro HTTP 502 (transitório) | Falha temporária simulada
WARNING | falha de conexão: RemoteDisconnected
INFO    | EMITIDOS concluído: 78 registros
WARNING | Erro HTTP 429 (transitório) | Falha temporária simulada
INFO    | ========== FIM DA EXECUÇÃO (SUCESSO) ==========
```

## Resultado

- Extração diária das duas bases sem intervenção manual.
- Economia de aproximadamente 1 hora diária de trabalho, eliminando a necessidade de execução manual das extrações e das tratativas operacionais associadas ao processo.
- Automatização integral da extração, tratamento e disponibilização das duas bases, garantindo atualização diária dos dados para consumo pelos dashboards de BI.

## Evolução em relação à versão em produção

Ao higienizar, reorganizei e reforcei o código. Estes pontos são **novos nesta versão pública**:
retentativa com backoff, jitter e `Retry-After` e a regra explícita do que se repete; isolamento
de falhas por base com código de saída ≠ 0; gravação e cópia atômicas; TLS sempre verificado com
`CA_BUNDLE`; janelas de data como funções puras e testadas; configuração só por variáveis de
ambiente; a API fictícia e os 22 testes.

## Manutenção

| Tipo | Descrição |
|------|-----------|
| Chave de API | Fica em variável de ambiente; trocar quando a chave expirar (erro 401 não é repetido) |
| Limite de período | Se a API mudar o máximo de 31 dias, ajustar `limite_dias_por_chamada` e `dividir_em_janelas` |
| Rotas e formato da resposta | O cliente espera uma lista JSON; outro formato gera um erro explícito |
| Certificado do servidor | Se a verificação TLS falhar, forneça os certificados faltantes em `CA_BUNDLE` |
| Pasta compartilhada | Conferir `REDE_DIR` e as permissões de escrita |
| Nome dos arquivos | Os nomes por mês vêm de `MESES_PT` em `modules/janelas.py` |

## O que eu faria hoje

- Validar o esquema do JSON da API (pydantic ou pandera) para detectar mudanças de contrato
  antes de gerar o CSV.
- Enviar alerta (e-mail ou Teams) quando a execução terminar com falha, além do código de saída.
- Registrar métricas por execução (registros por base, tentativas, duração) e alertar quando
  o volume sair do padrão.
- Considerar `requests` ou `httpx` com `urllib3.Retry`, caso o projeto cresça.
- Empacotar em contêiner e trocar o agendador local por um orquestrador.

## Fora do recorte público

O endereço, a chave e os nomes de rota da API real, os nomes dos clientes e das pastas, e os
dados reais não são publicados. A API fictícia imita o comportamento (autenticação, validação,
limite de período, falhas transitórias), e não o serviço de verdade.

## Responsável

- Desenvolvedor: Vinicius Mello
- Última revisão: 27/11/2026