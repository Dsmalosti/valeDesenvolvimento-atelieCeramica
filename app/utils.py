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


def texto_whatsapp(valor):
    """Mostra *negrito* e _itálico_ (formato do WhatsApp) em HTML, escapando o resto."""
    import re

    from markupsafe import Markup, escape

    html = str(escape(valor or ""))
    html = re.sub(r"\*([^*\n]+)\*", r"<strong>\1</strong>", html)
    html = re.sub(r"(?<![\w])_([^_\n]+)_(?![\w])", r"<em>\1</em>", html)
    return Markup(html)


def hora_local(valor, fuso_horas=-3):
    """Datas são gravadas em UTC; mostra no horário de Brasília (sem horário de verão desde 2019)."""
    from datetime import timedelta

    if not valor:
        return "-"
    return (valor + timedelta(hours=fuso_horas)).strftime("%d/%m %H:%M")


def com_proximo_passo(texto, rotulo, url):
    """Mensagem de sucesso que já oferece o próximo passo (regra do pico-final: terminar bem a tarefa)."""
    from markupsafe import Markup, escape

    return Markup(f'{escape(texto)} <a class="proximo" href="{escape(url)}">{escape(rotulo)} →</a>')


def registrar_filtros(app):
    app.jinja_env.filters["moeda"] = moeda
    app.jinja_env.filters["numero"] = numero
    app.jinja_env.filters["data_br"] = data_br
    app.jinja_env.filters["texto_whatsapp"] = texto_whatsapp
    app.jinja_env.filters["hora_local"] = hora_local
