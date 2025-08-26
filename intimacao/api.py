import os
import json
import logging
import requests
from typing import Any, Dict, List, Optional, Tuple

try:
    # Import local LLM processor when disponível
    from .intimacao_llm import processar_intimacao_llm
except Exception:  # Mantém compatível mesmo sem openai instalado
    processar_intimacao_llm = None  # type: ignore

logger = logging.getLogger(__name__)

def _bool_env(name: str, default: bool = True) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return str(raw).strip().lower() not in {"0", "false", "no", "off"}


def _extrair_lista_itens(dados: Any) -> List[Dict[str, Any]]:
    if isinstance(dados, list):
        return dados  # já é lista de itens
    if isinstance(dados, dict):
        # Tentativas comuns
        for chave in ("items", "data", "content", "results", "comunicacoes", "comunicacoesList"):
            valor = dados.get(chave)
            if isinstance(valor, list):
                return valor
        # Primeira lista encontrada em qualquer valor
        for valor in dados.values():
            if isinstance(valor, list):
                return valor
    return []

def _normalizar_oab_numero(valor: Any) -> str:
    try:
        s = str(valor)
    except Exception:
        return ""
    # remove tudo que não for dígito
    return "".join([c for c in s if c.isdigit()])

def _filtrar_por_oab(itens: List[Dict[str, Any]], numero_oab: str, uf_oab: Optional[str]) -> List[Dict[str, Any]]:
    if not itens:
        return itens
    numero_ref = _normalizar_oab_numero(numero_oab)
    uf_ref = (uf_oab or "").strip().upper()
    chaves_num = ["numeroOab", "oab", "advogadoOab", "oabNumero", "numero_oab"]
    chaves_uf = ["ufOab", "uf", "advogadoUf", "oabUf", "uf_oab"]
    filtrados: List[Dict[str, Any]] = []
    for item in itens:
        if not isinstance(item, dict):
            filtrados.append(item)
            continue
        # tenta extrair numero e uf do item
        num = None
        for k in chaves_num:
            if k in item and item[k] not in (None, ""):
                num = _normalizar_oab_numero(item[k])
                break
        uf = None
        for k in chaves_uf:
            if k in item and item[k] not in (None, ""):
                try:
                    uf = str(item[k]).strip().upper()
                except Exception:
                    uf = None
                break
        # regra: se vierem ambos, ambos devem casar; se vier só numero, casa numero; se vier só uf, casa uf
        ok = True
        if num:
            ok = ok and (num == numero_ref)
        if uf_ref and uf:
            ok = ok and (uf == uf_ref)
        if ok:
            filtrados.append(item)
    if len(filtrados) != len(itens):
        logger.info("Filtro local OAB/UF aplicado: %s -> %s itens", len(itens), len(filtrados))
    return filtrados


