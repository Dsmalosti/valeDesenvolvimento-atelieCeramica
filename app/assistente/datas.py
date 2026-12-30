"""Datas no horário de Brasília e leitura de datas escritas pela IA ou pelo usuário."""
import re
from datetime import date, datetime, timedelta

FUSO_HORAS = -3  # Brasília, sem horário de verão desde 2019
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def hoje():
    """O servidor (Render) roda em UTC; à noite no Brasil já seria 'amanhã' lá."""
    return (datetime.utcnow() + timedelta(hours=FUSO_HORAS)).date()


def descrever(d):
    return f"{d:%d/%m/%Y} ({DIAS_SEMANA[d.weekday()]})"


def ler_data(valor, padrao=None):
    """Aceita 2026-12-03, 03/12/2026, 03/12, hoje, ontem, anteontem. Devolve date ou o padrão."""
    if valor in (None, ""):
        return padrao
    if isinstance(valor, date):
        return valor
    t = str(valor).strip().lower()
    base = hoje()
    if t == "hoje":
        return base
    if t == "ontem":
        return base - timedelta(days=1)
    if t == "anteontem":
        return base - timedelta(days=2)
    if t == "amanha" or t == "amanhã":
        return base + timedelta(days=1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
    if m:
        ano = int(m.group(3)) if m.group(3) else base.year
        if ano < 100:
            ano += 2000
        return date(ano, int(m.group(2)), int(m.group(1)))
    raise ValueError(f"Não entendi a data '{valor}'. Use dia/mês/ano.")


def ler_mes(valor):
    """'2026-11', '11/2026', 'novembro' (deste ano) → date(2026, 11, 1). Vazio → None."""
    if valor in (None, ""):
        return None
    t = str(valor).strip().lower()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), 1)
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", t)
    if m:
        return date(int(m.group(2)), int(m.group(1)), 1)
    for i, nome in enumerate(MESES, 1):
        if t.startswith(nome[:3]):
            return date(hoje().year, i, 1)
    raise ValueError(f"Não entendi o mês '{valor}'. Use mês/ano, ex.: 11/2026.")
