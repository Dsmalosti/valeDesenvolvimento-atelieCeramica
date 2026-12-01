"""Consumo de materiais pelos alunos, com baixa opcional no estoque.

Quando o consumo está ligado a um material e "baixar do estoque" está marcado, a quantidade sai
do estoque. Ao editar, devolvemos a quantidade antiga e baixamos a nova; ao excluir, devolvemos.
"""
from ..extensions import db
from ..models import Aluno, Material
from ..utils import checkbox, data, decimal, inteiro, texto


def devolver_estoque(consumo):
    if consumo.baixou_estoque and consumo.material:
        consumo.material.quantidade = consumo.material.quantidade + consumo.quantidade
    consumo.baixou_estoque = False


def salvar_consumo(consumo, form):
    devolver_estoque(consumo)

    consumo.aluno_id = inteiro(form, "aluno_id")
    if not consumo.aluno_id or not db.session.get(Aluno, consumo.aluno_id):
        raise ValueError("Selecione o aluno.")
    consumo.data = data(form, "data")
    if not consumo.data:
        raise ValueError("Informe a data.")

    material_id = inteiro(form, "material_id")
    material = db.session.get(Material, material_id) if material_id else None
    consumo.material_id = material.id if material else None
    consumo.material = material

    consumo.descricao = texto(form, "descricao") or (material.nome if material else None)
    if not consumo.descricao:
        raise ValueError("Escolha um material ou descreva o consumo (ex.: queima de 3 peças).")
    consumo.quantidade = decimal(form, "quantidade")
    if consumo.quantidade is None or consumo.quantidade <= 0:
        raise ValueError("Informe a quantidade.")
    consumo.unidade = texto(form, "unidade") or (material.unidade if material else "un")
    consumo.valor_unitario = decimal(form, "valor_unitario", 0)
    if consumo.valor_unitario < 0:
        raise ValueError("O valor não pode ser negativo.")
    consumo.observacoes = texto(form, "observacoes")

    if material and checkbox(form, "baixar_estoque"):
        if material.quantidade < consumo.quantidade:
            raise ValueError(
                f"Estoque insuficiente de {material.nome}: disponível {material.quantidade} {material.unidade}. "
                "Desmarque 'baixar do estoque' se quiser lançar mesmo assim."
            )
        material.quantidade = material.quantidade - consumo.quantidade
        consumo.baixou_estoque = True
