import io
from xml.sax.saxutils import escape, quoteattr
from flask import has_app_context
from reportlab.lib.pagesizes import A4, LETTER, landscape
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, LongTable, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.utils import ImageReader

from app.utils.personalizacion import configuracion_y_logo
from app.utils.tiempo import ahora_bolivia


AZUL = colors.HexColor("#163257")
TINTA = colors.HexColor("#23364A")
LINEA = colors.HexColor("#D5DFE9")
MARGEN = 12 * mm


def documento_listado(buffer, pagesize, titulo, datos, logo_path=None):
    academia, logo_configurado = "Academia de Fútbol", None
    if has_app_context():
        config, logo_configurado = configuracion_y_logo()
        academia = config.nombre_academia or academia
    ruta_logo = logo_path or logo_configurado
    logo = ImageReader(ruta_logo) if ruta_logo else None
    emision = ahora_bolivia().strftime("%d/%m/%Y · %H:%M")
    doc = SimpleDocTemplate(
        buffer, pagesize=pagesize, title=titulo, author=academia,
        topMargin=26 * mm, bottomMargin=16 * mm, leftMargin=MARGEN, rightMargin=MARGEN,
    )
    ancho_util = doc.width - 12
    estilo_titulo = ParagraphStyle(
        "TituloListado", fontName="Helvetica-Bold", fontSize=21, leading=25,
        textColor=AZUL, spaceAfter=3 * mm, keepWithNext=True,
    )
    estilo_info = ParagraphStyle(
        "DatosListado", fontName="Helvetica", fontSize=9, leading=13,
        textColor=TINTA, keepWithNext=True,
    )
    elementos = [
        Paragraph(escape(titulo), estilo_titulo),
        Paragraph(" &nbsp;·&nbsp; ".join(escape(str(dato)) for dato in datos), estilo_info),
        Spacer(1, 4 * mm),
    ]
    estilo_marca = ParagraphStyle(
        "MarcaListado", fontName="Helvetica-Bold", fontSize=10, leading=11, textColor=AZUL,
    )

    estilo_pie = ParagraphStyle(
        "PieListado", fontName="Helvetica", fontSize=8, leading=9, textColor=TINTA,
    )

    def dibujar_pagina(canvas, documento):
        ancho, alto = documento.pagesize
        derecha = ancho - MARGEN
        canvas.saveState()
        inicio_marca = MARGEN
        if logo:
            canvas.drawImage(logo, MARGEN, alto - 21 * mm, 13 * mm, 13 * mm,
                             mask="auto", preserveAspectRatio=True, anchor="c")
            inicio_marca += 16 * mm
        marca = Paragraph(escape(academia), estilo_marca)
        _, alto_marca = marca.wrap(derecha - inicio_marca - 55 * mm, 18 * mm)
        marca.drawOn(canvas, inicio_marca, alto - 14 * mm - alto_marca / 2)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(TINTA)
        canvas.drawRightString(derecha, alto - 15 * mm, f"Emitido {emision} (Bolivia)")
        canvas.setStrokeColor(LINEA)
        canvas.line(MARGEN, alto - 23 * mm, derecha, alto - 23 * mm)
        canvas.line(MARGEN, 13 * mm, derecha, 13 * mm)
        if documento.page > 1:
            pie = Paragraph(escape(titulo), estilo_pie)
            _, alto_pie = pie.wrap(derecha - MARGEN - 28 * mm, 12 * mm)
            pie.drawOn(canvas, MARGEN, 10 * mm - alto_pie)
        canvas.drawRightString(derecha, 8 * mm, f"Página {documento.page}")
        canvas.restoreState()

    return doc, elementos, ancho_util, dibujar_pagina


def _es_columna_numeracion(encabezado) -> bool:
    texto = str(encabezado or "").strip().lower()
    return texto in {"n°", "nº", "n.º", "#"}


def _parrafo_celda(valor, estilo):
    texto = str(valor if valor is not None else "")
    if texto.lower().startswith(("http://", "https://")):
        return Paragraph(
            f'<link href={quoteattr(texto)} color="#0b57d0"><u>Abrir Google Maps</u></link>',
            estilo,
        )
    return Paragraph(escape(texto).replace("\n", "<br/>"), estilo)


