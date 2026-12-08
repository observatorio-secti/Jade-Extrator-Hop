"""Camada 2: Testes de integração de ImportGuidance.hpl."""

import shutil
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT, DatabaseHarness

pytestmark = pytest.mark.integration

PIPELINE_RELPATH = 'pipelines/ProductionData/ImportGuidance.hpl'


def _write_lattes_xml(
    target_dir: Path,
    lattes_id: str,
    full_name: str,
    *,
    em_andamento_mestrado: list[dict] | None = None,
    concluida_doutorado: list[dict] | None = None,
) -> Path:
    """Gera um XML Lattes mínimo para testes de orientações."""
    andamento_xml = ''.join(
        f'<ORIENTACAO-EM-ANDAMENTO-DE-MESTRADO '
        f'SEQUENCIA-PRODUCAO="{item.get("seq", idx)}">'
        f'<DADOS-BASICOS-DA-ORIENTACAO-EM-ANDAMENTO-DE-MESTRADO '
        f'TITULO-DO-TRABALHO="{item["titulo"]}" '
        f'NATUREZA="{item.get("natureza", "Dissertação de mestrado")}" '
        f'ANO="{item.get("ano", "2024")}" />'
        f'<DETALHAMENTO-DA-ORIENTACAO-EM-ANDAMENTO-DE-MESTRADO '
        f'NOME-DO-ORIENTANDO="{item.get("orientado", "Aluno Teste")}" '
        f'TIPO-DE-ORIENTACAO="{item.get("tipo", "ORIENTADOR_PRINCIPAL")}" />'
        f'</ORIENTACAO-EM-ANDAMENTO-DE-MESTRADO>'
        for idx, item in enumerate(em_andamento_mestrado or [], start=1)
    )
    concluida_xml = ''.join(
        f'<ORIENTACOES-CONCLUIDAS-PARA-DOUTORADO '
        f'SEQUENCIA-PRODUCAO="{item.get("seq", idx)}">'
        f'<DADOS-BASICOS-DE-ORIENTACOES-CONCLUIDAS-PARA-DOUTORADO '
        f'TITULO="{item["titulo"]}" '
        f'NATUREZA="{item.get("natureza", "Tese de doutorado")}" '
        f'ANO="{item.get("ano", "2023")}" />'
        f'<DETALHAMENTO-DE-ORIENTACOES-CONCLUIDAS-PARA-DOUTORADO '
        f'NOME-DO-ORIENTADO="{item.get("orientado", "Doutorando Teste")}" '
        f'TIPO-DE-ORIENTACAO="{item.get("tipo", "ORIENTADOR_PRINCIPAL")}" />'
        f'</ORIENTACOES-CONCLUIDAS-PARA-DOUTORADO>'
        for idx, item in enumerate(concluida_doutorado or [], start=1)
    )

    xml_content = (
        '<?xml version="1.0" encoding="ISO-8859-1" standalone="no"?>\n'
        f'<CURRICULO-VITAE NUMERO-IDENTIFICADOR="{lattes_id}">'
        f'<DADOS-GERAIS NOME-COMPLETO="{full_name}" />'
        f'<OUTRA-PRODUCAO>'
        f'<ORIENTACOES-CONCLUIDAS>{concluida_xml}</ORIENTACOES-CONCLUIDAS>'
        f'</OUTRA-PRODUCAO>'
        f'<DADOS-COMPLEMENTARES>'
        f'<ORIENTACOES-EM-ANDAMENTO>{andamento_xml}</ORIENTACOES-EM-ANDAMENTO>'
        f'</DADOS-COMPLEMENTARES>'
        f'</CURRICULO-VITAE>\n'
    )
    xml_path = target_dir / f'{lattes_id}.xml'
    xml_path.write_text(xml_content, encoding='iso-8859-1')
    return xml_path


