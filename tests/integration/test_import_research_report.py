"""Camada 2: Testes de integração de ImportResearchReport.hpl."""

import shutil
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT, DatabaseHarness

pytestmark = pytest.mark.integration

PIPELINE_RELPATH = 'pipelines/ProductionData/ImportResearchReport.hpl'


def _write_lattes_xml(
    target_dir: Path,
    lattes_id: str,
    full_name: str,
    reports: list[dict],
) -> Path:
    """Gera um XML Lattes mínimo para testes de relatórios de pesquisa."""
    blocks = ''.join(
        f'<RELATORIO-DE-PESQUISA SEQUENCIA-PRODUCAO="{r.get("seq", idx)}">'
        f'<DADOS-BASICOS-DO-RELATORIO-DE-PESQUISA '
        f'TITULO="{r["titulo"]}" ANO="{r.get("ano", "2023")}" />'
        f'<DETALHAMENTO-DO-RELATORIO-DE-PESQUISA '
        f'NOME-DO-PROJETO="{r.get("projeto", "Projeto Base")}" '
        f'INSTITUICAO-FINANCIADORA="{r.get("financiadora", "CNPq")}" />'
        f'</RELATORIO-DE-PESQUISA>'
        for idx, r in enumerate(reports, start=1)
    )
    xml_content = (
        '<?xml version="1.0" encoding="ISO-8859-1" standalone="no"?>\n'
        f'<CURRICULO-VITAE NUMERO-IDENTIFICADOR="{lattes_id}">'
        f'<DADOS-GERAIS NOME-COMPLETO="{full_name}" />'
        f'<PRODUCAO-TECNICA><DEMAIS-TIPOS-DE-PRODUCAO-TECNICA>'
        f'{blocks}'
        f'</DEMAIS-TIPOS-DE-PRODUCAO-TECNICA></PRODUCAO-TECNICA>'
        f'</CURRICULO-VITAE>\n'
    )
    xml_path = target_dir / f'{lattes_id}.xml'
    xml_path.write_text(xml_content, encoding='iso-8859-1')
    return xml_path


def _fetch_reports(pg_test_db: DatabaseHarness) -> list[tuple]:
    return pg_test_db.fetchall(
        """
        SELECT
            r.lattes_id,
            rr.title,
            rr.project_name,
            rr.financing_institutionc,
            rr.year,
            rr.sequence_code
        FROM public.research_report rr
        INNER JOIN public.researcher r ON r.id = rr.researcher_id
        ORDER BY r.lattes_id, rr.title, rr.sequence_code
        """
    )


def test_clean_load_homonyms_and_unknown_researcher(
    pg_test_db: DatabaseHarness, hop_runner, tmp_path: Path
):
    """Homônimos associam por lattes_id; ausentes no banco são filtrados."""
    pg_test_db.insert_researcher('1111111111111111', 'Maria Silva')
    pg_test_db.insert_researcher('2222222222222222', 'Maria Silva')
    pg_test_db.insert_researcher('3333333333333333', 'João Pedro Álvares')

    xml_dir = tmp_path / 'xml_clean'
    xml_dir.mkdir()
    _write_lattes_xml(
        xml_dir,
        '1111111111111111',
        'Maria Silva',
        [
            {
                'seq': 1,
                'titulo': 'Relatorio Um',
                'projeto': 'Proj A',
                'ano': '2021',
            }
        ],
    )
    _write_lattes_xml(
        xml_dir,
        '2222222222222222',
        'Maria Silva',
        [
            {
                'seq': 2,
                'titulo': 'Relatorio Dois',
                'projeto': 'Proj B',
                'ano': '2022',
            }
        ],
    )
    _write_lattes_xml(
        xml_dir,
        '3333333333333333',
        'Joao P. Alvares',
        [
            {
                'seq': 3,
                'titulo': 'Relatorio Tres',
                'projeto': 'Proj C',
                'ano': '2023',
            }
        ],
    )
    _write_lattes_xml(
        xml_dir,
        '9999999999999999',
        'Nao Cadastrado',
        [{'seq': 4, 'titulo': 'Relatorio Ignorado', 'ano': '2024'}],
    )

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    assert _fetch_reports(pg_test_db) == [
        ('1111111111111111', 'Relatorio Um', 'Proj A', 'CNPq', 2021, 1),
        ('2222222222222222', 'Relatorio Dois', 'Proj B', 'CNPq', 2022, 2),
        ('3333333333333333', 'Relatorio Tres', 'Proj C', 'CNPq', 2023, 3),
    ]


def test_idempotency_and_xml_duplicates(
    pg_test_db: DatabaseHarness, hop_runner, tmp_path: Path
):
    """Duplicatas no XML e reprocessamento não multiplicam registros."""
    pg_test_db.insert_researcher('1111111111111111', 'Alice Silva')

    xml_dir = tmp_path / 'xml_dup'
    xml_dir.mkdir()
    _write_lattes_xml(
        xml_dir,
        '1111111111111111',
        'Alice Silva',
        [
            {'seq': 5, 'titulo': 'Relatorio Repetido', 'ano': '2023'},
            {'seq': 5, 'titulo': 'Relatorio Repetido', 'ano': '2023'},
        ],
    )

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_1 = _fetch_reports(pg_test_db)
    assert len(rows_1) == 1

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_reports(pg_test_db)
    assert rows_2 == rows_1


def test_sample_lattes_xml_batch_idempotency(
    pg_test_db: DatabaseHarness, hop_runner, tmp_path: Path
):
    """Executa 2x sobre amostra real de XMLs garantindo determinismo."""
    sample_dir = PROJECT_ROOT / 'datasets' / 'lattes_xml'
    sample_xmls = sorted(sample_dir.glob('*.xml'))[:5]
    if not sample_xmls:
        pytest.skip('Sem XMLs de amostra em datasets/lattes_xml')

    xml_dir = tmp_path / 'xml_sample'
    xml_dir.mkdir()
    for p in sample_xmls:
        shutil.copy2(p, xml_dir / p.name)
        pg_test_db.insert_researcher(p.stem, f'Pesquisador {p.stem}')

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_1 = _fetch_reports(pg_test_db)

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_reports(pg_test_db)
    assert rows_2 == rows_1