def generar_tabla_pdf(
    titulo: str, encabezados: list, filas: list, orientacion="horizontal",
    tamano_pagina="a4", tamano_letra=9, logo_path=None, *, contexto=(), unidad="Registros",
) -> io.BytesIO:
    """Genera un PDF genérico con una tabla, usado para exportar listados
    (alumnos, pagos, convocatorias) respetando los filtros aplicados."""
    buffer = io.BytesIO()
    pagina_base = LETTER if tamano_pagina.lower() == "carta" else A4
    # Con muchas columnas la orientación vertical termina comprimiendo tanto
    # las celdas que el contenido parece solapado.
    usar_horizontal = orientacion == "horizontal" or len(encabezados) > 5
    pagesize = landscape(pagina_base) if usar_horizontal else pagina_base
    if len(encabezados) > 8:
        tamano_letra = min(tamano_letra, 7)
    doc, elementos, ancho_util, dibujar_pagina = documento_listado(
        buffer, pagesize, str(titulo or "Listado"),
        (f"{unidad}: {len(filas)}", *contexto), logo_path,
    )
    estilos = getSampleStyleSheet()

    estilo_celda = ParagraphStyle(
        "CeldaTabla", parent=estilos["BodyText"], fontName="Helvetica",
        fontSize=tamano_letra, leading=tamano_letra * 1.25, spaceAfter=0, textColor=TINTA,
    )
    estilo_cabecera = ParagraphStyle(
        "CabeceraTabla", parent=estilo_celda, fontName="Helvetica-Bold",
        textColor=colors.white,
    )

    # Calcula anchos proporcionales por contenido y los normaliza al ancho útil.
    # La tabla siempre cabe en la hoja; el texto largo se distribuye en líneas.
    pesos = []
    for indice, encabezado in enumerate(encabezados):
        valores = [str(encabezado)] + [str(fila[indice]) if indice < len(fila) else "" for fila in filas[:80]]
        pesos.append(max(8, min(28, max(len(valor) for valor in valores))))
    if len(encabezados) > 1 and _es_columna_numeracion(encabezados[0]):
        valores_numero = [str(encabezados[0])] + [str(fila[0]) for fila in filas if fila]
        ancho_numero = max(stringWidth(valor, "Helvetica", tamano_letra) for valor in valores_numero) + 4 * mm
        ancho_numero = max(8 * mm, min(13 * mm, ancho_numero))
        pesos_restantes = pesos[1:]
        total_restante = sum(pesos_restantes) or 1
        ancho_restante = ancho_util - ancho_numero
        anchos = [ancho_numero] + [ancho_restante * peso / total_restante for peso in pesos_restantes]
    else:
        total_pesos = sum(pesos) or 1
        anchos = [ancho_util * peso / total_pesos for peso in pesos]

    numerada = bool(encabezados and _es_columna_numeracion(encabezados[0]))
    estilo_numero = ParagraphStyle("NumeroListado", parent=estilo_celda, alignment=1)
    estilo_cabecera_numero = ParagraphStyle("CabeceraNumero", parent=estilo_cabecera, alignment=1)
    data = [[
        Paragraph(escape(str(valor)), estilo_cabecera_numero if numerada and indice == 0 else estilo_cabecera)
        for indice, valor in enumerate(encabezados)
    ]]
    data.extend([
        [
            _parrafo_celda(
                fila[indice] if indice < len(fila) else "",
                estilo_numero if numerada and indice == 0 else estilo_celda,
            )
            for indice in range(len(encabezados))
        ]
        for fila in filas
    ])
    if not filas:
        data.append([Paragraph("No hay registros para esta selección.", estilo_celda)] + [""] * (len(encabezados) - 1))
    tabla = LongTable(data, colWidths=anchos, repeatRows=1, hAlign="LEFT", splitInRow=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), tamano_letra),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.35, LINEA),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FB")]),
    ]))
    if numerada:
        tabla.setStyle(TableStyle([
            ("ALIGN", (0, 0), (0, -1), "CENTER"),
            ("LEFTPADDING", (0, 0), (0, -1), 2),
            ("RIGHTPADDING", (0, 0), (0, -1), 2),
        ]))
    if not filas:
        tabla.setStyle(TableStyle([("SPAN", (0, 1), (-1, 1))]))
    elementos.append(tabla)

    doc.build(elementos, onFirstPage=dibujar_pagina, onLaterPages=dibujar_pagina)
    buffer.seek(0)
    return buffer
