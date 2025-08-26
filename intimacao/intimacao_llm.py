import os
import logging
from typing import Dict, Any, Optional
from openai import OpenAI
from dotenv import load_dotenv

# Configuração básica de logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Carregar variáveis de ambiente
load_dotenv()

# Sanitização mínima para evitar 401 por caracteres extras no .env
api_key_raw = os.getenv("OPENAI_API_KEY")
api_key = api_key_raw.strip().strip('"').strip("'") if api_key_raw else None

if not api_key:
    logger.error("❌ OPENAI_API_KEY não encontrada no arquivo .env")
    raise ValueError("A chave da API OpenAI não foi encontrada.")

client = OpenAI(api_key=api_key)

# Prompt especializado para resumir intimações
INTIMACAO_SYSTEM_PROMPT = """
Você é um assistente especializado em análise de intimações processuais do sistema judiciário brasileiro.
Sua função é analisar o conteúdo de intimações e retornar um JSON estruturado com informações essenciais para advogados.

INSTRUÇÕES:
1. Leia e analise o conteúdo completo da intimação
2. Identifique se o conteúdo é limitado/incompleto (ex: apenas referência a movimento, sem detalhes)
3. Identifique o tipo de intimação e sua prioridade/urgência
4. Forneça orientações claras sobre o que deve ser feito
5. Extraia prazos e obrigações mencionadas (se presentes)
6. Use linguagem técnica jurídica apropriada
7. Seja conciso mas completo
8. Foque nas informações essenciais para o advogado

FORMATO DE RESPOSTA - JSON ESTRUTURADO:
Retorne APENAS um JSON válido com a seguinte estrutura:

{
  "numero_processo": "Número do processo conforme mencionado na intimação",
  "partes_envolvidas": [
    "Nome das partes mencionadas na intimação"
  ],
  "conteudo_intimacao": "Resumo objetivo e claro do que aconteceu no processo e do que está sendo comunicado (máximo 200 palavras)",
  "analise_orientacao": {
    "tipo_intimacao": "despacho_mero_expediente|despacho_com_prazo|sentenca|acordao|decisao_terminativa|decisao_monocratica_liminar|outro",
    "nivel_prioridade": "baixa|media|alta|critica",
    "comentario": "Análise da intimação explicando o que deve ser feito ou se não requer ação. Se o conteúdo for limitado (apenas referência a movimento), informe que é necessário acessar o sistema para obter detalhes completos e verificar existência de prazos."
  },
  "prazos": [
    {
      "descricao": "Descrição clara do prazo ou obrigação",
      "data_limite": "DD-MM-YYYY ou texto se data não específica",
      "observacao": "Informações adicionais sobre o prazo se necessário"
    }
  ]
}

REGRAS IMPORTANTES:
- Retorne APENAS o JSON, sem texto adicional
- Use aspas duplas para strings
- Se não houver prazos, use array vazio []
- Se não identificar partes específicas, use array vazio []
- O conteúdo da intimação deve ser um resumo claro do que está sendo comunicado
- Seja preciso nas datas dos prazos quando mencionadas
- Para o número do processo, use exatamente como aparece na intimação

CLASSIFICAÇÃO DE TIPOS:
- despacho_mero_expediente: Despachos administrativos, juntadas, vista, etc.
- despacho_com_prazo: Despachos que determinam prazo para cumprimento
- sentenca: Sentenças de 1º grau
- acordao: Acórdãos de tribunais
- decisao_terminativa: Decisões que encerram o processo
- decisao_monocratica_liminar: Decisões liminares de relator
- outro: Outros tipos não classificados

NÍVEIS DE PRIORIDADE:
- baixa: Despachos de mero expediente, comunicações informativas
- media: Despachos com prazo não urgente, citações
- alta: Sentenças, decisões importantes, prazos curtos
- critica: Decisões liminares, prazos urgentes, recursos

CONTEÚDO LIMITADO:
- Se a intimação contém apenas referência a movimento/sequência (ex: "movimento seq. 286") sem detalhes do ato
- Se menciona apenas "expedição de ato ordinatório" sem especificar o conteúdo
- Se orienta a acessar sistema externo para obter detalhes
- Nestes casos, classifique como "despacho_mero_expediente" com "nivel_prioridade": "media"
- No comentário, informe que é necessário acessar o sistema para verificar detalhes e confirmar existência de prazos
"""