def _fetch_guidances(pg_test_db: DatabaseHarness) -> list[tuple]:
    return pg_test_db.fetchall(
        """
        SELECT
            r.lattes_id,
            g.title,
            g.oriented,
            g.status,
            g.year,
            g.sequence_code
        FROM public.guidance g
        INNER JOIN public.researcher r ON r.id = g.researcher_id
        ORDER BY r.lattes_id, g.title, g.sequence_code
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
        em_andamento_mestrado=[
            {
                'seq': 1,
                'titulo': 'Orientacao A',
                'orientado': 'Aluno Um',
                'ano': '2024',
            }
        ],
    )
    _write_lattes_xml(
        xml_dir,
        '2222222222222222',
        'Maria Silva',
        concluida_doutorado=[
            {
                'seq': 2,
                'titulo': 'Orientacao B',
                'orientado': 'Aluno Dois',
                'ano': '2022',
            }
        ],
    )
    _write_lattes_xml(
        xml_dir,
        '3333333333333333',
        'Joao P. Alvares',
        em_andamento_mestrado=[
            {
                'seq': 3,
                'titulo': 'Orientacao C',
                'orientado': 'Aluno Tres',
                'ano': '2025',
            }
        ],
    )
    _write_lattes_xml(
        xml_dir,
        '9999999999999999',
        'Nao Cadastrado',
        em_andamento_mestrado=[
            {'seq': 4, 'titulo': 'Orientacao Ignorada', 'ano': '2024'}
        ],
    )

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows = _fetch_guidances(pg_test_db)
    assert rows == [
        (
            '1111111111111111',
            'Orientacao A',
            'Aluno Um',
            'Em andamento',
            2024,
            1,
        ),
        (
            '2222222222222222',
            'Orientacao B',
            'Aluno Dois',
            'Concluída',
            2022,
            2,
        ),
        (
            '3333333333333333',
            'Orientacao C',
            'Aluno Tres',
            'Em andamento',
            2025,
            3,
        ),
    ]


def test_idempotency_and_same_title_different_students(
    pg_test_db: DatabaseHarness, hop_runner, tmp_path: Path
):
    """Mesmo título para alunos distintos preserva ambos e é idempotente."""
    pg_test_db.insert_researcher('1111111111111111', 'Alice Silva')

    xml_dir = tmp_path / 'xml_dup'
    xml_dir.mkdir()
    _write_lattes_xml(
        xml_dir,
        '1111111111111111',
        'Alice Silva',
        em_andamento_mestrado=[
            {
                'seq': 1,
                'titulo': 'Tema Unico',
                'orientado': 'Aluno Um',
                'ano': '2024',
            },
            {
                'seq': 2,
                'titulo': 'Tema Unico',
                'orientado': 'Aluno Dois',
                'ano': '2024',
            },
        ],
    )

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_1 = _fetch_guidances(pg_test_db)
    assert len(rows_1) == 2

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_guidances(pg_test_db)
    assert rows_2 == rows_1


def test_update_existing_guidance(
    pg_test_db: DatabaseHarness, hop_runner, tmp_path: Path
):
    """Mudança de status de orientação atualiza o registro existente."""
    pg_test_db.insert_researcher('1111111111111111', 'Alice Silva')

    xml_dir = tmp_path / 'xml_upd'
    xml_dir.mkdir()
    _write_lattes_xml(
        xml_dir,
        '1111111111111111',
        'Alice Silva',
        em_andamento_mestrado=[
            {
                'seq': 10,
                'titulo': 'Pesquisa X',
                'orientado': 'Aluno X',
                'ano': '2023',
            }
        ],
    )
    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    assert _fetch_guidances(pg_test_db) == [
        ('1111111111111111', 'Pesquisa X', 'Aluno X', 'Em andamento', 2023, 10)
    ]

    _write_lattes_xml(
        xml_dir,
        '1111111111111111',
        'Alice Silva',
        concluida_doutorado=[
            {
                'seq': 11,
                'titulo': 'Pesquisa X',
                'orientado': 'Aluno X',
                'ano': '2024',
            }
        ],
    )
    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    assert _fetch_guidances(pg_test_db) == [
        ('1111111111111111', 'Pesquisa X', 'Aluno X', 'Concluída', 2024, 11)
    ]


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
    rows_1 = _fetch_guidances(pg_test_db)

    hop_runner(PIPELINE_RELPATH, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_guidances(pg_test_db)
    assert rows_2 == rows_1