def buscar_intimacoes(numero_oab, uf_oab, data_inicio=None, data_fim=None, raise_on_error=False):
    """Busca intimações no serviço configurado via ambiente.

    Modos suportados:
    - PROXY (default): GET em `INTIMACOES_API_URL` com params.
    - PJE: POST em `PJE_COMUNICA_URL` com Bearer `PJE_COMUNICA_TOKEN`.

    Retorna uma lista (eventualmente vazia) e não lança exceção por padrão.
    """

    mode = os.getenv("INTIMACOES_API_MODE", "PJE").strip().upper()
    verify_ssl = _bool_env("INTIMACOES_VERIFY_SSL", True)

    try:
        if mode == "PJE":
            # Conforme Swagger: GET /api/v1/comunicacao com filtros na query string
            url = os.getenv("PJE_COMUNICA_URL", "https://comunicaapi.pje.jus.br/api/v1/comunicacao")
            token = os.getenv("PJE_COMUNICA_TOKEN", "").strip()
            headers: Dict[str, str] = {}
            if token:
                headers["Authorization"] = f"Bearer {token}"

            params_qs: Dict[str, Any] = {"numeroOab": numero_oab}
            if uf_oab:
                params_qs["ufOab"] = uf_oab
            if data_inicio:
                params_qs["dataInicio"] = data_inicio
            if data_fim:
                params_qs["dataFim"] = data_fim

            # Itens por pagina conforme nota do Swagger (<=5)
            itens_por_pagina = os.getenv("PJE_ITENS_POR_PAGINA")
            if itens_por_pagina:
                try:
                    ipp = int(itens_por_pagina)
                    if ipp > 0:
                        params_qs["itensPorPagina"] = min(ipp, 5)
                except ValueError:
                    pass

            # Parâmetros extras opcionais via ENV (JSON)
            extra_params = os.getenv("PJE_COMUNICA_EXTRA_PARAMS") or os.getenv("PJE_COMUNICA_EXTRA_JSON")
            if extra_params:
                try:
                    params_qs.update(json.loads(extra_params))
                except Exception:
                    logger.warning("PJE_COMUNICA_EXTRA_PARAMS inválido. Ignorando merge adicional.")

            # Proxies e timeout
            proxies: Dict[str, str] = {}
            if os.getenv("INTIMACOES_HTTP_PROXY"):
                proxies["http"] = os.getenv("INTIMACOES_HTTP_PROXY")  # type: ignore
            if os.getenv("INTIMACOES_HTTPS_PROXY"):
                proxies["https"] = os.getenv("INTIMACOES_HTTPS_PROXY")  # type: ignore
            timeout_connect = float(os.getenv("INTIMACOES_TIMEOUT_CONNECT", "10"))
            timeout_read = float(os.getenv("INTIMACOES_TIMEOUT_READ", "30"))

            logger.info(
                "GET %s (PJE) - params: numeroOab=%s, ufOab=%s, dataInicio=%s, dataFim=%s",
                url,
                str(numero_oab)[:6]+"***",
                uf_oab,
                data_inicio,
                data_fim,
            )

            # Usar Session para respeitar proxies do sistema e performance
            session = requests.Session()
            response = session.get(
                url,
                params=params_qs,
                headers=headers or None,
                timeout=(timeout_connect, timeout_read),
                verify=verify_ssl,
                proxies=proxies or None,
                allow_redirects=True,
            )
        else:
            url = os.getenv("INTIMACOES_API_URL", "http://69.62.99.13:5001/intimacoes")
            method = os.getenv("INTIMACOES_HTTP_METHOD", "GET").strip().upper()
            params = {"numeroOab": numero_oab, "ufOab": uf_oab}
            if data_inicio:
                params["dataInicio"] = data_inicio
            if data_fim:
                params["dataFim"] = data_fim

            headers = {}
            headers_env = os.getenv("INTIMACOES_HTTP_HEADERS")
            if headers_env:
                try:
                    headers.update(json.loads(headers_env))
                except Exception:
                    logger.warning("INTIMACOES_HTTP_HEADERS inválido. Esperado JSON.")

            # Config de proxies e ambiente
            ignore_sys_proxies = _bool_env("INTIMACOES_IGNORE_SYSTEM_PROXIES", False)
            proxies_cfg: Optional[Dict[str, str]] = None
            if ignore_sys_proxies:
                proxies_cfg = {}  # desabilita completamente
            else:
                # Permite override explícito por env
                http_proxy = os.getenv("INTIMACOES_HTTP_PROXY")
                https_proxy = os.getenv("INTIMACOES_HTTPS_PROXY")
                if http_proxy or https_proxy:
                    proxies_cfg = {}
                    if http_proxy:
                        proxies_cfg["http"] = http_proxy
                    if https_proxy:
                        proxies_cfg["https"] = https_proxy

            timeout_connect = float(os.getenv("INTIMACOES_TIMEOUT_CONNECT", "10"))
            timeout_read = float(os.getenv("INTIMACOES_TIMEOUT_READ", "20"))

            logger.info("%s %s (PROXY) - params: numeroOab=%s, ufOab=%s, dataInicio=%s, dataFim=%s",
                        method, url, str(numero_oab)[:6]+"***", uf_oab, data_inicio, data_fim)

            # Usar Session para poder ignorar proxies do sistema via trust_env
            session = requests.Session()
            if ignore_sys_proxies:
                session.trust_env = False

            if method == "POST":
                response = session.post(
                    url,
                    json=params,
                    headers=headers or None,
                    timeout=(timeout_connect, timeout_read),
                    verify=verify_ssl,
                    proxies=proxies_cfg,
                )
            else:
                # Caminho que replica exatamente o GET simples que você usava
                response = session.get(
                    url,
                    params=params,
                    headers=headers or None,
                    timeout=(timeout_connect, timeout_read),
                    verify=verify_ssl,
                    proxies=proxies_cfg,
                    allow_redirects=True,
                )
    except requests.RequestException as exc:
        logger.error("Erro de rede ao buscar intimações: %s", str(exc))
        if raise_on_error:
            raise
        return []

    if response.status_code in (200, 201):
        try:
            dados = response.json()
        except ValueError:
            logger.error("Resposta %s não é JSON válido: %s", response.status_code, response.text[:500])
            if raise_on_error:
                raise ValueError("Resposta não é JSON válido")
            return []
        itens = _extrair_lista_itens(dados)
        # Filtro local complementar por OAB/UF, caso a API retorne itens mistos
        try:
            itens = _filtrar_por_oab(itens, numero_oab, uf_oab)
        except Exception:
            pass
        return itens

    logger.warning(
        "Erro ao buscar intimações: %s %s",
        response.status_code,
        response.text[:500] if response.text else "<sem corpo>"
    )
    if raise_on_error:
        raise RuntimeError(f"HTTP {response.status_code} ao buscar intimações")
    return []