def processar_intimacao_llm(
    conteudo: str,
    numero_processo: str,
    vara: str = None,
    comarca: str = None,
    tribunal: str = None,
    partes: list = None,
    data_intimacao: str = None
) -> Dict[str, Any]:
    """
    Processa uma intimação via LLM para gerar resumo e análise
    
    Args:
        conteudo: Conteúdo completo da intimação
        numero_processo: Número do processo
        vara: Vara do processo
        comarca: Comarca do processo
        tribunal: Tribunal do processo
        partes: Lista de partes envolvidas
        data_intimacao: Data da intimação
        
    Returns:
        dict: Resultado do processamento com resumo e análise
    """
    logger.info(f"🔍 Processando intimação via LLM - Processo: {numero_processo}")
    
    try:
        # Preparar contexto adicional
        contexto_adicional = []
        
        if numero_processo:
            contexto_adicional.append(f"Número do processo: {numero_processo}")
        
        if vara:
            contexto_adicional.append(f"Vara: {vara}")
            
        if comarca:
            contexto_adicional.append(f"Comarca: {comarca}")
            
        if tribunal:
            contexto_adicional.append(f"Tribunal: {tribunal}")
            
        if data_intimacao:
            contexto_adicional.append(f"Data da intimação: {data_intimacao}")
            
        if partes:
            partes_str = ", ".join([str(parte) for parte in partes if parte])
            if partes_str:
                contexto_adicional.append(f"Partes: {partes_str}")
        
        # Montar prompt completo
        contexto = "\n".join(contexto_adicional) if contexto_adicional else ""
        
        prompt_usuario = f"""
DADOS DA INTIMAÇÃO:
{contexto}

CONTEÚDO DA INTIMAÇÃO:
{conteudo}

Por favor, analise esta intimação e retorne APENAS um JSON estruturado conforme especificado no prompt do sistema.
"""

        # Chamar a API OpenAI
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": INTIMACAO_SYSTEM_PROMPT},
                {"role": "user", "content": prompt_usuario}
            ],
            temperature=0.3,  # Temperatura baixa para maior consistência
            max_tokens=2000   # Limite para controlar o tamanho da resposta
        )
        
        # Obter resposta
        resposta_bruta = completion.choices[0].message.content.strip()
        
        # Tentar parsear o JSON
        try:
            import json
            dados_estruturados = json.loads(resposta_bruta)
            
            # Validar se tem os campos obrigatórios
            campos_obrigatorios = ['numero_processo', 'partes_envolvidas', 'conteudo_intimacao', 'analise_orientacao', 'prazos']
            for campo in campos_obrigatorios:
                if campo not in dados_estruturados:
                    raise ValueError(f"Campo obrigatório '{campo}' não encontrado no JSON")
            
            logger.info(f"✅ Intimação processada com sucesso via LLM - Processo: {numero_processo}")
            
            return {
                "sucesso": True,
                "resumo_llm": resposta_bruta,  # Manter para compatibilidade
                "dados_estruturados": dados_estruturados,
                "tokens_utilizados": completion.usage.total_tokens if completion.usage else 0,
                "modelo_utilizado": "gpt-4o-mini"
            }
            
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"⚠️ Erro ao parsear JSON da LLM - Processo: {numero_processo}, usando resposta bruta: {str(e)}")
            
            # Fallback: usar resposta bruta como resumo simples
            return {
                "sucesso": True,
                "resumo_llm": resposta_bruta,
                "dados_estruturados": None,
                "tokens_utilizados": completion.usage.total_tokens if completion.usage else 0,
                "modelo_utilizado": "gpt-4o-mini",
                "aviso": "Resposta não está em formato JSON válido"
            }
        
    except Exception as e:
        logger.error(f"❌ Erro ao processar intimação via LLM - Processo: {numero_processo}, Erro: {str(e)}")
        return {
            "sucesso": False,
            "resumo_llm": None,
            "erro": str(e),
            "tokens_utilizados": 0,
            "modelo_utilizado": "gpt-4o-mini"
        }

def processar_intimacao_simplificada(conteudo: str) -> Optional[str]:
    """
    Versão simplificada para processar apenas o conteúdo da intimação
    Útil quando não temos todos os dados contextuais
    
    Args:
        conteudo: Conteúdo completo da intimação
        
    Returns:
        str: Resumo processado pela LLM ou None em caso de erro
    """
    try:
        resultado = processar_intimacao_llm(conteudo=conteudo, numero_processo="")
        if resultado["sucesso"]:
            return resultado["resumo_llm"]
        return None
        
    except Exception as e:
        logger.error(f"❌ Erro no processamento simplificado: {str(e)}")
        return None 