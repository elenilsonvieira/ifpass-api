"""Rotas de acessos: validação na catraca e consulta do histórico."""
from datetime import date, datetime, time
from flask import current_app, jsonify, request

from app.services import admin, suap
from app.services import catraca as catraca_service
from app.services.historico import registrar_tentativa_acesso, listar_por_matricula
from app.v1 import v1_bp
from app.v1.limite import verificar_limite_do_corpo, verificar_limite_catraca_do_corpo


_TAMANHOS_MATRICULA_VALIDOS = {7, 12}



def _ler_catraca_id():
    """Extrai e normaliza o identificador da catraca do corpo da requisição."""
    corpo = request.get_json(silent=True)

    if not isinstance(corpo, dict):
        return None

    catraca_id = corpo.get("catraca_id")

    if not isinstance(catraca_id, str) or not catraca_id.strip():
        return None

    return catraca_id.strip().upper()


def _ler_matricula():
    """Extrai e valida a matrícula (12 dígitos para aluno ou 7 para servidor)."""
    corpo = request.get_json(silent=True)

    if not isinstance(corpo, dict):
        return None

    matricula = corpo.get("matricula")

    if (
        isinstance(matricula, str)
        and len(matricula) in _TAMANHOS_MATRICULA_VALIDOS
        and matricula.isascii()
        and matricula.isdigit()
    ):
        return matricula

    return None

def _ler_chave_acesso_catraca() -> str | None:
    """Extrai a chave de acesso do cabeçalho HTTP."""

    chave = request.headers.get("X-Chave-Acesso-Catraca")

    if isinstance(chave, str) and chave.strip():
        return chave

    return None

def _verificar_chave_catraca():
    """Devolve a resposta de recusa da chave, ou None se a requisição pode seguir."""
    if not catraca_service.is_chave_acesso_catraca_exigida(current_app.config):
        return None

    chave = _ler_chave_acesso_catraca()

    if chave is None:
        return jsonify({
            "erro": "chave_acesso_catraca_ausente",
            "mensagem": "A chave de acesso da catraca deve ser informada."
        }), 401

    if not catraca_service.is_chave_acesso_catraca_valida(chave, current_app.config):
        return jsonify({
            "erro": "chave_acesso_catraca_invalida",
            "mensagem": "A chave de acesso da catraca é inválida."
        }), 403

    return None


def _decidir_acesso():
    """Decide o resultado final e devolve (corpo, status)."""

    matricula = _ler_matricula()
    if matricula is None:
        return {
            "erro": "matricula_invalida",
            "mensagem": "A matrícula deve conter 12 dígitos (aluno) ou 7 dígitos (servidor)."
        }, 400

    catraca_id = _ler_catraca_id()
    if catraca_id is None:
        return {
            "erro": "catraca_ausente",
            "mensagem": "O identificador da catraca deve ser informado."
        }, 400

    #verifica se catraca existe no banco de dados
    if not catraca_service.is_catraca_cadastrada(catraca_id):
        return {
            "erro": "catraca_nao_cadastrada",
            "mensagem": "A catraca informada não está cadastrada."
        }, 403

    try:
        token = suap.obter_token_servico(current_app.config)

        if len(matricula) == 12:
            aluno = suap.buscar_aluno(
                matricula,
                token,
                current_app.config
            )
            liberado = suap.autorizado(aluno)
        else:
            servidor = suap.buscar_servidor(
                matricula,
                token,
                current_app.config
            )
            liberado = suap.servidor_autorizado(servidor)

    except suap.SuapErro as erro:
        corpo = erro.para_json()

        if erro.codigo == "token_servico_expirado":
            return corpo, 503

        if erro.status_suap in (400, 401):
            return corpo, 401

        if erro.status_suap == 403:
            return corpo, 403

        if erro.status_suap == 429:
            return corpo, 429

        if erro.status_suap is not None and erro.status_suap >= 500:
            return corpo, 503

        if erro.codigo in ("timeout", "erro_conexao"):
            return corpo, 503

        return corpo, 502

    # 4. Verificar autorização
    return {
        "autorizado": liberado
    }, 200


