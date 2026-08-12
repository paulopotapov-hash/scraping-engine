# Distributed Scraping Engine

![Tests](https://github.com/SEU_USER/scraping-engine/actions/workflows/tests.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

Motor de scraping concorrente e educado, escrito em Python assíncrono (`asyncio`). Distribui milhares de URLs por múltiplos workers, com rate limiting por domínio, retries com backoff exponencial, cache persistente, respeito por `robots.txt` e uma fila plugável (memória ou Redis, para escalar entre processos ou máquinas).

```
URLs
  |
Fila de tarefas (memória ou Redis)
  |
N workers concorrentes (asyncio)
  |-- robots.txt check (por dominio, com cache em memoria)
  |-- cache check (SQLite, com TTL)
  |-- rate limiter (token bucket, por dominio)
  |-- fetch com retries + backoff exponencial
  |
Persistencia (SQLite) + API REST (FastAPI) ou saida JSON (CLI)
```

Demonstração: [adicionar link após o deploy]

## Prova de concorrência real (não simulada)

Em vez de afirmar que o motor é concorrente, medi:

```
10 URLs, cada uma demora 0.3s no servidor, com 10 workers concorrentes
Tempo total: 0.34s (sequencial seria ~3.0s)
Sucessos: 10/10
```

```
20 pedidos ao MESMO dominio, limite de 5 req/s: 3.41s (esperado: >= ~3s por causa do rate limit)
Sucessos: 20/20
```

O primeiro benchmark prova que domínios diferentes correm em paralelo sem se bloquearem uns aos outros. O segundo prova que o rate limiter por domínio está mesmo a atrasar pedidos ao mesmo site, mesmo sob carga concorrente real — a combinação das duas é o comportamento que separa um scraper rápido de um scraper que apanha bans. Scripts de benchmark reproduzíveis em `benchmarks/`.

## Decisões de arquitetura

**`asyncio` em vez de Celery + multiprocessing.** Para I/O-bound work como pedidos HTTP, um único processo com `asyncio` e N workers-coroutine atinge o mesmo paralelismo prático que múltiplos processos, com muito menos complexidade operacional (sem broker externo obrigatório, sem serialização entre processos, mais fácil de testar deterministicamente). A fila é abstraída (`TaskQueue` Protocol) precisamente para não fechar a porta a escalar a sério: `RedisTaskQueue` usa a mesma interface e permite que vários processos — em várias máquinas — consumam da mesma fila, sem tocar no código dos workers.

**Todas as dependências externas são injetadas, nunca instanciadas diretamente.** O `Fetcher` recebe um `HttpClient` (Protocol); `ScrapingEngine` recebe esse mesmo cliente. Isto permite testar toda a lógica de retries, backoff, rate limiting e cache com um cliente HTTP simulado e determinístico (`tests/fakes.py`), sem qualquer chamada de rede real nos testes — mais rápido, sem flakiness, e reproduz cenários de erro (timeouts, 5xx, erros de conexão) impossíveis de garantir contra um servidor real.

**Rate limiting por domínio, não global.** Um único rate limiter partilhado bloquearia pedidos a domínios completamente diferentes uns pelos outros. Implementado como token bucket por domínio (`scraper/rate_limiter.py`) — 50 workers podem processar 50 domínios diferentes em paralelo, sem qualquer domínio individual ser bombardeado acima do limite configurado.

**Cache com TTL em SQLite**, não apenas em memória — sobrevive a reinícios do processo, e é intencionalmente simples (uma tabela chave-valor com timestamp) em vez de um serviço de cache dedicado, porque o caso de uso real (evitar rebuscar o mesmo URL num job que falhou a meio) não justifica essa complexidade.

## Regras de segurança e boa cidadania

- Respeita `robots.txt` por omissão (`respect_robots_txt=True`) — cada domínio é verificado uma vez e o resultado fica em cache em memória para o resto da execução.
- Retries só acontecem em erros claramente transitórios (timeout, erro de conexão, HTTP 5xx). Um 404 ou 403 falha imediatamente, sem desperdiçar tentativas.
- User-Agent identificável por omissão, nunca disfarçado de browser.

## Instalação

```bash
git clone <este-repositorio>
cd scraping-engine
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Utilização

### CLI

```bash
# urls.txt: um URL por linha
python cli.py urls.txt --workers 20 --rate-limit 2 --output results.json
```

### API REST

```bash
uvicorn api:app --reload
```

```bash
curl -X POST http://localhost:8000/jobs -H "Content-Type: application/json" \
  -d '{"urls": ["https://example.com", "https://example.org"]}'
# -> {"job_id": "...", "status": "submitted", "url_count": 2}

curl http://localhost:8000/jobs/<job_id>
curl http://localhost:8000/jobs/<job_id>/results
```

Documentação interativa (Swagger) em `http://localhost:8000/docs`.

### Docker

```bash
docker compose up --build
```

Inclui um serviço Redis, disponível para configurar `RedisTaskQueue` no cenário distribuído (ver `scraper/queue_backend.py`).

## Testes

```bash
pip install -r requirements-dev.txt
pytest -v --cov=scraper --cov-report=term-missing
```

31 testes automatizados, todos determinísticos (nenhum depende de rede real):
- Retries e backoff exponencial do fetcher, incluindo classificação correta de erros (5xx tenta de novo, 4xx falha imediatamente)
- Rate limiter por domínio sob concorrência real (medido com `time.monotonic`, não simulado)
- Cache com TTL, incluindo expiração
- Fila em memória (FIFO, sentinela de fim)
- `robots.txt`: bloqueio de caminhos proibidos, permissão por omissão quando o ficheiro não existe ou falha a obter, e apenas uma consulta por domínio
- Motor completo: processamento concorrente de múltiplos URLs, persistência de resultados, cache a evitar uma segunda chamada HTTP real, mistura de sucessos e falhas, e mais URLs do que workers disponíveis

Correm automaticamente em cada push via GitHub Actions.

## Estrutura do projeto

```
scraping-engine/
├── scraper/
│   ├── engine.py          Orquestração de alto nível (ScrapingEngine)
│   ├── worker.py           Loop do worker: robots -> cache -> rate limit -> fetch
│   ├── fetcher.py           Retries + backoff exponencial
│   ├── http_client.py       Implementacao real (aiohttp)
│   ├── rate_limiter.py       Token bucket por dominio
│   ├── cache.py               Cache SQLite com TTL
│   ├── robots.py               Verificacao de robots.txt
│   ├── queue_backend.py         Fila em memoria e Redis (mesma interface)
│   ├── storage.py                Persistencia de resultados (SQLite)
│   └── models.py                  Modelos de dados partilhados
├── cli.py                   Interface de linha de comandos
├── api.py                    API REST (FastAPI)
├── benchmarks/                 Scripts que medem concorrencia e rate limiting reais
├── tests/                       31 testes automatizados
├── Dockerfile
├── docker-compose.yml            Inclui Redis para o cenario distribuido
└── .github/workflows/tests.yml
```

## Limitações conhecidas

- A fila em memória (usada por omissão) não sobrevive a um crash do processo a meio de um job; a `RedisTaskQueue` resolve isto para cenários que exijam essa garantia, mas exige um servidor Redis a correr.
- O fetcher devolve o HTML/texto em bruto — não inclui parsing (BeautifulSoup, Scrapy Selectors, etc.), porque a extração de dados é especifica de cada site e fica fora do âmbito de um motor de fetching genérico.
- `robots.txt` é interpretado com `urllib.robotparser` da biblioteca padrão, que cobre a sintaxe comum (`Disallow`, `Allow`, wildcards básicos) mas não extensões mais recentes como `Crawl-delay` por parser dedicado.
