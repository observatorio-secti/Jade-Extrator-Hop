"""Camada 2: Testes de integração de ImportProductionArticle/Book/Chapter."""

import shutil
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT, DatabaseHarness
from tests.integration.test_import_bibliographic_basic import (
    _seed_brazil,
    _write_basic_xml,
)

pytestmark = pytest.mark.integration


def _seed_magazine(pg_test_db: DatabaseHarness) -> None:
    pg_test_db.execute(
        """
        INSERT INTO public.periodical_magazine
            (name, issn, qualis, reference_period)
        VALUES ('Revista X', '12345678', 'A1', '2021-2024')
        """
    )


PROD_SPECS = [
    (
        'pipelines/ProductionData/ImportBasicArticle.hpl',
        'pipelines/ProductionData/ImportProductionArticle.hpl',
        'bibliographic_production_article',
        'articles',
    ),
    (
        'pipelines/ProductionData/ImportBasicBook.hpl',
        'pipelines/ProductionData/ImportProductionBook.hpl',
        'bibliographic_production_book',
        'books',
    ),
    (
        'pipelines/ProductionData/ImportBasicBookChapter.hpl',
        'pipelines/ProductionData/ImportProductionBookChapter.hpl',
        'bibliographic_production_book_chapter',
        'chapters',
    ),
]


def _fetch_prod_rows(
    pg_test_db: DatabaseHarness, detail_table: str
) -> list[tuple]:
    return pg_test_db.fetchall(
        f"""
        SELECT r.lattes_id, bp.title, bp.sequence_code
        FROM public.{detail_table} d
        INNER JOIN public.bibliographic_production bp
            ON bp.id = d.bibliographic_production_id
        INNER JOIN public.researcher r ON r.id = bp.researcher_id
        ORDER BY r.lattes_id, bp.title, bp.sequence_code
        """
    )


@pytest.mark.parametrize('spec', PROD_SPECS)
def test_production_clean_load_homonyms_and_idempotency(
    pg_test_db: DatabaseHarness,
    hop_runner,
    tmp_path: Path,
    spec: tuple[str, str, str, str],
):
    """ImportProduction* associa detalhes por lattes_id sem colisão."""
    basic_pipe, prod_pipe, detail_table, field = spec
    _seed_brazil(pg_test_db)
    _seed_magazine(pg_test_db)
    pg_test_db.insert_researcher('1111111111111111', 'Maria Silva')
    pg_test_db.insert_researcher('2222222222222222', 'Maria Silva')
    pg_test_db.insert_researcher('3333333333333333', 'João Pedro Álvares')

    xml_dir = tmp_path / f'xml_{detail_table}'
    xml_dir.mkdir()
    _write_basic_xml(
        xml_dir,
        '1111111111111111',
        'Maria Silva',
        **{field: [{'seq': 1, 'titulo': 'Titulo Igual'}]},
    )
    _write_basic_xml(
        xml_dir,
        '2222222222222222',
        'Maria Silva',
        **{field: [{'seq': 1, 'titulo': 'Titulo Igual'}]},
    )
    _write_basic_xml(
        xml_dir,
        '3333333333333333',
        'Joao P. Alvares',
        **{field: [{'seq': 2, 'titulo': 'Titulo Diferente'}]},
    )

    hop_runner(basic_pipe, xml_dir=xml_dir).assert_success()
    hop_runner(prod_pipe, xml_dir=xml_dir).assert_success()

    rows_1 = _fetch_prod_rows(pg_test_db, detail_table)
    assert rows_1 == [
        ('1111111111111111', 'Titulo Igual', 1),
        ('2222222222222222', 'Titulo Igual', 1),
        ('3333333333333333', 'Titulo Diferente', 2),
    ]

    hop_runner(prod_pipe, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_prod_rows(pg_test_db, detail_table)
    assert rows_2 == rows_1


@pytest.mark.parametrize('spec', [(b, p, d) for b, p, d, _ in PROD_SPECS])
def test_production_sample_lattes_xml_batch_idempotency(
    pg_test_db: DatabaseHarness,
    hop_runner,
    tmp_path: Path,
    spec: tuple[str, str, str],
):
    """Executa 2x sobre amostra real de XMLs garantindo determinismo."""
    basic_pipe, prod_pipe, detail_table = spec
    sample_dir = PROJECT_ROOT / 'datasets' / 'lattes_xml'
    sample_xmls = sorted(sample_dir.glob('*.xml'))[:5]
    if not sample_xmls:
        pytest.skip('Sem XMLs de amostra em datasets/lattes_xml')

    _seed_brazil(pg_test_db)
    _seed_magazine(pg_test_db)
    xml_dir = tmp_path / f'xml_sample_{detail_table}'
    xml_dir.mkdir()
    for p in sample_xmls:
        shutil.copy2(p, xml_dir / p.name)
        pg_test_db.insert_researcher(p.stem, f'Pesquisador {p.stem}')

    hop_runner(basic_pipe, xml_dir=xml_dir).assert_success()
    hop_runner(prod_pipe, xml_dir=xml_dir).assert_success()
    rows_1 = _fetch_prod_rows(pg_test_db, detail_table)

    hop_runner(prod_pipe, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_prod_rows(pg_test_db, detail_table)
    assert rows_2 == rows_1