@v1_bp.post("/acessos/validar")
def validar_acesso():
    # A chave (quando configurada) vem antes do limite: quem não a tem recebe
    # 401/403 sem consumir os contadores, para não travar a catraca legítima.
    recusa = _verificar_chave_catraca()
    if recusa is not None:
        return recusa

    bloqueio = verificar_limite_catraca_do_corpo(
        request.remote_addr or "desconhecido",
        request.get_json(silent=True),
    )
    if bloqueio is not None:
        return bloqueio

    corpo, codigo = _decidir_acesso()
    matricula = _ler_matricula()
    catraca_id = _ler_catraca_id()

    detalhes_erro = corpo.get("erro")

    catraca_nome = catraca_id
    campus = None
    catraca_pk = None

    if catraca_id and catraca_id.isascii() and catraca_id.isdigit():
        catraca_cadastrada = catraca_service.buscar_por_id(
            int(catraca_id)
        )

        if catraca_cadastrada is not None:
            catraca_nome = catraca_cadastrada.nome
            campus = catraca_cadastrada.campus
            catraca_pk = str(catraca_cadastrada.id)

    corpo_requisicao = request.get_json(silent=True)

    matricula_informada = (
        corpo_requisicao.get("matricula")
        if isinstance(corpo_requisicao, dict)
        and isinstance(corpo_requisicao.get("matricula"), str)
        else None
    )

    tipo_usuario = (
        "aluno" if matricula and len(matricula) == 12
        else "servidor" if matricula and len(matricula) == 7
        else None
    )

    resultado = (
        "Liberado"
        if codigo == 200 and corpo.get("autorizado") is True
        else "Negado"
    )

    registrar_tentativa_acesso(
        matricula_informada,
        resultado,
        detalhes_erro,
        catraca_pk,
        catraca_nome,
        campus,
        tipo_usuario,
    )

    return jsonify(corpo), codigo


