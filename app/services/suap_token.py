"""Gerencia o token de serviço do SUAP exclusivamente em memória."""

import logging
import threading
import time

import jwt
import requests

logger = logging.getLogger(__name__)


class TokenServicoExpirado(Exception):
    """Token de serviço ausente, inválido ou sem possibilidade de renovação."""


class SuapTokenManager:
    def __init__(self, config):
        self._config = config
        self._access_token = None
        self._refresh_token = (config.get("SUAP_REFRESH_TOKEN") or "").strip() or None
        self._access_timeout = None
        self._margem_expiracao = int(config.get("SUAP_TOKEN_MARGEM_SEGUNDOS", 30))
        self._lock = threading.RLock()

        access = (config.get("SUAP_TOKEN") or "").strip()
        if access:
            self._access_token = access
            try:
                self._access_timeout = self._calcular_expiracao(access)
            except TokenServicoExpirado:
                # O access pode já ter vencido; ainda podemos renová-lo pelo refresh.
                self._access_timeout = 0

    def _calcular_expiracao(self, token):
        try:
            payload = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
            )
            exp = payload.get("exp")
            if exp is None:
                raise ValueError("JWT sem campo exp")
            restante = float(exp) - time.time()
            if restante <= 0:
                raise ValueError("JWT expirado")
            return time.monotonic() + restante
        except (jwt.PyJWTError, TypeError, ValueError) as erro:
            raise TokenServicoExpirado("O token JWT do SUAP é inválido ou está expirado.") from erro

    def medir_validade(self, token):
        """Retorna os segundos restantes de validade do JWT informado."""
        return max(0.0, self._calcular_expiracao(token) - time.monotonic())

    def verificar_token(self):
        return self._access_valido()

    def renovar_token(self):
        with self._lock:
            return self._renovar_com_refresh()

    def _access_valido(self):
        return bool(
            self._access_token
            and self._access_timeout
            and time.monotonic() < self._access_timeout - self._margem_expiracao
        )

    def _renovar_com_refresh(self):
        if not self._refresh_token:
            raise TokenServicoExpirado(
                "O access token expirou e SUAP_REFRESH_TOKEN não está configurado."
            )

        base = self._config["SUAP_BASE_URL"].rstrip("/")
        url = self._config.get("SUAP_REFRESH_URL") or f"{base}/jwt/refresh_token/"
        try:
            response = requests.post(
                url,
                json={"refresh": self._refresh_token},
                timeout=self._config["SUAP_TIMEOUT_SEGUNDOS"],
            )
        except requests.exceptions.RequestException:
            # Não apagar o refresh em falhas transitórias de rede.
            raise

        if response.status_code in (400, 401, 403):
            self._access_token = None
            self._access_timeout = None
            raise TokenServicoExpirado("O SUAP recusou o refresh token; é necessária uma nova credencial de serviço.")
        if response.status_code == 429:
            response.raise_for_status()
        response.raise_for_status()

        try:
            data = response.json()
        except ValueError as erro:
            raise TokenServicoExpirado("O SUAP retornou uma resposta inválida ao renovar o token.") from erro

        access = data.get("access") if isinstance(data, dict) else None
        if not isinstance(access, str) or not access:
            raise TokenServicoExpirado("A resposta de renovação não contém um access token.")

        refresh = data.get("refresh") or self._refresh_token
        # Só atualiza o estado depois de validar o access recebido.
        expiry = self._calcular_expiracao(access)
        self._access_token = access
        self._access_timeout = expiry
        self._refresh_token = refresh
        return access

    def obter_token_servico(self):
        with self._lock:
            if self._access_valido():
                return self._access_token
            if not self._access_token and not self._refresh_token:
                raise TokenServicoExpirado("SUAP_TOKEN e SUAP_REFRESH_TOKEN não estão configurados.")
            return self._renovar_com_refresh()

    def invalidar_token(self):
        with self._lock:
            self._access_token = None
            self._access_timeout = None