def _extrair_texto_conteudo(item: Dict[str, Any]) -> Optional[str]:
    """Tenta extrair o conteúdo textual principal da intimação a partir de várias chaves possíveis."""
    possiveis_chaves = [
        "conteudo",
        "texto",
        "mensagem",
        "descricao",
        "resumo",
        "teor",
        "detalhes",
    ]
    for chave in possiveis_chaves:
        valor = item.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    # Algumas APIs retornam arrays de trechos
    for chave in possiveis_chaves:
        valor = item.get(chave)
        if isinstance(valor, list):
            partes = [str(p).strip() for p in valor if p]
            if partes:
                return "\n".join(partes)
    return None

def _extrair_campos(item: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Extrai campos relevantes com tolerância a variação de nomes de chaves."""
    mapa_chaves = {
        "numero_processo": ["numero_processo", "numeroProcesso", "processo", "numero"],
        "vara": ["vara", "varaProcesso"],
        "comarca": ["comarca", "comarcaProcesso"],
        "tribunal": ["tribunal", "tj"],
        "partes": ["partes", "partesEnvolvidas", "partes_envolvidas"],
        "data_intimacao": ["data_intimacao", "dataIntimacao", "data"],
    }
    dados: Dict[str, Any] = {}
    for destino, candidatos in mapa_chaves.items():
        for chave in candidatos:
            if chave in item and item[chave] not in (None, ""):
                dados[destino] = item[chave]
                break

    conteudo = _extrair_texto_conteudo(item)
    return conteudo or "", dados

def buscar_e_resumir_intimacoes(
    numero_oab: str,
    uf_oab: str,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    limitar: Optional[int] = None,
    processar_com_llm: bool = True,
    raise_on_error: bool = False,
) -> List[Dict[str, Any]]:
    """Busca as intimações e, opcionalmente, processa cada uma com a LLM.

    Retorna uma lista de resultados no formato:
    {
        "item": <intimacao_original>,
        "erro": <str|None>,
        "resultado_llm": <dict|None>
    }
    """
    itens = buscar_intimacoes(
        numero_oab=numero_oab,
        uf_oab=uf_oab,
        data_inicio=data_inicio,
        data_fim=data_fim,
        raise_on_error=raise_on_error,
    )

    if limitar is not None and limitar >= 0:
        itens = itens[:limitar]

    resultados: List[Dict[str, Any]] = []

    if not processar_com_llm:
        for item in itens:
            resultados.append({"item": item, "erro": None, "resultado_llm": None})
        return resultados

    if processar_intimacao_llm is None:
        logger.warning("processar_intimacao_llm indisponível. Instalou dependências e configurou OPENAI_API_KEY?")
        for item in itens:
            resultados.append({
                "item": item,
                "erro": "LLM indisponível",
                "resultado_llm": None,
            })
        return resultados

    for idx, item in enumerate(itens, start=1):
        try:
            conteudo, meta = _extrair_campos(item if isinstance(item, dict) else {})
            if not conteudo:
                resultados.append({
                    "item": item,
                    "erro": "Sem conteúdo textual para processar",
                    "resultado_llm": None,
                })
                continue

            res = processar_intimacao_llm(
                conteudo=conteudo,
                numero_processo=str(meta.get("numero_processo", "")),
                vara=meta.get("vara"),
                comarca=meta.get("comarca"),
                tribunal=meta.get("tribunal"),
                partes=meta.get("partes"),
                data_intimacao=meta.get("data_intimacao"),
            )

            resultados.append({
                "item": item,
                "erro": None if res.get("sucesso") else res.get("erro") or "Falha no processamento",
                "resultado_llm": res if res.get("sucesso") else None,
            })
        except Exception as exc:
            logger.exception("Erro ao processar intimação %s: %s", idx, str(exc))
            resultados.append({
                "item": item,
                "erro": str(exc),
                "resultado_llm": None,
            })

    return resultados

if __name__ == "__main__":
    import argparse
    from datetime import datetime, date

    def normalizar_data(valor):
        if not valor:
            return None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(valor, fmt).strftime("%Y-%m-%d")
            except ValueError:
                pass
        raise SystemExit("Data inválida. Use YYYY-MM-DD ou DD/MM/YYYY")

    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Buscar e (opcionalmente) resumir intimações")
    parser.add_argument("--numero", default=os.getenv("OAB_NUMERO"))
    parser.add_argument("--uf", default=os.getenv("OAB_UF"))
    parser.add_argument("--inicio", default=os.getenv("DATA_INICIO"))
    parser.add_argument("--fim", default=os.getenv("DATA_FIM"))
    parser.add_argument("--limite", type=int, default=int(os.getenv("LIMITE_INTIMACOES", "5")))
    parser.add_argument("--semlLM", dest="sem_llm", action="store_true")
    args = parser.parse_args()

    numero = args.numero or input("Informe o número da OAB (somente dígitos): ").strip()
    uf = (args.uf or input("Informe a UF da OAB (ex: SP): ").strip()).upper()
    data_inicio = normalizar_data(args.inicio) if args.inicio else None
    data_fim = normalizar_data(args.fim) if args.fim else None

    if not data_inicio:
        entrada = input("Informe a data de início (YYYY-MM-DD ou DD/MM/YYYY) [Enter para pular]: ").strip()
        if entrada:
            data_inicio = normalizar_data(entrada)

    if not data_fim:
        entrada = input("Informe a data de fim (YYYY-MM-DD ou DD/MM/YYYY) [Enter para pular]: ").strip()
        if entrada:
            data_fim = normalizar_data(entrada)

    if data_inicio and data_fim and data_inicio > data_fim:
        print("Atenção: data de início é posterior à data de fim. Invertendo o intervalo.")
        data_inicio, data_fim = data_fim, data_inicio
    limite = args.limite

    print("Buscando intimações...")
    itens = buscar_e_resumir_intimacoes(
        numero_oab=numero,
        uf_oab=uf,
        data_inicio=data_inicio,
        data_fim=data_fim,
        limitar=limite,
        processar_com_llm=not args.sem_llm,
    )
    print(f"Encontradas {len(itens)} intimações.")
    for i, registro in enumerate(itens, start=1):
        status = "OK" if registro.get("resultado_llm") or args.sem_llm else f"ERRO: {registro.get('erro')}"
        print(f"[{i}] {status}")

    # Exibir detalhes e salvar Markdown
    try:
        # Exibição detalhada no terminal
        for idx, reg in enumerate(itens, start=1):
            print(f"=== Intimação {idx} ===")
            resultado_llm = reg.get("resultado_llm")
            if resultado_llm and resultado_llm.get("dados_estruturados"):
                dados = resultado_llm["dados_estruturados"]
                from json import dumps as _dumps
                print(_dumps(dados, ensure_ascii=False, indent=2))
            elif resultado_llm and resultado_llm.get("resumo_llm"):
                print(resultado_llm.get("resumo_llm"))
            else:
                print(f"[ERRO] {reg.get('erro')}")
            print()

        # Geração de Markdown
        saida_dir = os.getenv("SAIDA_MD_DIR", "saidas").strip() or "saidas"
        os.makedirs(saida_dir, exist_ok=True)

        def _escolher_data_para_arquivo(di: Optional[str], df: Optional[str]) -> date:
            if di and df and di == df:
                for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                    try:
                        return datetime.strptime(di, fmt).date()
                    except ValueError:
                        pass
            return date.today()

        data_ref = _escolher_data_para_arquivo(data_inicio, data_fim)
        nome_arquivo = f"intimacoes_{data_ref.strftime('%Y-%m-%d')}.md"
        caminho_md = os.path.join(saida_dir, nome_arquivo)

        linhas: List[str] = []
        linhas.append(f"# Intimações - {data_ref.strftime('%d/%m/%Y')}")
        linhas.append("")
        if not itens:
            linhas.append("Nenhuma intimação encontrada.")
        else:
            for idx, reg in enumerate(itens, start=1):
                linhas.append(f"## Intimação {idx}")
                resultado_llm = reg.get("resultado_llm")
                if resultado_llm and resultado_llm.get("dados_estruturados"):
                    dados = resultado_llm["dados_estruturados"]
                    numero_proc = dados.get("numero_processo") or "-"
                    partes = dados.get("partes_envolvidas") or []
                    resumo = dados.get("conteudo_intimacao") or ""
                    analise = dados.get("analise_orientacao") or {}
                    prazos = dados.get("prazos") or []

                    linhas.append(f"- **Número do processo**: {numero_proc}")
                    if partes:
                        linhas.append("- **Partes envolvidas**:")
                        for p in partes:
                            linhas.append(f"  - {p}")
                    if analise:
                        tipo = analise.get("tipo_intimacao") or "-"
                        prioridade = analise.get("nivel_prioridade") or "-"
                        comentario = analise.get("comentario") or ""
                        linhas.append(f"- **Tipo**: {tipo}")
                        linhas.append(f"- **Prioridade**: {prioridade}")
                        if comentario:
                            linhas.append(f"- **Análise/Orientação**: {comentario}")
                    if resumo:
                        linhas.append("- **Resumo**:")
                        linhas.append(f"  {resumo}")
                    if prazos:
                        linhas.append("- **Prazos**:")
                        for prazo in prazos:
                            desc = prazo.get("descricao") or ""
                            limite = prazo.get("data_limite") or ""
                            obs = prazo.get("observacao") or ""
                            linhas.append(f"  - {desc} | Limite: {limite} {'| ' + obs if obs else ''}")
                elif resultado_llm and resultado_llm.get("resumo_llm"):
                    linhas.append("- **Resumo (LLM)**:")
                    linhas.append(f"  {resultado_llm.get('resumo_llm')}")
                else:
                    erro = reg.get("erro") or "Sem dados da LLM"
                    linhas.append(f"- **Erro**: {erro}")
                linhas.append("")

        with open(caminho_md, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas))

        print(f"Arquivo Markdown gerado em: {caminho_md}")
    except Exception as exc:
        print(f"[AVISO] Falha ao gerar arquivo Markdown: {exc}")
