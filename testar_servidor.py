"""Teste rápido do servidor MCP sem agente e sem gastar API.

Uso: python testar_servidor.py servidor_mcp.py
"""
import asyncio, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.executable, args=[sys.argv[1]])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            for t in tools.tools:
                print("TOOL", t.name, "|", (t.description or "").splitlines()[0], "|", t.input_schema.get("properties"))
            for nome, args in [("calcular", {"expressao": "(12.5*4)/3"}),
                               ("calcular", {"expressao": "__import__('os')"}),
                               ("data_hora_atual", {}),
                               ("dias_entre_datas", {"data_inicial": "2026-11-26", "data_final": "2026-12-25"}),
                               ("dias_entre_datas", {"data_inicial": "26/11/2026", "data_final": "2026-12-25"})]:
                res = await s.call_tool(nome, args)
                txt = " ".join(getattr(c, "text", "") for c in res.content)
                print("CALL", nome, args, "-> isError =", res.is_error if hasattr(res,'is_error') else res.isError, "|", txt[:150])

asyncio.run(main())