@v1_bp.post("/acessos/historico")
def consultar_historico():
    """Consulta o próprio histórico ou, para administradores, o de outro usuário."""
    corpo = request.get_json(silent=True)

    # O limite vale antes de autenticar no SUAP e também para corpo inválido.
    bloqueio = verificar_limite_do_corpo(request.remote_addr, corpo)
    if bloqueio is not None:
        return bloqueio

    if not isinstance(corpo, dict):
        return jsonify({"erro": "corpo_invalido", "mensagem": "Envie um objeto JSON."}), 400

    matricula = corpo.get("matricula")
    senha = corpo.get("senha")
    matricula_alvo = corpo.get("matricula_alvo")

    try:
        if matricula_alvo is not None:
            # A verificação autentica a pessoa solicitante no SUAP e confirma
            # sua permissão na tabela de administradores.
            admin.verificar_administrador(matricula, senha, current_app.config)
            if not isinstance(matricula_alvo, str) or not auth_matricula_valida(matricula_alvo):
                return jsonify({"erro": "matricula_invalida", "mensagem": "Matrícula alvo inválida."}), 400
            alvo = matricula_alvo
        else:
            usuario = admin.autenticar_usuario_suap(matricula, senha, current_app.config)
            alvo = usuario["matricula"]
    except admin.ErroAdmin as erro:
        return jsonify({"erro": erro.codigo, "mensagem": erro.mensagem}), erro.status_http

    try:
        pagina = int(request.args.get("pagina", "1"))
        por_pagina = int(request.args.get("por_pagina", "20"))
        if pagina < 1 or por_pagina < 1 or por_pagina > 100:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"erro": "paginacao_invalida", "mensagem": "Use pagina >= 1 e por_pagina entre 1 e 100."}), 400

    try:
        data_inicial, data_final, resultado_filtro = _ler_filtros_historico(corpo)
    except ValueError as erro:
        return jsonify({"erro": "filtro_invalido", "mensagem": str(erro)}), 400

    registros, total = listar_por_matricula(
        alvo,
        pagina,
        por_pagina,
        data_inicial=data_inicial,
        data_final=data_final,
        resultado=resultado_filtro,
    )

    # O nome é consultado no SUAP com o token de serviço e nunca persistido.
    nomes = {}
    if registros:
        try:
            token = suap.obter_token_servico(current_app.config)
            for registro in registros:
                matricula_registro = registro["matricula"]
                if matricula_registro in nomes:
                    continue
                if registro["tipo_usuario"] == "aluno" or len(matricula_registro) == 12:
                    pessoa = suap.buscar_aluno(matricula_registro, token, current_app.config)
                else:
                    pessoa = suap.buscar_servidor(matricula_registro, token, current_app.config)
                nomes[matricula_registro] = pessoa.get("nome", "") if pessoa else ""
        except suap.SuapErro as erro:
            status = 503 if erro.codigo in ("timeout", "erro_conexao", "suap_indisponivel", "token_servico_expirado") else 502
            return jsonify({"erro": erro.codigo, "mensagem": "Não foi possível consultar os nomes no SUAP."}), status

    itens = [{
        "horario": item["data_hora"].isoformat() if item["data_hora"] else None,
        "matricula": item["matricula"],
        "nome": nomes.get(item["matricula"], ""),
        "tipo_usuario": item["tipo_usuario"] or ("aluno" if len(item["matricula"]) == 12 else "servidor" if len(item["matricula"]) == 7 else None),
        "campus": item["campus"],
        "catraca": item["catraca"],
        "resultado": item["resultado"],
    } for item in registros]

    return jsonify({
        "data": itens,
        "paginacao": {
            "pagina": pagina,
            "por_pagina": por_pagina,
            "total": total,
            "total_paginas": (total + por_pagina - 1) // por_pagina,
        },
    }), 200


def auth_matricula_valida(matricula):
    return (
        isinstance(matricula, str)
        and len(matricula) in _TAMANHOS_MATRICULA_VALIDOS
        and matricula.isascii()
        and matricula.isdigit()
    )



def _parse_data_filtro(valor, fim_do_dia: bool = False):
    if valor is None:
        return None
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("Informe a data no formato YYYY-MM-DD ou ISO 8601.")
    texto = valor.strip()
    if len(texto) == 10:
        dia = date.fromisoformat(texto)
        return datetime.combine(dia, time.max if fim_do_dia else time.min)
    dt = datetime.fromisoformat(texto)
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt


def _ler_filtros_historico(corpo: dict):
    raw_inicio = request.args.get("data_inicial") if "data_inicial" in request.args else corpo.get("data_inicial")
    raw_fim = request.args.get("data_final") if "data_final" in request.args else corpo.get("data_final")
    raw_resultado = request.args.get("resultado") if "resultado" in request.args else corpo.get("resultado")

    try:
        data_inicial = _parse_data_filtro(raw_inicio, fim_do_dia=False)
        data_final = _parse_data_filtro(raw_fim, fim_do_dia=True)
    except ValueError as erro:
        raise ValueError("Use data_inicial e data_final válidas no formato YYYY-MM-DD ou ISO 8601.") from erro

    if data_inicial is not None and data_final is not None and data_inicial > data_final:
        raise ValueError("data_inicial não pode ser maior que data_final.")

    resultado = None
    if raw_resultado is not None:
        if not isinstance(raw_resultado, str) or not raw_resultado.strip():
            raise ValueError("O filtro resultado deve ser 'liberado' ou 'negado'.")
        normalizado = raw_resultado.strip().casefold()
        if normalizado == "liberado":
            resultado = "Liberado"
        elif normalizado == "negado":
            resultado = "Negado"
        else:
            raise ValueError("O filtro resultado deve ser 'liberado' ou 'negado'.")

    return data_inicial, data_final, resultado
