"""Camada 2: Testes de integração das 5 pipelines ImportBasic*."""

import shutil
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT, DatabaseHarness

pytestmark = pytest.mark.integration


def _seed_brazil(pg_test_db: DatabaseHarness) -> None:
    pg_test_db.execute(
        """
        INSERT INTO public.country (name, name_pt, alpha_2_code, alpha_3_code)
        VALUES ('Brazil', 'Brasil', 'BR', 'BRA')
        """
    )


def _write_basic_xml(
    target_dir: Path,
    lattes_id: str,
    full_name: str,
    **sections: list[dict],
) -> Path:
    articles = sections.get('articles')
    books = sections.get('books')
    chapters = sections.get('chapters')
    texts = sections.get('texts')
    events = sections.get('events')
    art_xml = ''.join(
        f'<ARTIGO-PUBLICADO SEQUENCIA-PRODUCAO="{a.get("seq", i)}">'
        f'<DADOS-BASICOS-DO-ARTIGO TITULO-DO-ARTIGO="{a["titulo"]}" '
        f'ANO-DO-ARTIGO="{a.get("ano", "2024")}" IDIOMA="Português" '
        f'MEIO-DE-DIVULGACAO="MEIO_DIGITAL" FLAG-RELEVANCIA="NAO" '
        f'FLAG-DIVULGACAO-CIENTIFICA="NAO" NATUREZA="COMPLETO" />'
        f'<DETALHAMENTO-DO-ARTIGO TITULO-DO-PERIODICO-OU-REVISTA="Revista X" '
        f'ISSN="12345678" VOLUME="1" SERIE="1" '
        f'PAGINA-INICIAL="1" PAGINA-FINAL="10" FASCICULO="1" />'
        f'<AUTORES NOME-PARA-CITACAO="SILVA, M." />'
        f'</ARTIGO-PUBLICADO>'
        for i, a in enumerate(articles or [], start=1)
    )
    book_xml = ''.join(
        f'<LIVRO-PUBLICADO-OU-ORGANIZADO '
        f'SEQUENCIA-PRODUCAO="{b.get("seq", i)}">'
        f'<DADOS-BASICOS-DO-LIVRO TITULO-DO-LIVRO="{b["titulo"]}" '
        f'ANO="{b.get("ano", "2024")}" IDIOMA="Português" '
        f'MEIO-DE-DIVULGACAO="IMPRESSO" FLAG-RELEVANCIA="NAO" '
        f'FLAG-DIVULGACAO-CIENTIFICA="NAO" NATUREZA="LIVRO_PUBLICADO" '
        f'PAIS-DE-PUBLICACAO="Brasil" />'
        f'<DETALHAMENTO-DO-LIVRO NUMERO-DE-VOLUMES="1" ISBN="9780000000" '
        f'NOME-DA-EDITORA="Editora Teste" CIDADE-DA-EDITORA="Salvador" />'
        f'<AUTORES NOME-PARA-CITACAO="SILVA, M." />'
        f'</LIVRO-PUBLICADO-OU-ORGANIZADO>'
        for i, b in enumerate(books or [], start=1)
    )
    chap_xml = ''.join(
        f'<CAPITULO-DE-LIVRO-PUBLICADO SEQUENCIA-PRODUCAO="{c.get("seq", i)}">'
        f'<DADOS-BASICOS-DO-CAPITULO '
        f'TITULO-DO-CAPITULO-DO-LIVRO="{c["titulo"]}" '
        f'ANO="{c.get("ano", "2024")}" IDIOMA="Português" '
        f'MEIO-DE-DIVULGACAO="IMPRESSO" FLAG-RELEVANCIA="NAO" '
        f'FLAG-DIVULGACAO-CIENTIFICA="NAO" NATUREZA="LIVRO" '
        f'PAIS-DE-PUBLICACAO="Brasil" />'
        f'<DETALHAMENTO-DO-CAPITULO TITULO-DO-LIVRO="Livro Base" '
        f'ISBN="9780000001" PAGINA-INICIAL="1" PAGINA-FINAL="20" '
        f'NOME-DA-EDITORA="Editora Teste" />'
        f'</CAPITULO-DE-LIVRO-PUBLICADO>'
        for i, c in enumerate(chapters or [], start=1)
    )
    text_xml = ''.join(
        f'<TEXTO-EM-JORNAL-OU-REVISTA SEQUENCIA-PRODUCAO="{t.get("seq", i)}">'
        f'<DADOS-BASICOS-DO-TEXTO TITULO-DO-TEXTO="{t["titulo"]}" '
        f'ANO-DO-TEXTO="{t.get("ano", "2024")}" IDIOMA="Português" '
        f'MEIO-DE-DIVULGACAO="MEIO_DIGITAL" FLAG-RELEVANCIA="NAO" '
        f'FLAG-DIVULGACAO-CIENTIFICA="NAO" NATUREZA="JORNAL" '
        f'PAIS-DE-PUBLICACAO="Brasil" />'
        f'</TEXTO-EM-JORNAL-OU-REVISTA>'
        for i, t in enumerate(texts or [], start=1)
    )
    ev_xml = ''.join(
        f'<TRABALHO-EM-EVENTOS SEQUENCIA-PRODUCAO="{e.get("seq", i)}">'
        f'<DADOS-BASICOS-DO-TRABALHO TITULO-DO-TRABALHO="{e["titulo"]}" '
        f'ANO-DO-TRABALHO="{e.get("ano", "2024")}" IDIOMA="Português" '
        f'MEIO-DE-DIVULGACAO="MEIO_DIGITAL" FLAG-RELEVANCIA="NAO" '
        f'FLAG-DIVULGACAO-CIENTIFICA="NAO" NATUREZA="COMPLETO" '
        f'PAIS-DO-EVENTO="Brasil" />'
        f'</TRABALHO-EM-EVENTOS>'
        for i, e in enumerate(events or [], start=1)
    )

    xml_content = (
        '<?xml version="1.0" encoding="ISO-8859-1" standalone="no"?>\n'
        f'<CURRICULO-VITAE NUMERO-IDENTIFICADOR="{lattes_id}">'
        f'<DADOS-GERAIS NOME-COMPLETO="{full_name}" '
        f'PAIS-DE-NASCIMENTO="Brasil" />'
        f'<PRODUCAO-BIBLIOGRAFICA>'
        f'<ARTIGOS-PUBLICADOS>{art_xml}</ARTIGOS-PUBLICADOS>'
        f'<LIVROS-E-CAPITULOS>'
        f'<LIVROS-PUBLICADOS-OU-ORGANIZADOS>{book_xml}'
        f'</LIVROS-PUBLICADOS-OU-ORGANIZADOS>'
        f'<CAPITULOS-DE-LIVROS-PUBLICADOS>{chap_xml}'
        f'</CAPITULOS-DE-LIVROS-PUBLICADOS>'
        f'</LIVROS-E-CAPITULOS>'
        f'<TEXTOS-EM-JORNAIS-OU-REVISTAS>{text_xml}'
        f'</TEXTOS-EM-JORNAIS-OU-REVISTAS>'
        f'<TRABALHOS-EM-EVENTOS>{ev_xml}</TRABALHOS-EM-EVENTOS>'
        f'</PRODUCAO-BIBLIOGRAFICA>'
        f'</CURRICULO-VITAE>\n'
    )
    xml_path = target_dir / f'{lattes_id}.xml'
    xml_path.write_text(xml_content, encoding='iso-8859-1')
    return xml_path


