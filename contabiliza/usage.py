"""Controle local de consumo de API, sem dependências externas.
Não mede o consumo da assinatura ChatGPT. Valores em USD.
Não armazene documentos, prompts, nomes de clientes ou credenciais neste registro.
"""
from decimal import Decimal
from pathlib import Path
import sqlite3
from datetime import datetime, timezone

def amount(value):
    n = Decimal(str(value))
    if not n.is_finite() or n < 0:
        raise ValueError("Valor monetário inválido")
    return n

def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Quantidade de tokens inválida")
    return value

def estimate(input_tokens, output_tokens, cached_tokens, input_rate, output_rate, cache_rate):
    i, o, c = map(count, (input_tokens, output_tokens, cached_tokens))
    if c > i:
        raise ValueError("Tokens em cache excedem tokens de entrada")
    return ((i-c)*amount(input_rate) + o*amount(output_rate) + c*amount(cache_rate))/Decimal(1000000)

class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS usage (
                request_id TEXT PRIMARY KEY, scope TEXT NOT NULL,
                month TEXT NOT NULL, model TEXT NOT NULL,
                input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                cached_tokens INTEGER NOT NULL, cost TEXT NOT NULL,
                recorded_at TEXT NOT NULL)""")
    def total(self, scope, month):
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT cost FROM usage WHERE scope=? AND month=?", (scope,month))
            return sum((Decimal(row[0]) for row in rows),Decimal(0))
    def can_run(self, scope, month, maximum_estimate, budget):
        """Pré-verificação consultiva; não reserva saldo nem bloqueia a API."""
        return self.total(scope, month) + amount(maximum_estimate) <= amount(budget)
    def record(self, request_id, scope, month, model, input_tokens, output_tokens, cached_tokens,
               input_rate, output_rate, cache_rate):
        if not all(isinstance(x,str) and x.strip() for x in (request_id,scope,month,model)):
            raise ValueError("Identificadores obrigatórios")
        datetime.strptime(month,"%Y-%m")
        cost = estimate(input_tokens,output_tokens,cached_tokens,input_rate,output_rate,cache_rate)
        values=(request_id,scope,month,model,input_tokens,output_tokens,cached_tokens,str(cost))
        with sqlite3.connect(self.path) as db:
            prior=db.execute("SELECT request_id,scope,month,model,input_tokens,output_tokens,cached_tokens,cost FROM usage WHERE request_id=?", (request_id,)).fetchone()
            if prior:
                if prior[:-1]!=values[:-1] or Decimal(prior[-1])!=cost:
                    raise ValueError("Identificador repetido com dados divergentes")
                return cost
            db.execute("INSERT INTO usage VALUES (?,?,?,?,?,?,?,?,?)", values+(datetime.now(timezone.utc).isoformat(),))
        return cost
