def registrar_blueprints(app):
    from .alunos import bp as alunos_bp
    from .assistente import bp as assistente_bp
    from .assistente import bp_whatsapp
    from .auth import bp as auth_bp
    from .clientes import bp as clientes_bp
    from .consumos import bp as consumos_bp
    from .despesas import bp as despesas_bp
    from .esmaltes import bp as esmaltes_bp
    from .financeiro import bp as financeiro_bp
    from .estoque import bp as estoque_bp
    from .fornadas import bp as fornadas_bp
    from .fornos import bp as fornos_bp
    from .main import bp as main_bp
    from .mensalidades import bp as mensalidades_bp
    from .presencas import bp as presencas_bp
    from .produtos import bp as produtos_bp
    from .professores import bp as professores_bp
    from .queimas import bp as queimas_bp
    from .usuarios import bp as usuarios_bp
    from .vendas import bp as vendas_bp

    for bp in (
        auth_bp,
        usuarios_bp,
        main_bp,
        assistente_bp,
        bp_whatsapp,
        financeiro_bp,
        despesas_bp,
        clientes_bp,
        produtos_bp,
        estoque_bp,
        professores_bp,
        alunos_bp,
        mensalidades_bp,
        presencas_bp,
        consumos_bp,
        fornos_bp,
        fornadas_bp,
        queimas_bp,
        esmaltes_bp,
        vendas_bp,
    ):
        app.register_blueprint(bp)
