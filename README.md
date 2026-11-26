# Agente nível 2 — Pydantic AI

O mesmo agente do nível 1, com as mesmas 4 ferramentas, reescrito com o
framework [Pydantic AI](https://pydantic.dev/docs/ai/). O objetivo é ver, lado a lado,
o que um framework leve assume no lugar do código escrito à mão.

## Como rodar

No Windows (PowerShell):

```powershell
pip install -r requirements.txt
$env:GROQ_API_KEY="gsk_..."
python agente.py
```

No Linux/macOS, ou no Git Bash, troque a segunda linha por `export GROQ_API_KEY="gsk_..."`.

Trocar de modelo (ex.: `groq:llama-3.3-70b-versatile`):

```powershell
$env:MODELO="provedor:modelo"
python agente.py
```

No bash: `MODELO="provedor:modelo" python agente.py`.

## O que o framework assumiu

| Responsabilidade | Nível 1 (na mão) | Nível 2 (Pydantic AI) |
|---|---|---|
| Chamar a API | `chamar_modelo()` com urllib | o framework chama |
| Descrever as ferramentas | `ESQUEMA_FERRAMENTAS` em JSON Schema | gerado dos type hints e da docstring |
| Registrar as ferramentas | dicionário `FERRAMENTAS` | `@agente.tool_plain` |
| Loop e limite de passos | `for` + `MAX_PASSOS` | `run_sync()` + `UsageLimits(request_limit=8)` |
| Erro de ferramenta | devolve `"ERRO ..."` como texto | `ModelRetry`: o modelo recebe o erro e tenta de novo |
| Validar argumentos | `date.fromisoformat()` dentro da função | type hint `date`; o Pydantic valida antes de chamar |
| Histórico | lista de dicts e rollback manual em falha | `message_history`; em falha o histórico não muda |

O código ficou com as **regras do agente** (instruções e ferramentas). O
**mecanismo** (HTTP, loop, schema, retries) passou para o framework.

## O que ganhamos e o que perdemos

**Ganhos**
- Menos código de infraestrutura e menos lugar para bug.
- Validação automática de argumentos: o modelo não consegue chamar
  `dias_entre_datas` com `"10/11/2026"`, o bug da v0.3 do nível 1.
- Retry estruturado: o modelo recebe o motivo da falha e corrige.
- Trocar de provedor é trocar uma string.

**Perdas**
- Uma dependência externa (`pydantic-ai-slim[groq]`).
- O mecanismo fica escondido. Sem o nível 1, seria difícil entender o que
  `run_sync()` faz por baixo.
- As ferramentas usadas só aparecem no terminal **depois** da resposta
  (lidas do histórico), não em tempo real como no nível 1.

## Versão com MCP (`agente_mcp.py`)

**MCP (Model Context Protocol)** é um padrão para expor ferramentas a qualquer
agente ou app de IA. As ferramentas saem do código do agente e vão para um programa
separado, o **servidor**. O agente vira um **cliente**: conecta, pergunta quais
ferramentas existem e chama as que precisar.

```mermaid
flowchart LR
    A[agente_mcp.py<br/>cliente] -- "lista e chama ferramentas (JSON via stdio)" --> S[servidor_mcp.py<br/>servidor]
    C[Claude Desktop ou outro cliente] -.-> S
    A -.-> X[servidores prontos<br/>arquivos, GitHub...]
```

| Arquivo | Papel |
|---|---|
| `servidor_mcp.py` | As 4 ferramentas, expostas via MCP (SDK oficial `mcp` v2) |
| `mcp_config.json` | Lista quais servidores o agente deve iniciar |
| `agente_mcp.py` | O agente, sem nenhuma ferramenta no código |

### Rodar

```powershell
pip install -r requirements.txt
$env:GROQ_API_KEY="gsk_..."
python agente_mcp.py
```

No bash, use `export GROQ_API_KEY="gsk_..."` na segunda linha.

O servidor roda num processo separado, iniciado pelo agente. No JSON o comando é
`${PYTHON_AGENTE:-python}`, e o `agente_mcp.py` preenche `PYTHON_AGENTE` com o próprio
Python (`sys.executable`). Assim o servidor usa sempre o mesmo Python do agente, com o
venv ativado ou não. Em outros clientes (que não definem essa variável), vale o padrão
`python`.

### Testar o servidor sozinho, sem agente nem modelo

```bash
npx @modelcontextprotocol/inspector python servidor_mcp.py
```

Abre uma interface no navegador onde você vê as ferramentas e chama cada uma à mão.
Precisa do Node.js. É o melhor jeito de depurar um servidor.

Sem Node, há um teste em Python que lista as ferramentas e chama cada uma,
incluindo casos de erro:

```bash
python testar_servidor.py servidor_mcp.py
```

### Adicionar um servidor pronto (sem escrever código)

Exemplo: dar ao agente acesso de leitura e escrita a uma pasta, com o servidor
oficial de arquivos (precisa do Node.js). Acrescente ao `mcp_config.json`:

```json
{
  "mcpServers": {
    "ferramentas": { "command": "${PYTHON_AGENTE:-python}", "args": ["servidor_mcp.py"] },
    "arquivos": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/caminho/para/uma/pasta"]
    }
  }
}
```

Rode o agente de novo e pergunte *"quais arquivos tem na pasta?"*. O agente não mudou
nada; ganhou ferramentas novas só pelo JSON. Aponte para uma pasta de teste: o
servidor pode criar e alterar arquivos lá.

### Regras do servidor que não são óbvias

- **Nunca use `print()` no servidor.** No transporte stdio, a saída padrão é o canal
  do protocolo; um `print` corrompe as mensagens. Para depurar, use `sys.stderr`.
- **O SDK do MCP não lê a seção `Args:` da docstring.** A descrição de cada argumento
  vai em `Annotated[tipo, Field(description=...)]`.
- **Erros de ferramenta** usam `ToolError`: a mensagem chega ao agente como erro e o
  modelo pode tentar de novo.
- **O JSON executa comandos** no seu computador. Só adicione servidores confiáveis.

## Próximos passos possíveis

- **Saída estruturada** (`output_type=`): o agente devolve um objeto Pydantic
  validado em vez de texto livre.
- **Testes sem gastar API** com `TestModel` / `FunctionModel` do próprio framework.
- **Ferramentas com contexto** (`@agente.tool` + `RunContext`) para injetar
  dependências como conexão de banco ou usuário logado.