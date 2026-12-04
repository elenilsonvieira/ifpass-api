"""Casos de uso e controle de acesso de administradores."""

from functools import wraps

from flask import current_app, g, jsonify, request

from app.db import get_db_connection
from app.services import auth, suap
from app.v1.limite import verificar_limite_do_corpo


class ErroAdmin(Exception):
    """Erro de autenticação ou autorização nas rotas administrativas."""

    def __init__(self, codigo: str, mensagem: str, status_http: int):
        self.codigo = codigo
        self.mensagem = mensagem
        self.status_http = status_http
        super().__init__(mensagem)


def _traduzir_erro_suap(erro: suap.SuapErro) -> ErroAdmin:
    if erro.codigo == "autenticacao_recusada" or erro.status_suap in (400, 401):
        return ErroAdmin("credenciais_invalidas", "Matrícula ou senha inválida.", 401)
    if erro.status_suap == 403:
        return ErroAdmin("acesso_negado", "O SUAP não permitiu consultar os dados deste usuário.", 403)
    if erro.status_suap == 429 or erro.codigo == "limite_requisicoes":
        return ErroAdmin("limite_requisicoes", "O SUAP recebeu muitas requisições. Tente novamente mais tarde.", 429)
    if erro.codigo in ("timeout", "erro_conexao", "suap_indisponivel", "token_servico_expirado") or (
        erro.status_suap is not None and erro.status_suap >= 500
    ):
        return ErroAdmin("suap_indisponivel", "Não foi possível comunicar com o SUAP. Tente novamente mais tarde.", 503)
    return ErroAdmin("falha_suap", "Não foi possível concluir a validação no SUAP.", 502)


def autenticar_usuario_suap(matricula: str, senha: str, config) -> dict:
    """Autentica aluno ou servidor no SUAP por matrícula e senha e verifica vínculo ativo."""
    if not auth.validar_credenciais(matricula, senha):
        raise ErroAdmin(
            "credenciais_invalidas",
            "Informe uma matrícula de 12 dígitos (aluno) ou 7 dígitos (servidor) e uma senha.",
            400,
        )

    try:
        tokens = suap.autenticar(matricula, senha, config)
        access_token = tokens["access"]

        if len(matricula) == 12:
            dados = suap.buscar_aluno(matricula, access_token, config)
            ativo = suap.autorizado(dados)
            tipo = "aluno"
        else:
            dados = suap.buscar_servidor(matricula, access_token, config)
            ativo = suap.servidor_autorizado(dados)
            tipo = "servidor"
    except suap.SuapErro as erro:
        raise _traduzir_erro_suap(erro) from erro

    if dados is None or not ativo:
        raise ErroAdmin(
            "vinculo_inativo",
            "Apenas alunos ou servidores com vínculo ativo podem acessar esta funcionalidade.",
            403,
        )

    return {
        "matricula": str(dados.get("matricula", matricula)).strip(),
        "nome": str(dados.get("nome") or "").strip(),
        "tipo": tipo,
    }


def eh_administrador(matricula: str) -> bool:
    """Consulta no PostgreSQL se a matrícula está cadastrada como administradora."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM administradores WHERE matricula = %s",
            (matricula,),
        )
        return cursor.fetchone() is not None
    finally:
        conn.close()


def verificar_administrador(matricula: str, senha: str, config) -> dict:
    """Valida credenciais no SUAP, vínculo ativo e permissão na tabela de administradores."""
    usuario = autenticar_usuario_suap(matricula, senha, config)

    if not eh_administrador(usuario["matricula"]):
        raise ErroAdmin(
            "acesso_negado",
            "Acesso restrito a administradores.",
            403,
        )

    return usuario


def _consultar_usuario_ativo_por_servico(matricula_alvo: str, config) -> dict:
    """Consulta o perfil do candidato a administrador no SUAP usando o token de serviço."""
    try:
        token_servico = suap.obter_token_servico(config)

        if len(matricula_alvo) == 12:
            dados = suap.buscar_aluno(matricula_alvo, token_servico, config)
            ativo = suap.autorizado(dados)
            tipo = "aluno"
        else:
            dados = suap.buscar_servidor(matricula_alvo, token_servico, config)
            ativo = suap.servidor_autorizado(dados)
            tipo = "servidor"
    except suap.SuapErro as erro:
        raise _traduzir_erro_suap(erro) from erro

    if dados is None or not ativo:
        raise ErroAdmin(
            "vinculo_inativo",
            "Apenas alunos ou servidores com vínculo ativo podem ser administradores.",
            403,
        )

    return {
        "matricula": str(dados.get("matricula", matricula_alvo)).strip(),
        "nome": str(dados.get("nome") or "").strip(),
        "tipo": tipo,
    }


def cadastrar_administrador(
    matricula_admin: str,
    senha_admin: str,
    nova_matricula: str,
    config,
) -> dict:
    """Cadastra um novo administrador após validar o solicitante e o vínculo do indicado."""
    solicitante = verificar_administrador(matricula_admin, senha_admin, config)

    if not auth.validar_matricula(nova_matricula):
        raise ErroAdmin(
            "matricula_invalida",
            "A matrícula do novo administrador deve conter 12 dígitos (aluno) ou 7 dígitos (servidor).",
            400,
        )

    if eh_administrador(nova_matricula):
        raise ErroAdmin(
            "administrador_existente",
            "Esta matrícula já está cadastrada como administradora.",
            409,
        )

    novo_admin = _consultar_usuario_ativo_por_servico(nova_matricula, config)

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO administradores (matricula, criado_por)
            VALUES (%s, %s)
        """, (novo_admin["matricula"], solicitante["matricula"]))
        conn.commit()
    finally:
        conn.close()

    return novo_admin


def revogar_administrador(
    matricula_admin: str,
    senha_admin: str,
    matricula_alvo: str,
    config,
) -> None:
    """Revoga a permissão de outro administrador, impedindo auto-remoção."""
    solicitante = verificar_administrador(matricula_admin, senha_admin, config)

    if not auth.validar_matricula(matricula_alvo):
        raise ErroAdmin(
            "matricula_invalida",
            "A matrícula informada deve conter 12 dígitos (aluno) ou 7 dígitos (servidor).",
            400,
        )

    if solicitante["matricula"] == matricula_alvo.strip():
        raise ErroAdmin(
            "auto_revogacao_proibida",
            "Um administrador não pode revogar a si mesmo.",
            403,
        )

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM administradores WHERE matricula = %s",
            (matricula_alvo.strip(),),
        )
        removidos = cursor.rowcount
        conn.commit()
    finally:
        conn.close()

    if removidos == 0:
        raise ErroAdmin(
            "administrador_nao_encontrado",
            "Administrador não encontrado.",
            404,
        )


def exigir_administrador(funcao):
    """Decorator reutilizável para proteger rotas que exigem matrícula e senha de administrador."""

    @wraps(funcao)
    def wrapper(*args, **kwargs):
        corpo = request.get_json(silent=True)
        bloqueio = verificar_limite_do_corpo(request.remote_addr, corpo)
        if bloqueio is not None:
            return bloqueio

        if not isinstance(corpo, dict):
            return jsonify({
                "erro": "corpo_invalido",
                "mensagem": "Envie um objeto JSON.",
            }), 400

        matricula = corpo.get("matricula")
        senha = corpo.get("senha")

        try:
            g.admin_atual = verificar_administrador(matricula, senha, current_app.config)
        except ErroAdmin as erro:
            return jsonify({
                "erro": erro.codigo,
                "mensagem": erro.mensagem,
            }), erro.status_http

        return funcao(*args, **kwargs)

    return wrapper