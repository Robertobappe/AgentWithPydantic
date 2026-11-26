"""
Agente nível 2 + MCP — o agente do nível 2 buscando as ferramentas num servidor MCP.

O QUE MUDA EM RELAÇÃO AO agente.py
    No agente.py as ferramentas são funções dentro do próprio arquivo
    (@agente.tool_plain). Aqui o agente NÃO tem nenhuma ferramenta no código:
    ele lê o mcp_config.json, inicia os servidores listados lá e usa as
    ferramentas que eles oferecem.

        mcp_config.json ──► inicia servidor_mcp.py (subprocesso)
                                     │
        agente_mcp.py ◄── "tenho: calcular, data_hora_atual, ..."
              │
              └─► o modelo pede uma ferramenta → o agente repassa ao servidor → resultado volta

    Para dar uma ferramenta nova ao agente, você não mexe neste arquivo:
    adiciona a função no servidor, ou adiciona outro servidor no JSON.

Instalação:
    pip install -r requirements.txt

Uso (com o ambiente virtual ativado, para o "python" do JSON ser o mesmo):
    export GROQ_API_KEY="gsk_..."
    python agente_mcp.py
"""

import asyncio
import os
import sys
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.mcp import load_mcp_toolsets
from pydantic_ai.messages import RetryPromptPart, ToolCallPart, ToolReturnPart
from pydantic_ai.usage import UsageLimits

# Os caminhos do mcp_config.json ("servidor_mcp.py") são relativos à pasta atual.
# Mudamos para a pasta deste arquivo para funcionar de qualquer lugar.
os.chdir(Path(__file__).parent)

# ---------------------------------------------------------------------------
# 1. Configuração
# ---------------------------------------------------------------------------

MODELO = os.environ.get("MODELO", "groq:openai/gpt-oss-120b")
CONFIG_MCP = os.environ.get("CONFIG_MCP", "mcp_config.json")
LIMITES = UsageLimits(request_limit=8)

CHAVES = {"groq": "GROQ_API_KEY", "google-gla": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}
_variavel = CHAVES.get(MODELO.split(":", 1)[0])
if _variavel and not os.environ.get(_variavel):
    raise SystemExit(f"Defina a variável de ambiente {_variavel}.")

# ---------------------------------------------------------------------------
# 2. Servidores MCP
# ---------------------------------------------------------------------------
# load_mcp_toolsets lê o JSON e cria um "toolset" (conjunto de ferramentas) por
# servidor. O formato do JSON ({"mcpServers": {...}}) é o mesmo usado por outros
# clientes MCP, como o Claude Desktop: dá para copiar servidores de um para o outro.
#
# Atenção: o JSON contém comandos que serão EXECUTADOS no seu computador.
# Só use configurações e servidores em que você confia.
#
# Qual Python inicia o servidor? O servidor roda num processo separado, e um
# "python" solto no JSON seria procurado no PATH: sem o venv ativado, cairia no
# Python do sistema, sem o pacote `mcp`, e o erro seria só "Connection closed".
# Por isso o JSON usa ${PYTHON_AGENTE:-python} (load_mcp_toolsets troca
# variáveis de ambiente) e aqui dizemos qual é: o mesmo Python deste agente.

os.environ["PYTHON_AGENTE"] = sys.executable
toolsets = load_mcp_toolsets(CONFIG_MCP)

# ---------------------------------------------------------------------------
# 3. Agente
# ---------------------------------------------------------------------------
# Igual ao agente.py, exceto que as ferramentas vêm de `toolsets`, não de decoradores.

agente = Agent(
    MODELO,
    toolsets=toolsets,
    instructions=(
        "Você é um assistente prestativo que responde em português. "
        "Use as ferramentas disponíveis quando precisar de contas, da data atual "
        "ou de informações factuais. Não invente resultados de ferramentas. "
        "Nunca faça contas de cabeça. "
        "Se uma ferramenta falhar, diga ao usuário que não conseguiu; "
        "nunca responda com um valor que nenhuma ferramenta confirmou."
    ),
    retries=2,
)

# ---------------------------------------------------------------------------
# 4. Terminal
# ---------------------------------------------------------------------------

def mostrar_ferramentas(mensagens) -> None:
    """Imprime as ferramentas usadas numa execução (mesma função do agente.py)."""
    for mensagem in mensagens:
        for parte in mensagem.parts:
            if isinstance(parte, ToolCallPart):
                print(f"  🔧 {parte.tool_name}({parte.args_as_json_str()})")
            elif isinstance(parte, ToolReturnPart):
                print(f"     → {str(parte.content)[:120]}")
            elif isinstance(parte, RetryPromptPart) and parte.tool_name:
                print(f"     ↩ {parte.tool_name} falhou, o modelo vai tentar de novo")


async def main():
    """Chat no terminal.

    Por que async? A conversa com o servidor MCP é assíncrona (o agente espera
    respostas do subprocesso). `async with agente:` inicia os servidores uma vez
    e os mantém vivos durante toda a conversa. Sem ele, o framework iniciaria e
    encerraria o servidor a cada pergunta (funciona, mas é mais lento).
    """
    async with agente:
        print(f"Agente pronto ({MODELO}, servidores de {CONFIG_MCP}). Digite 'sair' para encerrar.\n")
        historico = []
        while True:
            try:
                # input() trava o programa; em to_thread ele roda à parte e não
                # bloqueia a comunicação com o servidor MCP.
                pergunta = (await asyncio.to_thread(input, "Você: ")).strip()
            except (EOFError, KeyboardInterrupt):
                break
            if pergunta.lower() in {"sair", "exit", "quit"}:
                break
            if not pergunta:
                continue

            try:
                resultado = await agente.run(pergunta, message_history=historico, usage_limits=LIMITES)
            except UsageLimitExceeded:
                print("⚠️  Parei: atingi o limite de chamadas ao modelo sem chegar a uma resposta.\n")
                continue
            except Exception as e:
                print(f"⚠️  {type(e).__name__}: {e}\n")
                continue

            mostrar_ferramentas(resultado.new_messages())
            historico = resultado.all_messages()
            print(f"Agente: {resultado.output}\n")


if __name__ == "__main__":
    asyncio.run(main())