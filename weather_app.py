
import os
import sys
import csv
import datetime
import collections

import psutil
import requests
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QSettings, QUrl, QRectF, QPointF
from PyQt6.QtGui import (QPixmap, QPainter, QColor, QIcon, QBrush, QPen, QDesktopServices,
                         QPdfWriter, QTextDocument, QPageSize, QPalette)
from PyQt6.QtWidgets import (QApplication, QWidget, QMainWindow, QDialog, QLabel, QLineEdit,
                             QPushButton, QProgressBar, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QFrame, QMessageBox, QFileDialog, QStatusBar)

# ----------------------------- CONFIGURACIÓN -----------------------------
NOMBRE_ALUMNO = "Diego Sanabria"
LOGIN_USER, LOGIN_PASS = "admin", "1234"  # credenciales de la ventana de login
MAX_INTENTOS = 2
API_BASE = "https://api.openweathermap.org/data/2.5/"
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]

def resource_path(rel):
    """Ruta válida tanto en desarrollo como dentro del .exe de PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


STYLE = """
QWidget { font-family: 'Segoe UI', sans-serif; font-size: 10pt; color: #1a1a1a; }
QMainWindow, QDialog { background: #f4f4f4; }
QStatusBar, QMessageBox { color: #1a1a1a; background: #f4f4f4; }
QMessageBox QLabel { color: #1a1a1a; }
QPushButton { background: #fff; color: #1a1a1a; border: 2px solid #333; padding: 5px 12px; font-weight: bold; }
QPushButton#primary { background: #222; color: #fff; }
QPushButton:hover { background: #ddd; color: #1a1a1a; } QPushButton#primary:hover { background: #444; }
QLineEdit { border: 1px solid #888; padding: 5px; background: #fff; color: #1a1a1a; }
QFrame#card { background: #fff; border: 2px solid #555; }
QLabel#hint { color: #666; font-style: italic; font-size: 8pt; }
QLabel#error { background: #fde8e8; color: #b00020; border: 1px solid #d33; padding: 6px; }
"""


# ----------------------------- GRÁFICOS LOCALES -----------------------------
def load_logo(name="logo.png", width=None):
    pm = QPixmap(resource_path(os.path.join("assets", name)))
    if width and not pm.isNull():
        pm = pm.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
    return pm


def weather_pixmap(main, size=96):
    """Imagen dibujada en local según la condición (sin descargar nada)."""
    s = size
    pm = QPixmap(s, s); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)

    def sun(cx, cy, r):
        p.setBrush(QColor("#ffb703")); p.drawEllipse(QPointF(cx, cy), r, r)

    def cloud(color="#cfd8dc", dy=0):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(s * .38, s * (.5 + dy)), s * .18, s * .18)
        p.drawEllipse(QPointF(s * .6, s * (.45 + dy)), s * .22, s * .22)
        p.drawRoundedRect(QRectF(s * .2, s * (.5 + dy), s * .62, s * .2), s * .1, s * .1)

    if main == "Clear":
        sun(s / 2, s / 2, s * .28)
        p.setPen(QPen(QColor("#ffb703"), s * .04))
        import math
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(s / 2 + math.cos(a) * s * .36, s / 2 + math.sin(a) * s * .36),
                       QPointF(s / 2 + math.cos(a) * s * .46, s / 2 + math.sin(a) * s * .46))
    elif main == "Clouds":
        sun(s * .35, s * .32, s * .17); cloud("#b0bec5", .08)
    elif main in ("Rain", "Drizzle", "Thunderstorm"):
        cloud("#78909c", -.08)
        p.setPen(QPen(QColor("#1976d2"), s * .04))
        for x in (.32, .5, .68):
            p.drawLine(QPointF(s * x, s * .72), QPointF(s * (x - .05), s * .88))
        if main == "Thunderstorm":
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#ffd600"))
            from PyQt6.QtGui import QPolygonF
            p.drawPolygon(QPolygonF([QPointF(s * .52, s * .55), QPointF(s * .4, s * .8),
                                     QPointF(s * .5, s * .78), QPointF(s * .44, s * .95),
                                     QPointF(s * .64, s * .68), QPointF(s * .54, s * .7)]))
    elif main == "Snow":
        cloud("#b0bec5", -.08)
        p.setBrush(QColor("#fff")); p.setPen(QPen(QColor("#90a4ae"), 1))
        for x in (.3, .5, .7):
            p.drawEllipse(QPointF(s * x, s * .82), s * .04, s * .04)
    else:  # niebla / otros
        p.setPen(QPen(QColor("#90a4ae"), s * .05))
        for y in (.35, .5, .65, .8):
            p.drawLine(QPointF(s * .2, s * y), QPointF(s * .8, s * y))
    p.end()
    return pm


SUGERENCIAS = {
    "Clear": "Cielo despejado: usa protector solar y mantente hidratado.",
    "Clouds": "Nublado: temperatura agradable para actividades al aire libre.",
    "Rain": "Lluvia: lleva paraguas o impermeable.",
    "Drizzle": "Llovizna: una chamarra ligera es suficiente.",
    "Thunderstorm": "Tormenta eléctrica: evita permanecer al aire libre.",
    "Snow": "Nieve: abrígate y ten precaución en superficies resbalosas.",
}


# ----------------------------- HILO DE RED -----------------------------
class WeatherWorker(QThread):
    ok = pyqtSignal(dict)
    fail = pyqtSignal(str)

    def __init__(self, city, key):
        super().__init__()
        self.city, self.key = city, key

    def _get(self, endpoint):
        r = requests.get(API_BASE + endpoint, timeout=10,
                         params={"q": self.city, "appid": self.key, "units": "metric", "lang": "es"})
        if r.status_code == 401:
            raise RuntimeError("API Key rechazada por el servidor (401). Verifícala.")
        if r.status_code == 404:
            raise RuntimeError(f"Ciudad no encontrada: '{self.city}'.")
        r.raise_for_status()
        return r.json()

    def run(self):
        try:
            cur = self._get("weather")
            fc = self._get("forecast")
            days = collections.OrderedDict()
            for it in fc["list"]:
                d = datetime.datetime.fromtimestamp(it["dt"]).date()
                e = days.setdefault(d, {"min": 99, "max": -99, "main": it["weather"][0]["main"]})
                e["min"] = min(e["min"], it["main"]["temp_min"])
                e["max"] = max(e["max"], it["main"]["temp_max"])
                if datetime.datetime.fromtimestamp(it["dt"]).hour >= 12 and not e.get("set"):
                    e["main"], e["set"] = it["weather"][0]["main"], True
            forecast = [{"date": d, **v} for d, v in list(days.items())[:5]]
            self.ok.emit({
                "city": f'{cur["name"]}, {cur["sys"].get("country", "")}',
                "cond": cur["weather"][0]["description"].capitalize(),
                "main": cur["weather"][0]["main"],
                "temp": cur["main"]["temp"], "hum": cur["main"]["humidity"],
                "wind": cur["wind"]["speed"], "feels": cur["main"]["feels_like"],
                "updated": datetime.datetime.fromtimestamp(cur["dt"]),
                "forecast": forecast})
        except requests.exceptions.RequestException:
            self.fail.emit("Sin conexión o tiempo de espera agotado.")
        except Exception as e:
            self.fail.emit(str(e))


# ----------------------------- SPLASH -----------------------------
class Splash(QWidget):
    done = pyqtSignal()
    DURATION = 5000

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(460, 440)
        self.setStyleSheet("background:#f4f7fa; color:#0b2e4f;")
        lay = QVBoxLayout(self)
        logo = QLabel(); logo.setPixmap(load_logo("logo.png", 340)); logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("Consulta Meteorológica"); title.setStyleSheet("font-size:13pt;font-weight:bold;")
        name = QLabel(NOMBRE_ALUMNO)
        for w in (title, name):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.load = QProgressBar(); self.ram = QProgressBar(); self.cpu = QProgressBar()
        self.load.setFormat("Cargando… %p%"); self.ram.setFormat("RAM %p%"); self.cpu.setFormat("CPU %p%")
        for b in (self.load, self.ram, self.cpu):
            b.setRange(0, 100); b.setStyleSheet(
                "QProgressBar{background:#dbe5ee;border:none;text-align:center;color:#0b2e4f;height:18px;}"
                "QProgressBar::chunk{background:#29a9e1;}")
        for w in (logo, title, name, self.load, self.ram, self.cpu):
            lay.addWidget(w)
        psutil.cpu_percent(None)
        self.elapsed = 0
        self.t = QTimer(self); self.t.timeout.connect(self.tick); self.t.start(100)

    def tick(self):
        self.elapsed += 100
        self.load.setValue(min(100, self.elapsed * 100 // self.DURATION))
        self.ram.setValue(int(psutil.virtual_memory().percent))
        self.cpu.setValue(int(psutil.cpu_percent(None)))
        if self.elapsed >= self.DURATION:
            self.t.stop(); self.done.emit()


# ----------------------------- LOGIN -----------------------------
class LoginDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Inicio de sesión")
        self.setFixedWidth(340)
        self.fails = 0
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Usuario:"))
        self.user = QLineEdit(); lay.addWidget(self.user)
        lay.addWidget(QLabel("Contraseña:"))
        self.pw = QLineEdit(); self.pw.setEchoMode(QLineEdit.EchoMode.Password); lay.addWidget(self.pw)
        self.msg = QLabel(""); self.msg.setObjectName("error"); self.msg.hide(); lay.addWidget(self.msg)
        btn = QPushButton("Ingresar"); btn.setObjectName("primary"); btn.clicked.connect(self.check)
        self.pw.returnPressed.connect(self.check)
        lay.addWidget(btn)

    def check(self):
        if self.user.text() == LOGIN_USER and self.pw.text() == LOGIN_PASS:
            self.accept(); return
        self.fails += 1
        if self.fails >= MAX_INTENTOS:
            QMessageBox.critical(self, "Acceso denegado",
                                 f"{MAX_INTENTOS} intentos fallidos. Inicio de sesión cancelado.")
            self.reject(); return
        self.msg.setText(f"Credenciales incorrectas. Intentos restantes: {MAX_INTENTOS - self.fails}")
        self.msg.show(); self.pw.clear()


# ----------------------------- DIÁLOGO API KEY -----------------------------
class ApiKeyDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurar API Key")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Ingresa tu API Key de OpenWeatherMap:"))
        self.edit = QLineEdit(); self.edit.setEchoMode(QLineEdit.EchoMode.Password); lay.addWidget(self.edit)
        h = QLabel("La key se guarda de forma local y se usa como parámetro appid."); h.setObjectName("hint")
        lay.addWidget(h)
        link = QLabel('<a href="https://home.openweathermap.org/api_keys">'
                      '¿No tienes una? Genérala en openweathermap.org → API keys</a>')
        link.setOpenExternalLinks(True); lay.addWidget(link)
        self.err = QLabel("Error: la API Key está vacía o es demasiado corta.")
        self.err.setObjectName("error"); self.err.hide(); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        c = QPushButton("Cancelar"); c.clicked.connect(self.reject)
        g = QPushButton("Guardar"); g.setObjectName("primary"); g.clicked.connect(self.save)
        row.addWidget(c); row.addWidget(g); lay.addLayout(row)

    def save(self):
        if len(self.edit.text().strip()) < 20:
            self.err.show(); return
        self.accept()

    def key(self):
        return self.edit.text().strip()


# ----------------------------- VENTANA PRINCIPAL -----------------------------
def card(title, big=True):
    f = QFrame(); f.setObjectName("card")
    l = QVBoxLayout(f)
    t = QLabel(title); t.setObjectName("hint"); t.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v = QLabel("—"); v.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.setStyleSheet(f"font-size:{'16' if big else '10'}pt;font-weight:bold;")
    l.addWidget(t); l.addWidget(v)
    return f, v


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Consulta meteorológica · OpenWeatherMap")
        self.settings = QSettings("ConsultaMeteo", "App")
        self.api_key = self.settings.value("api_key", "", str)
        self.data = None
        root = QWidget(); self.setCentralWidget(root)
        lay = QVBoxLayout(root)

        g = QGridLayout()
        g.addWidget(QLabel("<b>API Key:</b>"), 0, 0)
        self.key_edit = QLineEdit(); self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setReadOnly(True); self.key_edit.setText(self.api_key)
        g.addWidget(self.key_edit, 0, 1)
        b = QPushButton("Configurar"); b.clicked.connect(self.configure); g.addWidget(b, 0, 2)
        g.addWidget(QLabel("<b>Ciudad:</b>"), 1, 0)
        self.city = QLineEdit(); self.city.setText("Querétaro, MX"); self.city.returnPressed.connect(self.query)
        g.addWidget(self.city, 1, 1)
        self.btn_q = QPushButton("Consultar"); self.btn_q.setObjectName("primary")
        self.btn_q.clicked.connect(self.query); g.addWidget(self.btn_q, 1, 2)
        h = QLabel("Escribe la ciudad (y país opcional) y pulsa Consultar"); h.setObjectName("hint")
        g.addWidget(h, 2, 1)
        lay.addLayout(g)

        # tarjeta actual
        cur = QFrame(); cur.setObjectName("card"); cl = QVBoxLayout(cur)
        top = QHBoxLayout()
        self.lbl_city = QLabel("—"); self.lbl_city.setStyleSheet("font-size:14pt;font-weight:bold;")
        self.lbl_cond = QLabel("Condición: —"); self.lbl_cond.setObjectName("hint")
        self.lbl_upd = QLabel("Actualizado: —"); self.lbl_upd.setObjectName("hint")
        top.addWidget(self.lbl_city); top.addWidget(self.lbl_cond); top.addWidget(self.lbl_upd); top.addStretch()
        cl.addLayout(top)
        row = QHBoxLayout()
        icon_box = QVBoxLayout()
        self.icon = QLabel(); self.icon.setFixedSize(100, 100); self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setStyleSheet("border:1px solid #aaa;background:#fafafa;")
        icon_box.addWidget(self.icon); row.addLayout(icon_box)
        self.m = {}
        for k, name in (("t", "Temperatura"), ("h", "Humedad"), ("w", "Viento"), ("f", "Sensación")):
            f, v = card(name); self.m[k] = v; row.addWidget(f)
        cl.addLayout(row)
        self.lbl_tip = QLabel(""); self.lbl_tip.setWordWrap(True); self.lbl_tip.setObjectName("hint")
        cl.addWidget(self.lbl_tip)
        lay.addWidget(cur)

        lay.addWidget(QLabel("<b>Pronóstico</b>"))
        fr = QHBoxLayout(); self.fc = []
        for _ in range(5):
            f = QFrame(); f.setObjectName("card"); fl = QVBoxLayout(f)
            d = QLabel("—"); d.setAlignment(Qt.AlignmentFlag.AlignCenter); d.setStyleSheet("font-weight:bold;")
            i = QLabel(); i.setAlignment(Qt.AlignmentFlag.AlignCenter)
            r = QLabel("—"); r.setAlignment(Qt.AlignmentFlag.AlignCenter)
            for w in (d, i, r):
                fl.addWidget(w)
            self.fc.append((d, i, r)); fr.addWidget(f)
        lay.addLayout(fr)

        ex = QHBoxLayout()
        bc = QPushButton("Exportar CSV"); bc.clicked.connect(self.export_csv)
        bp = QPushButton("Exportar PDF"); bp.clicked.connect(self.export_pdf)
        ex.addWidget(bc); ex.addWidget(bp); ex.addStretch(); lay.addLayout(ex)

        self.setStatusBar(QStatusBar())
        self.status("Listo. Escribe una ciudad y pulsa Consultar.")
        self.resize(720, 560)

    def status(self, t):
        self.statusBar().showMessage(t)

    def configure(self):
        d = ApiKeyDialog(self)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.api_key = d.key()
            self.settings.setValue("api_key", self.api_key)
            self.key_edit.setText(self.api_key)
            self.status("API Key guardada.")
            return True
        return False

    def query(self):
        if not self.api_key and not self.configure():
            self.status("Error: se requiere una API Key para continuar."); return
        city = self.city.text().strip()
        if not city:
            self.status("Error: escribe una ciudad."); return
        self.btn_q.setEnabled(False); self.status("Consultando…")
        self.w = WeatherWorker(city, self.api_key)
        self.w.ok.connect(self.show_data); self.w.fail.connect(self.show_err)
        self.w.start()

    def show_err(self, msg):
        self.btn_q.setEnabled(True); self.status("Error: " + msg)
        if "API Key" in msg:
            self.api_key = ""; self.settings.remove("api_key"); self.key_edit.clear()

    def show_data(self, d):
        self.data = d; self.btn_q.setEnabled(True)
        self.lbl_city.setText(d["city"]); self.lbl_cond.setText("Condición: " + d["cond"])
        self.lbl_upd.setText("Actualizado: " + d["updated"].strftime("%d/%m/%Y %H:%M"))
        self.icon.setPixmap(weather_pixmap(d["main"], 90))
        self.m["t"].setText(f'{d["temp"]:.0f} °C'); self.m["h"].setText(f'{d["hum"]} %')
        self.m["w"].setText(f'{d["wind"]:.0f} m/s'); self.m["f"].setText(f'{d["feels"]:.0f} °C')
        self.lbl_tip.setText(SUGERENCIAS.get(d["main"], "Condiciones variables: consulta el pronóstico."))
        for (dl, il, rl), f in zip(self.fc, d["forecast"]):
            dl.setText(DIAS[f["date"].weekday()]); il.setPixmap(weather_pixmap(f["main"], 32))
            rl.setText(f'{f["max"]:.0f}° / {f["min"]:.0f}°')
        self.status("Estado: consulta exitosa")

    def export_csv(self):
        if not self.data:
            self.status("Error: primero realiza una consulta."); return
        path, _ = QFileDialog.getSaveFileName(self, "Guardar CSV", "clima.csv", "CSV (*.csv)")
        if not path: return
        d = self.data
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["Ciudad", "Condición", "Temp °C", "Humedad %", "Viento m/s", "Sensación °C", "Actualizado"])
            w.writerow([d["city"], d["cond"], d["temp"], d["hum"], d["wind"], d["feels"], d["updated"]])
            w.writerow([]); w.writerow(["Fecha", "Máx °C", "Mín °C"])
            for x in d["forecast"]:
                w.writerow([x["date"], round(x["max"], 1), round(x["min"], 1)])
        self.status("CSV exportado: " + path)

    def export_pdf(self):
        if not self.data:
            self.status("Error: primero realiza una consulta."); return
        path, _ = QFileDialog.getSaveFileName(self, "Guardar PDF", "clima.pdf", "PDF (*.pdf)")
        if not path: return
        d = self.data
        rows = "".join(f'<tr><td>{DIAS[x["date"].weekday()]} {x["date"]}</td><td>{x["max"]:.0f}°</td>'
                       f'<td>{x["min"]:.0f}°</td></tr>' for x in d["forecast"])
        html = (f'<h1>Reporte del clima: {d["city"]}</h1><p>{d["cond"]} · actualizado '
                f'{d["updated"]:%d/%m/%Y %H:%M}</p><ul><li>Temperatura: {d["temp"]:.0f} °C</li>'
                f'<li>Humedad: {d["hum"]} %</li><li>Viento: {d["wind"]:.0f} m/s</li>'
                f'<li>Sensación: {d["feels"]:.0f} °C</li></ul><h2>Pronóstico</h2>'
                f'<table border="1" cellpadding="4"><tr><th>Día</th><th>Máx</th><th>Mín</th></tr>{rows}</table>')
        pdf = QPdfWriter(path); pdf.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        doc = QTextDocument(); doc.setHtml(html); doc.print(pdf)
        self.status("PDF exportado: " + path)


# ----------------------------- ARRANQUE -----------------------------
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, col in ((QPalette.ColorRole.Window, "#f4f4f4"), (QPalette.ColorRole.WindowText, "#1a1a1a"),
                      (QPalette.ColorRole.Base, "#ffffff"), (QPalette.ColorRole.Text, "#1a1a1a"),
                      (QPalette.ColorRole.Button, "#ffffff"), (QPalette.ColorRole.ButtonText, "#1a1a1a")):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(resource_path(os.path.join("assets", "icon.png"))))   # el icono aplica a TODAS las ventanas
    splash = Splash(); splash.show()
    holder = {}

    def after_splash():
        splash.close()
        login = LoginDialog()
        if login.exec() == QDialog.DialogCode.Accepted:
            holder["win"] = MainWindow(); holder["win"].show()
        else:
            app.quit()

    splash.done.connect(after_splash)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()