BASIC_SPECS = [
    (
        'pipelines/ProductionData/ImportBasicArticle.hpl',
        'ARTICLE',
        'articles',
    ),
    ('pipelines/ProductionData/ImportBasicBook.hpl', 'BOOK', 'books'),
    (
        'pipelines/ProductionData/ImportBasicBookChapter.hpl',
        'BOOK_CHAPTER',
        'chapters',
    ),
    (
        'pipelines/ProductionData/ImportBasicTextInNewspaperMagazine.hpl',
        'TEXT_IN_NEWSPAPER_MAGAZINE',
        'texts',
    ),
    (
        'pipelines/ProductionData/ImportBasicWorkInEvent.hpl',
        'WORK_IN_EVENT',
        'events',
    ),
]


def _fetch_bp(pg_test_db: DatabaseHarness, bp_type: str) -> list[tuple]:
    return pg_test_db.fetchall(
        """
        SELECT r.lattes_id, bp.title, bp.sequence_code
        FROM public.bibliographic_production bp
        INNER JOIN public.researcher r ON r.id = bp.researcher_id
        WHERE bp.type = %s
        ORDER BY r.lattes_id, bp.title, bp.sequence_code
        """,
        (bp_type,),
    )


@pytest.mark.parametrize('spec', BASIC_SPECS)
def test_basic_clean_load_homonyms_and_idempotency(
    pg_test_db: DatabaseHarness,
    hop_runner,
    tmp_path: Path,
    spec: tuple[str, str, str],
):
    """Homônimos, grafia divergente e idempotência em ImportBasic*."""
    pipeline, bp_type, field = spec
    _seed_brazil(pg_test_db)
    pg_test_db.insert_researcher('1111111111111111', 'Maria Silva')
    pg_test_db.insert_researcher('2222222222222222', 'Maria Silva')
    pg_test_db.insert_researcher('3333333333333333', 'João Pedro Álvares')

    xml_dir = tmp_path / f'xml_{bp_type.lower()}'
    xml_dir.mkdir()
    _write_basic_xml(
        xml_dir,
        '1111111111111111',
        'Maria Silva',
        **{
            field: [
                {'seq': 1, 'titulo': 'Producao Um'},
                {'seq': 1, 'titulo': 'Producao Um'},
            ]
        },
    )
    _write_basic_xml(
        xml_dir,
        '2222222222222222',
        'Maria Silva',
        **{field: [{'seq': 2, 'titulo': 'Producao Dois'}]},
    )
    _write_basic_xml(
        xml_dir,
        '3333333333333333',
        'Joao P. Alvares',
        **{field: [{'seq': 3, 'titulo': 'Producao Tres'}]},
    )
    _write_basic_xml(
        xml_dir,
        '9999999999999999',
        'Nao Cadastrado',
        **{field: [{'seq': 4, 'titulo': 'Producao Ignorada'}]},
    )

    hop_runner(pipeline, xml_dir=xml_dir).assert_success()
    rows_1 = _fetch_bp(pg_test_db, bp_type)
    assert rows_1 == [
        ('1111111111111111', 'Producao Um', 1),
        ('2222222222222222', 'Producao Dois', 2),
        ('3333333333333333', 'Producao Tres', 3),
    ]

    hop_runner(pipeline, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_bp(pg_test_db, bp_type)
    assert rows_2 == rows_1


@pytest.mark.parametrize('spec', [(p, t) for p, t, _ in BASIC_SPECS])
def test_basic_sample_lattes_xml_batch_idempotency(
    pg_test_db: DatabaseHarness,
    hop_runner,
    tmp_path: Path,
    spec: tuple[str, str],
):
    """Executa 2x sobre amostra real de XMLs garantindo determinismo."""
    pipeline, bp_type = spec
    sample_dir = PROJECT_ROOT / 'datasets' / 'lattes_xml'
    sample_xmls = sorted(sample_dir.glob('*.xml'))[:5]
    if not sample_xmls:
        pytest.skip('Sem XMLs de amostra em datasets/lattes_xml')

    _seed_brazil(pg_test_db)
    xml_dir = tmp_path / f'xml_sample_{bp_type.lower()}'
    xml_dir.mkdir()
    for p in sample_xmls:
        shutil.copy2(p, xml_dir / p.name)
        pg_test_db.insert_researcher(p.stem, f'Pesquisador {p.stem}')

    hop_runner(pipeline, xml_dir=xml_dir).assert_success()
    rows_1 = _fetch_bp(pg_test_db, bp_type)

    hop_runner(pipeline, xml_dir=xml_dir).assert_success()
    rows_2 = _fetch_bp(pg_test_db, bp_type)
    assert rows_2 == rows_1
