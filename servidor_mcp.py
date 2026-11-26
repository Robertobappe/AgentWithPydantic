"""
Servidor MCP com as ferramentas do agente.

O QUE É MCP
    MCP (Model Context Protocol) é um padrão para expor ferramentas a QUALQUER
    agente ou aplicativo de IA. Em vez de cada agente ter suas ferramentas
    "coladas" no código (como no agente.py), elas ficam num programa separado,
    o SERVIDOR. Os agentes (CLIENTES) se conectam a ele, perguntam "quais
    ferramentas você tem?" e chamam as que precisarem.

        agente_mcp.py  ──┐
        Claude Desktop ──┼──►  servidor_mcp.py  (calcular, datas, wikipedia)
        outro agente   ──┘

    A vantagem: você escreve a ferramenta uma vez e qualquer cliente MCP usa.
    E o inverso também: seu agente pode usar servidores MCP prontos feitos por
    outras pessoas (arquivos, GitHub, banco de dados...) sem escrever código.

COMO ESTE SERVIDOR CONVERSA
    Pelo transporte "stdio": o cliente inicia este arquivo como um subprocesso e
    os dois trocam mensagens JSON pela entrada e saída padrão. Por isso:
        NUNCA use print() aqui. A saída padrão é o canal do protocolo, e um print
        corromperia as mensagens. Para depurar, escreva em sys.stderr.

Testar sozinho, sem agente (abre uma interface no navegador):
    npx @modelcontextprotocol/inspector python servidor_mcp.py
"""

import ast
import json
import operator
import urllib.parse
import urllib.request
from datetime import date, datetime
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

# O nome e as instruções aparecem para o cliente quando ele se conecta.
servidor = MCPServer(
    name="ferramentas-agente",
    instructions="Ferramentas de cálculo, datas e busca na Wikipédia em português.",
)

# Assim como no Pydantic AI, o SDK lê nome da função, docstring e type hints
# para montar a descrição que o modelo vê. As funções são as mesmas do nível 2;
# a diferença é só onde elas moram.
#
# Diferença importante: o SDK do MCP NÃO lê a seção "Args:" da docstring.
# A descrição de cada argumento vai em Annotated[tipo, Field(description=...)].

_OPERADORES = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _avaliar(no):
    """Avalia um nó da AST aceitando só números e operadores aritméticos."""
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)):
        return no.value
    if isinstance(no, ast.BinOp) and type(no.op) in _OPERADORES:
        return _OPERADORES[type(no.op)](_avaliar(no.left), _avaliar(no.right))
    if isinstance(no, ast.UnaryOp) and type(no.op) in _OPERADORES:
        return _OPERADORES[type(no.op)](_avaliar(no.operand))
    raise ValueError("expressão não suportada")


@servidor.tool()
def calcular(
    expressao: Annotated[str, Field(description="Expressão só com números e operadores, ex.: (12.5 * 4) / 3")],
) -> str:
    """Calcula uma expressão aritmética. Use sempre que precisar fazer contas."""
    try:
        return str(_avaliar(ast.parse(expressao, mode="eval").body))
    except (ValueError, SyntaxError, ZeroDivisionError) as e:
        # ToolError chega ao cliente como "erro de ferramenta", com esta mensagem.
        # É o equivalente MCP do ModelRetry do Pydantic AI.
        raise ToolError(
            f"Expressão inválida ({e}). Use apenas números e os operadores + - * / ** % //."
        ) from e


DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
               "sexta-feira", "sábado", "domingo"]


@servidor.tool()
def data_hora_atual() -> str:
    """Retorna a data e a hora atuais no formato AAAA-MM-DD HH:MM e o dia da semana."""
    agora = datetime.now()
    return f"{agora:%Y-%m-%d %H:%M} (formato ano-mês-dia), {DIAS_SEMANA[agora.weekday()]}"


@servidor.tool()
def dias_entre_datas(
    data_inicial: Annotated[date, Field(description="Data de início, formato AAAA-MM-DD")],
    data_final: Annotated[date, Field(description="Data de fim, formato AAAA-MM-DD")],
) -> str:
    """Calcula quantos dias há entre duas datas.

    Use para qualquer pergunta do tipo 'quantos dias faltam' ou 'quantos dias se passaram'.
    """
    # Igual ao nível 2: o type hint `date` faz o SDK validar o formato antes de chamar.
    return f"{(data_final - data_inicial).days} dias de {data_inicial} até {data_final}"


@servidor.tool()
def buscar_wikipedia(termo: Annotated[str, Field(description="Assunto a pesquisar")]) -> str:
    """Busca um assunto na Wikipédia em português e retorna um resumo."""
    cabecalho = {"User-Agent": "agente-nivel-2-mcp/1.0 (projeto de estudo)"}
    try:
        busca = "https://pt.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "opensearch", "search": termo, "limit": 1, "format": "json"}
        )
        with urllib.request.urlopen(urllib.request.Request(busca, headers=cabecalho), timeout=15) as r:
            titulos = json.load(r)[1]
        if not titulos:
            return "Nenhum artigo encontrado."

        resumo = "https://pt.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(titulos[0])
        with urllib.request.urlopen(urllib.request.Request(resumo, headers=cabecalho), timeout=15) as r:
            dados = json.load(r)
        return f"{dados.get('title')}: {dados.get('extract', '(sem resumo)')}"
    except OSError as e:
        return f"Não foi possível acessar a Wikipédia: {e}"


if __name__ == "__main__":
    servidor.run(transport="stdio")