"""
ORGANIZADOR DE JURISPRUDENCIA
Automatiza a organização de decisões judiciais por matéria e tribunal

Desenvolvido para: Canal Sandeco
IDE: Cursor
Versão: 2.0
"""

import os
import re
import pandas as pd
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
import logging

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('organizador_jurisprudencia.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class OrganizadorJurisprudencia:
    """
    Classe principal para organizar jurisprudência automaticamente
    """
    
    def __init__(self, pasta_decisoes: str):
        """
        Inicializa o organizador
        
        Args:
            pasta_decisoes (str): Caminho para pasta com decisões
        """
        self.pasta_decisoes = Path(pasta_decisoes)
        self.decisoes_organizadas: List[Dict] = []
        self.estatisticas = {
            'total_arquivos': 0,
            'processados_sucesso': 0,
            'erros': 0,
            'por_tribunal': {},
            'por_materia': {}
        }
        
        # Dicionários de mapeamento
        self.tribunais_regex = {
            r'STF|SUPREMO TRIBUNAL FEDERAL': 'STF',
            r'STJ|SUPERIOR TRIBUNAL DE JUSTIÇA': 'STJ',
            r'TST|TRIBUNAL SUPERIOR DO TRABALHO': 'TST',
            r'TRF|TRIBUNAL REGIONAL FEDERAL': 'TRF',
            r'TJSP|TRIBUNAL DE JUSTIÇA.*SÃO PAULO': 'TJSP',
            r'TJRJ|TRIBUNAL DE JUSTIÇA.*RIO DE JANEIRO': 'TJRJ',
            r'TJMG|TRIBUNAL DE JUSTIÇA.*MINAS GERAIS': 'TJMG',
            r'TRT|TRIBUNAL REGIONAL DO TRABALHO': 'TRT',
            r'TRE|TRIBUNAL REGIONAL ELEITORAL': 'TRE'
        }
        
        self.materias_regex = {
            r'TRABALHISTA|TRABALHO|CLT|EMPREGADO|SALÁRIO|HORA EXTRA': 'Trabalhista',
            r'CIVIL|RESPONSABILIDADE CIVIL|DANOS|INDENIZAÇÃO|CONTRATO': 'Civil',
            r'PENAL|CRIMINAL|CÓDIGO PENAL|HOMICÍDIO|FURTO|ROUBO': 'Penal',
            r'TRIBUTÁRIO|IMPOSTO|ICMS|IPI|IR|ISS|CONTRIBUIÇÃO': 'Tributário',
            r'ADMINISTRATIVO|SERVIDOR|CONCURSO|LICITAÇÃO': 'Administrativo',
            r'CONSTITUCIONAL|CONSTITUIÇÃO|MANDADO DE SEGURANÇA': 'Constitucional',
            r'CONSUMIDOR|CDC|RELAÇÃO DE CONSUMO|FORNECEDOR': 'Consumidor',
            r'EMPRESARIAL|SOCIETÁRIO|FALÊNCIA|RECUPERAÇÃO JUDICIAL': 'Empresarial',
            r'AMBIENTAL|MEIO AMBIENTE|POLUIÇÃO|LICENÇA AMBIENTAL': 'Ambiental',
            r'PREVIDENCIÁRIO|INSS|APOSENTADORIA|BENEFÍCIO': 'Previdenciário'
        }
        
        self.classes_processuais = {
            r'AGRAVO DE INSTRUMENTO|AI': 'Agravo de Instrumento',
            r'APELAÇÃO|AC': 'Apelação',
            r'RECURSO ESPECIAL|RESP': 'Recurso Especial',
            r'RECURSO EXTRAORDINÁRIO|RE': 'Recurso Extraordinário',
            r'MANDADO DE SEGURANÇA|MS': 'Mandado de Segurança',
            r'HABEAS CORPUS|HC': 'Habeas Corpus',
            r'AÇÃO CIVIL PÚBLICA|ACP': 'Ação Civil Pública',
            r'EMBARGOS DE DECLARAÇÃO|EDC': 'Embargos de Declaração'
        }

    def extrair_texto_pdf(self, caminho_arquivo: Path) -> str:
        """
        Extrai texto de arquivo PDF
        
        Args:
            caminho_arquivo (Path): Caminho do arquivo PDF
            
        Returns:
            str: Texto extraído do PDF
        """
        try:
            import PyPDF2
            with open(caminho_arquivo, 'rb') as arquivo:
                leitor = PyPDF2.PdfReader(arquivo)
                texto = ""
                for pagina in leitor.pages:
                    texto += pagina.extract_text()
                logger.info(f"PDF processado com sucesso: {caminho_arquivo.name}")
                return texto
        except ImportError:
            logger.error("PyPDF2 não instalado. Execute: pip install PyPDF2")
            return ""
        except Exception as e:
            logger.error(f"Erro ao ler PDF {caminho_arquivo}: {str(e)}")
            self.estatisticas['erros'] += 1
            return ""

    def extrair_texto_txt(self, caminho_arquivo: Path) -> str:
        """
        Extrai texto de arquivo TXT
        
        Args:
            caminho_arquivo (Path): Caminho do arquivo TXT
            
        Returns:
            str: Texto do arquivo
        """
        try:
            encodings = ['utf-8', 'latin-1', 'cp1252']
            for encoding in encodings:
                try:
                    with open(caminho_arquivo, 'r', encoding=encoding) as arquivo:
                        texto = arquivo.read()
                    logger.info(f"TXT processado com sucesso: {caminho_arquivo.name}")
                    return texto
                except UnicodeDecodeError:
                    continue
            
            logger.warning(f"Não foi possível decodificar o arquivo: {caminho_arquivo}")
            return ""
        except Exception as e:
            logger.error(f"Erro ao ler TXT {caminho_arquivo}: {str(e)}")
            self.estatisticas['erros'] += 1
            return ""

    def identificar_por_regex(self, texto: str, dicionario_regex: Dict[str, str]) -> str:
        """
        Identifica informação usando dicionário de regex
        
        Args:
            texto (str): Texto para análise
            dicionario_regex (Dict[str, str]): Dicionário com padrões regex
            
        Returns:
            str: Valor identificado ou 'NÃO IDENTIFICADO'
        """
        texto_upper = texto.upper()
        for padrao, valor in dicionario_regex.items():
            if re.search(padrao, texto_upper):
                return valor
        return 'NÃO IDENTIFICADO'

    def extrair_numero_processo(self, texto: str) -> str:
        """Extrai número do processo no formato CNJ"""
        padrao = r'\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}'
        match = re.search(padrao, texto)
        return match.group() if match else 'NÃO ENCONTRADO'

    def extrair_relator(self, texto: str) -> str:
        """Extrai nome do relator"""
        padroes = [
            r'Relator[a]?:?\s*(?:Min\.?|Des\.?|Juiz[a]?)?\s*([A-ZÁÊÇÃÔÕ][A-Za-záêçãôõ\s]+)',
            r'RELATOR[A]?:?\s*(?:MIN\.?|DES\.?|JUIZ[A]?)?\s*([A-ZÁÊÇÃÔÕ][A-Za-záêçãôõ\s]+)',
            r'Rel\.?\s*(?:Min\.?|Des\.?)?\s*([A-ZÁÊÇÃÔÕ][A-Za-záêçãôõ\s]+)'
        ]
        
        for padrao in padroes:
            match = re.search(padrao, texto)
            if match:
                relator = match.group(1).strip()
                # Limita tamanho e limpa
                relator = re.sub(r'[^\w\s]', '', relator)[:50]
                return relator.title()
        return 'NÃO ENCONTRADO'

    def extrair_data_julgamento(self, texto: str) -> str:
        """Extrai data de julgamento"""
        padroes = [
            r'julgado[a]?\s*em:?\s*(\d{2}[/.-]\d{2}[/.-]\d{4})',
            r'data\s*(?:do\s*)?julgamento:?\s*(\d{2}[/.-]\d{2}[/.-]\d{4})',
            r'j\.\s*(\d{2}[/.-]\d{2}[/.-]\d{4})',
            r'(\d{2}[/.-]\d{2}[/.-]\d{4})'
        ]
        
        for padrao in padroes:
            matches = re.findall(padrao, texto, re.IGNORECASE)
            if matches:
                for data_str in matches:
                    try:
                        # Normaliza separadores
                        data_str = re.sub(r'[.-]', '/', data_str)
                        data_obj = datetime.strptime(data_str, '%d/%m/%Y')
                        # Valida se é uma data razoável (últimos 50 anos)
                        if 1974 <= data_obj.year <= 2024:
                            return data_obj.strftime('%d/%m/%Y')
                    except ValueError:
                        continue
        return 'NÃO ENCONTRADA'

    def extrair_palavras_chave(self, texto: str, max_palavras: int = 10) -> str:
        """Extrai palavras-chave mais relevantes"""
        stopwords = {
            'de', 'da', 'do', 'para', 'com', 'em', 'no', 'na', 'que', 'é', 'se', 'por', 
            'dos', 'das', 'nos', 'nas', 'um', 'uma', 'os', 'as', 'ao', 'à', 'pelo', 
            'pela', 'sobre', 'entre', 'quando', 'onde', 'como', 'mais', 'menos', 'muito'
        }
        
        # Limpa e normaliza
        texto_limpo = re.sub(r'[^\w\s]', ' ', texto.lower())
        palavras = [
            p for p in texto_limpo.split() 
            if len(p) > 3 and p not in stopwords and p.isalpha()
        ]
        
        # Conta frequência
        contador = {}
        for palavra in palavras:
            contador[palavra] = contador.get(palavra, 0) + 1
        
        # Retorna as mais frequentes
        palavras_ordenadas = sorted(contador.items(), key=lambda x: x[1], reverse=True)
        return ', '.join([p[0] for p in palavras_ordenadas[:max_palavras]])

    def processar_decisao(self, caminho_arquivo: Path) -> Optional[Dict]:
        """
        Processa uma decisão individual
        
        Args:
            caminho_arquivo (Path): Caminho do arquivo
            
        Returns:
            Optional[Dict]: Dados extraídos da decisão
        """
        logger.info(f"Processando: {caminho_arquivo}")
        
        # Extrai texto conforme extensão
        if caminho_arquivo.suffix.lower() == '.pdf':
            texto = self.extrair_texto_pdf(caminho_arquivo)
        elif caminho_arquivo.suffix.lower() == '.txt':
            texto = self.extrair_texto_txt(caminho_arquivo)
        else:
            logger.warning(f"Formato não suportado: {caminho_arquivo}")
            return None
        
        if not texto.strip():
            logger.warning(f"Texto vazio extraído de: {caminho_arquivo}")
            return None
        
        # Extrai informações
        decisao_info = {
            'arquivo': caminho_arquivo.name,
            'tribunal': self.identificar_por_regex(texto, self.tribunais_regex),
            'numero_processo': self.extrair_numero_processo(texto),
            'relator': self.extrair_relator(texto),
            'data_julgamento': self.extrair_data_julgamento(texto),
            'classe_processual': self.identificar_por_regex(texto, self.classes_processuais),
            'area_direito': self.identificar_por_regex(texto, self.materias_regex),
            'tamanho_texto': len(texto),
            'palavras_chave': self.extrair_palavras_chave(texto),
            'caminho_original': str(caminho_arquivo)
        }
        
        # Atualiza estatísticas
        self.estatisticas['processados_sucesso'] += 1
        tribunal = decisao_info['tribunal']
        materia = decisao_info['area_direito']
        
        self.estatisticas['por_tribunal'][tribunal] = \
            self.estatisticas['por_tribunal'].get(tribunal, 0) + 1
        self.estatisticas['por_materia'][materia] = \
            self.estatisticas['por_materia'].get(materia, 0) + 1
        
        return decisao_info

    def processar_pasta(self) -> None:
        """Processa todos os arquivos da pasta"""
        if not self.pasta_decisoes.exists():
            logger.error(f"Pasta não encontrada: {self.pasta_decisoes}")
            return
        
        # Busca arquivos PDF e TXT
        arquivos = list(self.pasta_decisoes.glob('*.pdf')) + \
                  list(self.pasta_decisoes.glob('*.txt'))
        
        if not arquivos:
            logger.warning("Nenhum arquivo PDF ou TXT encontrado na pasta")
            return
        
        self.estatisticas['total_arquivos'] = len(arquivos)
        logger.info(f"Encontrados {len(arquivos)} arquivos para processar...")
        
        for i, arquivo in enumerate(arquivos, 1):
            logger.info(f"[{i}/{len(arquivos)}] Processando: {arquivo.name}")
            decisao = self.processar_decisao(arquivo)
            if decisao:
                self.decisoes_organizadas.append(decisao)
        
        logger.info(f"Processamento concluído: {self.estatisticas['processados_sucesso']} sucessos, {self.estatisticas['erros']} erros")

    def organizar_por_materia(self) -> Path:
        """Organiza arquivos em pastas por matéria jurídica"""
        if not self.decisoes_organizadas:
            logger.error("Nenhuma decisão foi processada!")
            return Path()
        
        # Cria pasta principal organizada
        pasta_organizada = Path("jurisprudencia_organizada")
        pasta_organizada.mkdir(exist_ok=True)
        
        logger.info("Organizando arquivos por materia...")
        
        materias_criadas = set()
        arquivos_organizados = 0
        
        for decisao in self.decisoes_organizadas:
            materia = decisao['area_direito']
            arquivo_origem = Path(decisao['caminho_original'])
            
            # Cria pasta da matéria
            pasta_materia = pasta_organizada / materia
            if materia not in materias_criadas:
                pasta_materia.mkdir(exist_ok=True)
                materias_criadas.add(materia)
                logger.info(f"  Pasta criada: {materia}")
            
            # Copia arquivo com nome mais descritivo
            if arquivo_origem.exists():
                tribunal = decisao['tribunal'][:3]
                processo = decisao['numero_processo'].replace('/', '_')[:15] \
                          if decisao['numero_processo'] != 'NÃO ENCONTRADO' else 'sem_processo'
                extensao = arquivo_origem.suffix
                
                novo_nome = f"{tribunal}_{processo}_{arquivo_origem.stem[:20]}{extensao}"
                arquivo_destino = pasta_materia / novo_nome
                
                try:
                    shutil.copy2(arquivo_origem, arquivo_destino)
                    arquivos_organizados += 1
                    logger.info(f"    Arquivo: {decisao['arquivo']} → {materia}/{novo_nome}")
                except Exception as e:
                    logger.error(f"    Erro ao copiar {decisao['arquivo']}: {str(e)}")
        
        logger.info(f"{arquivos_organizados} arquivos organizados em {len(materias_criadas)} materias!")
        return pasta_organizada

    def gerar_planilhas(self) -> None:
        """Gera planilhas Excel organizadas e relatório Markdown"""
        if not self.decisoes_organizadas:
            logger.error("Nenhuma decisão foi processada!")
            return
        
        # Cria DataFrame
        df = pd.DataFrame(self.decisoes_organizadas)
        
        # Remove coluna do caminho original (muito longa)
        df = df.drop('caminho_original', axis=1, errors='ignore')
        
        # Ordena por tribunal e data
        df = df.sort_values(['tribunal', 'data_julgamento'])
        
        # Salva planilha geral
        nome_geral = "jurisprudencia_organizada.xlsx"
        df.to_excel(nome_geral, index=False)
        logger.info(f"Planilha geral salva: {nome_geral}")
        
        # Gera planilhas por matéria
        pasta_planilhas = Path("jurisprudencia_organizada") / "planilhas"
        pasta_planilhas.mkdir(exist_ok=True)
        
        materias = df['area_direito'].unique()
        
        for materia in materias:
            if materia == 'NAO IDENTIFICADA':
                continue
                
            df_materia = df[df['area_direito'] == materia]
            nome_arquivo = pasta_planilhas / f"{materia.lower().replace(' ', '_')}.xlsx"
            
            df_materia.to_excel(nome_arquivo, index=False)
            logger.info(f"  Planilha {materia}: {len(df_materia)} decisoes → {nome_arquivo.name}")
        
        logger.info(f"Planilhas salvas em: {pasta_planilhas}")
        
        # Gera relatório Markdown
        self.gerar_relatorio_markdown(df)
        
        # Mostra estatísticas
        self.mostrar_estatisticas(df)

    def gerar_relatorio_markdown(self, df: pd.DataFrame) -> None:
        """Gera relatório completo em formato Markdown"""
        relatorio = []
        
        # Cabeçalho
        relatorio.append("# RELATORIO DE JURISPRUDENCIA ORGANIZADA")
        relatorio.append(f"**Data de geração:** {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        relatorio.append(f"**Total de decisões:** {len(df)}")
        relatorio.append("")
        
        # Resumo executivo
        relatorio.append("## RESUMO EXECUTIVO")
        relatorio.append("| Métrica | Valor |")
        relatorio.append("|---------|-------|")
        relatorio.append(f"| Total de arquivos encontrados | {self.estatisticas['total_arquivos']} |")
        relatorio.append(f"| Decisões processadas com sucesso | {self.estatisticas['processados_sucesso']} |")
        relatorio.append(f"| Erros de processamento | {self.estatisticas['erros']} |")
        relatorio.append("")
        
        # Distribuição por tribunal
        relatorio.append("## DISTRIBUICAO POR TRIBUNAL")
        relatorio.append("| Tribunal | Quantidade | Percentual |")
        relatorio.append("|----------|------------|------------|")
        tribunal_stats = df['tribunal'].value_counts()
        total = len(df)
        for tribunal, count in tribunal_stats.items():
            percentual = (count / total) * 100
            relatorio.append(f"| {tribunal} | {count} | {percentual:.1f}% |")
        relatorio.append("")
        
        # Distribuição por área do direito
        relatorio.append("## DISTRIBUICAO POR AREA DO DIREITO")
        relatorio.append("| Area do Direito | Quantidade | Percentual |")
        relatorio.append("|------------------|------------|------------|")
        materia_stats = df['area_direito'].value_counts()
        for materia, count in materia_stats.items():
            percentual = (count / total) * 100
            relatorio.append(f"| {materia} | {count} | {percentual:.1f}% |")
        relatorio.append("")
        
        # Distribuição por classe processual
        relatorio.append("## DISTRIBUICAO POR CLASSE PROCESSUAL")
        relatorio.append("| Classe Processual | Quantidade | Percentual |")
        relatorio.append("|-------------------|------------|------------|")
        classe_stats = df['classe_processual'].value_counts()
        for classe, count in classe_stats.head(10).items():
            percentual = (count / total) * 100
            relatorio.append(f"| {classe} | {count} | {percentual:.1f}% |")
        relatorio.append("")
        
        # Top 10 relatores
        relatorio.append("## TOP 10 RELATORES")
        relatorio.append("| Relator | Quantidade | Percentual |")
        relatorio.append("|---------|------------|------------|")
        relator_stats = df['relator'].value_counts()
        for relator, count in relator_stats.head(10).items():
            if relator != 'NAO ENCONTRADO':
                percentual = (count / total) * 100
                relatorio.append(f"| {relator} | {count} | {percentual:.1f}% |")
        relatorio.append("")
        
        # Estatísticas por ano
        datas_validas = df[df['data_julgamento'] != 'NAO ENCONTRADA']
        if len(datas_validas) > 0:
            relatorio.append("## DISTRIBUICAO POR ANO")
            relatorio.append("| Ano | Quantidade | Percentual |")
            relatorio.append("|-----|------------|------------|")
            anos = []
            for data_str in datas_validas['data_julgamento']:
                try:
                    if '/' in data_str:
                        ano = data_str.split('/')[-1]
                        anos.append(ano)
                except:
                    continue
            
            if anos:
                ano_stats = pd.Series(anos).value_counts().sort_index()
                for ano, count in ano_stats.items():
                    percentual = (count / len(datas_validas)) * 100
                    relatorio.append(f"| {ano} | {count} | {percentual:.1f}% |")
                relatorio.append("")
        
        # Lista detalhada das decisões
        relatorio.append("## LISTA DETALHADA DAS DECISOES")
        relatorio.append("| Arquivo | Tribunal | Processo | Relator | Data | Classe | Area |")
        relatorio.append("|----------|----------|----------|---------|------|--------|------|")
        
        for _, row in df.iterrows():
            arquivo = row['arquivo'][:30] + "..." if len(row['arquivo']) > 30 else row['arquivo']
            processo = row['numero_processo'][:20] + "..." if len(row['numero_processo']) > 20 else row['numero_processo']
            relator = row['relator'][:25] + "..." if len(row['relator']) > 25 else row['relator']
            
            relatorio.append(f"| {arquivo} | {row['tribunal']} | {processo} | {relator} | {row['data_julgamento']} | {row['classe_processual']} | {row['area_direito']} |")
        
        # Salva relatório
        nome_relatorio = "relatorio_jurisprudencia.md"
        with open(nome_relatorio, 'w', encoding='utf-8') as f:
            f.write('\n'.join(relatorio))
        
        logger.info(f"Relatorio Markdown salvo: {nome_relatorio}")

    def mostrar_estatisticas(self, df: pd.DataFrame) -> None:
        """Mostra estatísticas das decisões processadas em formato Markdown"""
        print("\n" + "="*80)
        print("# ESTATISTICAS DA JURISPRUDENCIA")
        print("="*80)
        
        # Resumo geral
        print("\n## RESUMO GERAL")
        print("| Métrica | Valor |")
        print("|---------|-------|")
        print(f"| Total de arquivos encontrados | {self.estatisticas['total_arquivos']} |")
        print(f"| Decisoes processadas com sucesso | {self.estatisticas['processados_sucesso']} |")
        print(f"| Erros de processamento | {self.estatisticas['erros']} |")
        
        # Distribuição por tribunal
        print(f"\n## DISTRIBUICAO POR TRIBUNAL")
        print("| Tribunal | Quantidade | Percentual |")
        print("|----------|------------|------------|")
        tribunal_stats = df['tribunal'].value_counts()
        total = len(df)
        for tribunal, count in tribunal_stats.items():
            percentual = (count / total) * 100
            print(f"| {tribunal} | {count} | {percentual:.1f}% |")
        
        # Distribuição por área do direito
        print(f"\n## DISTRIBUICAO POR AREA DO DIREITO")
        print("| Area do Direito | Quantidade | Percentual |")
        print("|------------------|------------|------------|")
        materia_stats = df['area_direito'].value_counts()
        for materia, count in materia_stats.items():
            percentual = (count / total) * 100
            print(f"| {materia} | {count} | {percentual:.1f}% |")
        
        # Distribuição por classe processual
        print(f"\n## DISTRIBUICAO POR CLASSE PROCESSUAL")
        print("| Classe Processual | Quantidade | Percentual |")
        print("|-------------------|------------|------------|")
        classe_stats = df['classe_processual'].value_counts()
        for classe, count in classe_stats.head(10).items():
            percentual = (count / total) * 100
            print(f"| {classe} | {count} | {percentual:.1f}% |")
        
        # Top 10 relatores
        print(f"\n## TOP 10 RELATORES")
        print("| Relator | Quantidade | Percentual |")
        print("|---------|------------|------------|")
        relator_stats = df['relator'].value_counts()
        for relator, count in relator_stats.head(10).items():
            if relator != 'NAO ENCONTRADO':
                percentual = (count / total) * 100
                print(f"| {relator} | {count} | {percentual:.1f}% |")
        
        # Estatísticas por ano (se houver datas)
        datas_validas = df[df['data_julgamento'] != 'NAO ENCONTRADA']
        if len(datas_validas) > 0:
            print(f"\n## DISTRIBUICAO POR ANO")
            print("| Ano | Quantidade | Percentual |")
            print("|-----|------------|------------|")
            # Extrai ano das datas
            anos = []
            for data_str in datas_validas['data_julgamento']:
                try:
                    if '/' in data_str:
                        ano = data_str.split('/')[-1]
                        anos.append(ano)
                except:
                    continue
            
            if anos:
                ano_stats = pd.Series(anos).value_counts().sort_index()
                for ano, count in ano_stats.items():
                    percentual = (count / len(datas_validas)) * 100
                    print(f"| {ano} | {count} | {percentual:.1f}% |")

def main():
    """Função principal"""
    # 🎯 CONFIGURAÇÃO ESPECÍFICA PARA SEU AMBIENTE
    PASTA_DECISOES = r"C:\Users\Home\OneDrive\Área de Trabalho\DECISOES_JUDICIAIS"
    
    print("ORGANIZADOR DE JURISPRUDENCIA")
    print("=" * 60)
    print(f"Pasta de origem: {PASTA_DECISOES}")
    print("=" * 60)
    
    # Verifica se a pasta existe
    if not os.path.exists(PASTA_DECISOES):
        print(f"ERRO: Pasta nao encontrada!")
        print(f"Verifique se existe: {PASTA_DECISOES}")
        return
    
    try:
        # Cria o organizador
        organizador = OrganizadorJurisprudencia(PASTA_DECISOES)
        
        # Processa todas as decisões
        organizador.processar_pasta()
        
        if not organizador.decisoes_organizadas:
            print("Nenhuma decisao foi processada com sucesso!")
            return
        
        # Organiza arquivos por matéria
        pasta_organizada = organizador.organizar_por_materia()
        
        # Gera planilhas
        organizador.gerar_planilhas()
        
        print("\n" + "="*60)
        print("PROCESSAMENTO CONCLUIDO COM SUCESSO!")
        print("="*60)
        print(f"Planilha geral: jurisprudencia_organizada.xlsx")
        print(f"Relatorio Markdown: relatorio_jurisprudencia.md")
        print(f"Arquivos organizados: {pasta_organizada.absolute()}")
        print(f"Planilhas por materia: {pasta_organizada}/planilhas/")
        print("\nAbra a pasta para ver os resultados!")
        
    except Exception as e:
        logger.error(f"Erro durante o processamento: {str(e)}")
        print(f"Erro: {str(e)}")

if __name__ == "__main__":
    main()