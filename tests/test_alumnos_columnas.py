from datetime import date

from app.extensions import db
from app.models import Alumno, Categoria, Equipo, Campeonato


def _extraer_encabezados(html: str) -> list[str]:
    import re
    thead = re.search(r"<thead[^>]*>([\s\S]*?)</thead>", html)
    assert thead is not None
    return re.findall(r"<th[^>]*>(.*?)</th>", thead.group(1))


def test_listado_alumnos_muestra_solo_columnas_por_defecto_sin_filtros(client, app):
    with app.app_context():
        cat = Categoria.query.first()
        db.session.add(Alumno(
            nombre="Nicolás",
            apellido="Arze Mendoza",
            fecha_nacimiento=date(2011, 5, 10),
            posicion="POR",
            turno="Mañana",
            beca="Ninguna",
            sexo="M",
            categoria=cat,
            estado="Activo",
        ))
        db.session.commit()

    resp = client.get("/alumnos/")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    headers = _extraer_encabezados(html)

    assert headers == [
        "Nombre",
        "Apellido",
        "Foto",
        "Categoría",
        "Estado mensualidad",
        "WhatsApp",
    ]
    assert "<strong>Nicolás</strong>" in html
    assert "<strong>Arze Mendoza</strong>" in html
    assert "celdas.length < 13" not in html


def test_listado_alumnos_muestra_columna_dinamica_al_aplicar_filtros(client, app):
    with app.app_context():
        cat = Categoria.query.first()
        eq = Equipo(nombre="Sub-15 A", categoria=cat, es_rival=False)
        camp = Campeonato(nombre="Copa Apertura", fecha_inicio=date(2026, 4, 1))
        db.session.add_all([eq, camp])
        db.session.flush()
        al = Alumno(
            nombre="Franco",
            apellido="Benítez Murillo",
            fecha_nacimiento=date(2011, 6, 15),
            posicion="DEF",
            turno="Noche",
            beca="Media",
            sexo="M",
            categoria=cat,
            estado="Activo",
        )
        al.equipos.append(eq)
        db.session.add(al)
        db.session.commit()
        id_al = al.id_alumno
        id_eq = eq.id_equipo
        id_camp = camp.id_campeonato

    # Filtro por posición (+ estado=Activo por defecto desde formulario HTMX)
    resp_pos = client.get(
        "/alumnos/?posicion=DEF&estado=Activo",
        headers={"HX-Request": "true"},
    )
    assert resp_pos.status_code == 200
    headers_pos = _extraer_encabezados(resp_pos.data.decode("utf-8"))
    assert headers_pos == [
        "Nombre",
        "Apellido",
        "Foto",
        "Categoría",
        "Posición",
        "Estado mensualidad",
        "WhatsApp",
    ]

    resp_turno = client.get(
        "/alumnos/?turno=Noche&estado=Activo",
        headers={"HX-Request": "true"},
    )
    assert resp_turno.status_code == 200
    assert "Turno" in _extraer_encabezados(resp_turno.get_data(as_text=True))
    assert "<td>Noche</td>" in resp_turno.get_data(as_text=True)

    resp_limpia = client.get(
        "/alumnos/?turno=&estado=Activo&orden=alfabetico",
        headers={"HX-Request": "true"},
    )
    assert _extraer_encabezados(resp_limpia.get_data(as_text=True)) == [
        "Nombre", "Apellido", "Foto", "Categoría", "Estado mensualidad", "WhatsApp",
    ]

    # Múltiples filtros activos simultáneos
    resp_multi = client.get(
        f"/alumnos/?id_alumno={id_al}&edad=15&beca=Media&sexo=M&estado=Retirado&id_campeonato={id_camp}&id_equipo={id_eq}",
        headers={"HX-Request": "true"},
    )
    assert resp_multi.status_code == 200
    html_multi = resp_multi.data.decode("utf-8")
    headers_multi = _extraer_encabezados(html_multi)
    assert headers_multi == [
        "ID",
        "Nombre",
        "Apellido",
        "Foto",
        "Categoría",
        "Edad",
        "Beca",
        "Sexo",
        "Estado",
        "Campeonatos activos",
        "Estado mensualidad",
        "Equipos",
        "WhatsApp",
    ]
    assert f'colspan="{len(headers_multi)}"' in html_multi
