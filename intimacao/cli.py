import os
import json
import logging
import argparse
from datetime import datetime, date
from typing import Optional, List, Dict, Any

from .api import buscar_e_resumir_intimacoes


def _normalizar_data(valor: Optional[str]) -> Optional[str]:
    if not valor:
        return None
    valor = valor.strip()
    formatos = ["%Y-%m-%d", "%d/%m/%Y"]
    for fmt in formatos:
        try:
            dt = datetime.strptime(valor, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError("Data inválida. Use YYYY-MM-DD ou DD/MM/YYYY")


def main() -> None:
    logging.basicConfig(level=logging.INFO)

    parser = argparse.ArgumentParser(description="Buscar e resumir intimações")
    parser.add_argument("--numero", dest="numero", default=os.getenv("OAB_NUMERO"))
    parser.add_argument("--uf", dest="uf", default=os.getenv("OAB_UF"))
    parser.add_argument("--inicio", dest="data_inicio", default=os.getenv("DATA_INICIO"))
    parser.add_argument("--fim", dest="data_fim", default=os.getenv("DATA_FIM"))
    parser.add_argument("--limite", dest="limite", type=int, default=int(os.getenv("LIMITE_INTIMACOES", "3")))
    args = parser.parse_args()

    numero = args.numero or input("Informe o número da OAB (somente dígitos): ").strip()
    uf = (args.uf or input("Informe a UF da OAB (ex: SP): ").strip()).upper()
    data_inicio = _normalizar_data(args.data_inicio) if args.data_inicio else None
    data_fim = _normalizar_data(args.data_fim) if args.data_fim else None

    if not data_inicio:
        entrada = input("Informe a data de início (YYYY-MM-DD ou DD/MM/YYYY) [Enter para pular]: ").strip()
        if entrada:
            data_inicio = _normalizar_data(entrada)

    if not data_fim:
        entrada = input("Informe a data de fim (YYYY-MM-DD ou DD/MM/YYYY) [Enter para pular]: ").strip()
        if entrada:
            data_fim = _normalizar_data(entrada)

    if data_inicio and data_fim and data_inicio > data_fim:
        print("Atenção: data de início é posterior à data de fim. Invertendo o intervalo.")
        data_inicio, data_fim = data_fim, data_inicio
    limite = args.limite if isinstance(args.limite, int) else 3

    resultados = buscar_e_resumir_intimacoes(
        numero_oab=numero,
        uf_oab=uf,
        data_inicio=data_inicio,
        data_fim=data_fim,
        limitar=limite,
    )

    print(f"Total de registros: {len(resultados)}\n")
    for idx, reg in enumerate(resultados, start=1):
        print(f"=== Intimação {idx} ===")
        if reg.get("resultado_llm"):
            try:
                dados = reg["resultado_llm"].get("dados_estruturados")
                if dados:
                    print(json.dumps(dados, ensure_ascii=False, indent=2))
                else:
                    print(reg["resultado_llm"].get("resumo_llm"))
            except Exception:
                print(reg["resultado_llm"])  # fallback
        else:
            print(f"[ERRO] {reg.get('erro')}")
        print()

    # Salvar saída em Markdown
    try:
        saida_dir = os.getenv("SAIDA_MD_DIR", "saidas").strip() or "saidas"
        os.makedirs(saida_dir, exist_ok=True)

        # Decidir a data do arquivo: prefere data_inicio = data_fim, senão hoje
        def _escolher_data_para_arquivo(di: Optional[str], df: Optional[str]) -> date:
            if di and df and di == df:
                try:
                    return datetime.strptime(di, "%Y-%m-%d").date()
                except ValueError:
                    try:
                        return datetime.strptime(di, "%d/%m/%Y").date()
                    except ValueError:
                        pass
            return date.today()

        data_ref = _escolher_data_para_arquivo(data_inicio, data_fim)
        nome_arquivo = f"intimacoes_{data_ref.strftime('%Y-%m-%d')}.md"
        caminho_md = os.path.join(saida_dir, nome_arquivo)

        linhas: List[str] = []
        linhas.append(f"# Intimações - {data_ref.strftime('%d/%m/%Y')}")
        linhas.append("")
        if not resultados:
            linhas.append("Nenhuma intimação encontrada.")
        else:
            for idx, reg in enumerate(resultados, start=1):
                linhas.append(f"## Intimação {idx}")
                resultado_llm: Optional[Dict[str, Any]] = reg.get("resultado_llm")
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


if __name__ == "__main__":
    main()

