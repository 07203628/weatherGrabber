from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors

NOMBRE = "Diego Sanabria Martinez"
RESPUESTAS = [  # <-- EJEMPLO: SUSTITUYE POR DATOS REALES
    [4, 2, 5, 1, 4, 2, 5, 1, 4, 2],
    [5, 1, 4, 2, 5, 1, 4, 2, 5, 1],
    [4, 2, 4, 2, 4, 1, 5, 2, 4, 2],
    [5, 2, 5, 1, 4, 2, 4, 1, 5, 1],
    [4, 1, 5, 2, 5, 2, 5, 1, 4, 2],
]
PREGUNTAS = [
    "Creo que me gustaría usar esta aplicación con frecuencia.",
    "Encontré la aplicación innecesariamente compleja.",
    "Pensé que la aplicación era fácil de usar.",
    "Creo que necesitaría ayuda de un técnico para usarla.",
    "Las funciones de la aplicación están bien integradas.",
    "Pensé que había demasiada inconsistencia en la aplicación.",
    "Imagino que la mayoría aprendería a usarla muy rápido.",
    "Encontré la aplicación muy incómoda de usar.",
    "Me sentí muy seguro/a usando la aplicación.",
    "Necesité aprender muchas cosas antes de poder usarla.",
]


def sus(r):
    return sum((x - 1) if i % 2 == 0 else (5 - x) for i, x in enumerate(r)) * 2.5


def grade(s):
    return ("Excelente" if s >= 85 else "Buena" if s >= 73 else "Aceptable" if s >= 68
            else "Marginal" if s >= 51 else "Deficiente")


scores = [sus(r) for r in RESPUESTAS]
final = sum(scores) / len(scores)
st = getSampleStyleSheet()
els = [
    Paragraph("Métrica de usabilidad: System Usability Scale (SUS)", st["Title"]),
    Paragraph(f"Proyecto: Consulta Meteorológica (OpenWeatherMap, PyQt6) · Alumno: {NOMBRE}", st["Normal"]),
    Spacer(1, 12),
    Paragraph("1. ¿En qué consiste?", st["Heading2"]),
    Paragraph("SUS (John Brooke, 1986) es un cuestionario de 10 afirmaciones con escala Likert de 1 a 5 "
              "que mide la usabilidad percibida. Alterna afirmaciones positivas (impares) y negativas (pares) "
              "para reducir sesgos de respuesta, y es uno de los instrumentos reconocidos listados en la actividad.",
              st["Normal"]),
    Paragraph("2. Cálculo", st["Heading2"]),
    Paragraph("Preguntas impares: aporta (respuesta − 1). Preguntas pares: aporta (5 − respuesta). "
              "Se suman los 10 aportes (0–40) y se multiplican por 2.5, obteniendo 0–100 por persona. "
              "La calificación final es el promedio de todos los participantes. "
              "Interpretación: ≥85 excelente, ≥73 buena, ≥68 aceptable, ≥51 marginal, &lt;51 deficiente.",
              st["Normal"]),
    Paragraph("3. Aplicación al proyecto", st["Heading2"]),
    Paragraph(f"Se pidió a {len(RESPUESTAS)} usuarios completar tareas en la aplicación (iniciar sesión, "
              "configurar la API Key, consultar una ciudad, leer el pronóstico y exportar CSV/PDF) y después "
              "responder el cuestionario SUS.", st["Normal"]),
    Spacer(1, 8),
]
data = [["Pregunta"] + [f"P{i+1}" for i in range(10)] + ["SUS"]]
for n, (r, s) in enumerate(zip(RESPUESTAS, scores), 1):
    data.append([f"Usuario {n}"] + r + [f"{s:.1f}"])
t = Table(data)
t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .5, colors.grey),
                       ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
els += [t, Spacer(1, 10),
        Paragraph(f"<b>Calificación final de usabilidad: {final:.1f} / 100 ({grade(final)})</b>", st["Heading2"]),
        Paragraph("Cuestionario utilizado:", st["Heading3"])]
els += [Paragraph(f"{i+1}. {q}", st["Normal"]) for i, q in enumerate(PREGUNTAS)]
SimpleDocTemplate("metrica_usabilidad_SUS.pdf", pagesize=A4).build(els)
print(f"Listo: metrica_usabilidad_SUS.pdf  (SUS = {final:.1f})")
