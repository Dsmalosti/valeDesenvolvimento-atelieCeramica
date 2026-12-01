"""Funções auxiliares para ler formulários e formatar valores."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def texto(form, campo):
    valor = (form.get(campo) or "").strip()
    return valor or None


def decimal(form, campo, padrao=None):
    """Aceita '1.234,56', '1234,56' ou '1234.56'."""
    valor = (form.get(campo) or "").strip()
    if not valor:
        return padrao
    if "," in valor:
        valor = valor.replace(".", "").replace(",", ".")
    try:
        return Decimal(valor)
    except InvalidOperation:
        raise ValueError(f"Valor inválido no campo '{campo}': {form.get(campo)}")


def inteiro(form, campo, padrao=None):
    valor = (form.get(campo) or "").strip()
    if not valor:
        return padrao
    try:
        return int(valor)
    except ValueError:
        raise ValueError(f"Número inválido no campo '{campo}': {valor}")


def data(form, campo, padrao=None):
    valor = (form.get(campo) or "").strip()
    if not valor:
        return padrao
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"Data inválida no campo '{campo}': {valor}")


def checkbox(form, campo):
    return form.get(campo) in ("on", "1", "true")


def moeda(valor):
    if valor is None:
        return "R$ 0,00"
    texto_valor = f"{Decimal(valor):,.2f}"
    return "R$ " + texto_valor.replace(",", "X").replace(".", ",").replace("X", ".")


def numero(valor, casas=2):
    if valor is None:
        return "-"
    texto_valor = f"{Decimal(valor):,.{casas}f}"
    return texto_valor.replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(valor):
    if not valor:
        return "-"
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def registrar_filtros(app):
    app.jinja_env.filters["moeda"] = moeda
    app.jinja_env.filters["numero"] = numero
    app.jinja_env.filters["data_br"] = data_br
