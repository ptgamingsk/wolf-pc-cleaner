"""Qt presentation for WOLF PC Cleaner. All cleaning and OS operations use the existing backend."""
import ctypes
import os
import queue
import shutil
import sys
import threading
import time
import datetime
import json
from wolf_monitor import NvidiaMonitor
from PySide6.QtCore import Qt, QSize, QTimer, QByteArray, QSettings, QUrl
from PySide6.QtGui import QPixmap, QIcon, QPainter, QColor, QDesktopServices
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QFrame,QLabel,QPushButton,
    QVBoxLayout,QHBoxLayout,QGridLayout,QScrollArea,QCheckBox,QProgressBar,QTableWidget,
    QTableWidgetItem,QHeaderView,QAbstractItemView,QMessageBox,QDialog,QPlainTextEdit,QComboBox,QSystemTrayIcon)
import wolf_update
import wolf_defender
from wolf_art import HEADER

GREEN='#53FC18'
STYLE='''
QWidget { color:#eef3f1; font-family:"Segoe UI"; font-size:13px; }
QMainWindow,QDialog { background:#0b1011; }
QWidget#body,QWidget#central,QScrollArea { background:#0b1011; border:none; }
QFrame#sidebar { background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,stop:0 #101719,stop:0.72 #0d1414,stop:1 #18341b); border-right:1px solid #29342f; }
QFrame#hero { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #111b1b,stop:0.66 #101817,stop:1 #142919); border:1px solid #34423a; border-radius:14px; }
QFrame#panel { background:qlineargradient(x1:0,y1:0,x2:0.7,y2:1,stop:0 #1b2425,stop:1 #111819); border:1px solid #35443e; border-radius:12px; }
QLabel { background:transparent; }
QLabel#muted { color:#aab8b3; font-size:11px; }
QLabel#heading { font-size:19px; font-weight:700; }
QLabel#value { color:#91ff42; font-size:23px; font-weight:700; }
QLabel#status { color:#91ff42; font-size:12px; }
QPushButton { background:#1b2826; border:1px solid #416046; border-radius:10px; padding:9px 12px; font-weight:600; }
QPushButton:hover { background:#2a3e2d; border:1px solid #86e64a; }
QPushButton:pressed { background:#15251c; }
QPushButton:disabled { background:#252c2c; border-color:#38403e; color:#7e8885; }
QPushButton#primary { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #a3ff32,stop:1 #53fc18); color:#10180c; border:1px solid #aaff66; font-weight:700; }
QPushButton#primary:hover { background:#b2ff70; }
QPushButton#primary:disabled { background:#29302b; color:#77847c; border-color:#3a453c; }
QPushButton#nav { text-align:left; background:transparent; border:1px solid transparent; padding:11px 9px; }
QPushButton#nav:hover { background:#1b3021; }
QPushButton#nav:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #315926,stop:1 #15251b); border-color:#85ea45; color:#bdff95; }
QProgressBar { background:#303a3a; border:1px solid #42504a; border-radius:5px; max-height:10px; min-height:10px; text-align:center; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #b0ff55,stop:1 #53fc18); border-radius:4px; }
QCheckBox { spacing:8px; padding:3px; }
QCheckBox::indicator { width:17px; height:17px; border:1px solid #65756e; background:#0d1414; border-radius:4px; }
QCheckBox::indicator:checked { background:#53fc18; border:2px solid #b8ff8b; }
QCheckBox:disabled { color:#7b8782; }
QTableWidget,QPlainTextEdit { background:#111819; alternate-background-color:#182020; border:1px solid #35443e; border-radius:7px; gridline-color:#28352e; selection-background-color:#30472d; }
QHeaderView::section { background:#202b29; border:0; border-right:1px solid #34413b; padding:6px; font-weight:600; }
QScrollBar:vertical { background:#101717; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#45584c; border-radius:4px; min-height:24px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QMessageBox { background:#141c1a; }
'''

ICONS={
 'wolf':'<path d="M4 3l7 6 5-2 5 2 7-6-2 16-5 7-5 4-5-4-5-7z M6 8l7 7-5 2 M26 8l-7 7 5 2 M10 22l6 5 6-5 M13 21l3 2 3-2" />',
 'home':'<path d="M4 14L16 4l12 10v14h-9v-9h-6v9H4z"/>',
 'clean':'<path d="M23 3l4 4-12 12-4-4z M11 15l4 4-3 10H3l3-10z M6 22l6 3"/>',
 'disk':'<rect x="4" y="6" width="24" height="20" rx="4"/><path d="M4 18h24 M9 22h2 M15 22h7"/>',
 'shield':'<path d="M16 3l12 5v9c0 6-6 10-12 13C10 27 4 23 4 17V8z M10 16l4 4 8-9"/>',
 'wifi':'<path d="M3 12a20 20 0 0 1 26 0 M7 17a14 14 0 0 1 18 0 M11 22a8 8 0 0 1 10 0"/><circle cx="16" cy="27" r="1.5"/>',
 'settings':'<circle cx="16" cy="16" r="7"/><path d="M16 3v5 M16 24v5 M3 16h5 M24 16h5 M7 7l4 4 M21 21l4 4 M7 25l4-4 M21 11l4-4"/>',
 'search':'<circle cx="13" cy="13" r="9"/><path d="M20 20l9 9"/>',
 'update':'<path d="M27 13A12 12 0 0 0 6 7L3 11 M3 3v8h8 M5 19a12 12 0 0 0 21 6l3-4 M29 29v-8h-8"/>',
 'monitor':'<rect x="3" y="4" width="26" height="19" rx="3"/><path d="M16 23v6 M9 29h14"/>',
 'database':'<ellipse cx="16" cy="7" rx="11" ry="4"/><path d="M5 7v18c0 6 22 6 22 0V7 M5 16c0 6 22 6 22 0"/>'
}
def pix(name,size=28,color=GREEN):
    svg=('<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
         '<g stroke="'+color+'" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none">'+ICONS[name]+'</g></svg>')
    p=QPixmap(size,size); p.fill(Qt.GlobalColor.transparent)
    renderer=QSvgRenderer(QByteArray(svg.encode())); painter=QPainter(p)
    renderer.render(painter); painter.end(); return p

def label(text='',name=None):
    w=QLabel(text)
    if name: w.setObjectName(name)
    return w

def panel(name='panel'):
    w=QFrame(); w.setObjectName(name); return w

def button(text,fn,icon=None,primary=False):
    b=QPushButton(text); b.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary: b.setObjectName('primary')
    if icon: b.setIcon(QIcon(pix(icon,24,'#10180c' if primary else GREEN))); b.setIconSize(QSize(21,21))
    b.clicked.connect(fn); return b

def icon_label(name,size=30):
    w=QLabel(); w.setPixmap(pix(name,size)); w.setFixedSize(size,size); return w

def dark_title(widget):
    if sys.platform=='win32':
        try:
            value=ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(widget.winId())),20,ctypes.byref(value),ctypes.sizeof(value))
        except Exception: pass

class TaskDialog(QDialog):
    def __init__(self,parent,title,description,initial):
        super().__init__(parent); self.setWindowTitle(title); self.resize(620,410)
        self.pending=False; self.results=queue.Queue(); self.buttons=[]
        layout=QVBoxLayout(self); layout.setContentsMargins(20,18,20,18)
        layout.addWidget(label(title,'heading')); d=label(description,'muted'); d.setWordWrap(True); layout.addWidget(d)
        self.output=QPlainTextEdit(initial); self.output.setReadOnly(True); layout.addWidget(self.output,1)
        self.actions=QGridLayout(); layout.addLayout(self.actions)
        self.timer=QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(100)
    def add(self,text,fn,primary=False):
        b=button(text,fn,primary=primary); i=len(self.buttons); self.buttons.append(b)
        self.actions.addWidget(b,i//2,i%2)
    def task(self,fn):
        if self.pending: return
        self.pending=True; self.output.setPlainText('Pracujem…')
        for b in self.buttons: b.setEnabled(False)
        def work():
            try: self.results.put(str(fn()))
            except Exception as e: self.results.put('Operácia zlyhala: '+str(e))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        try: result=self.results.get_nowait()
        except queue.Empty: return
        self.pending=False; self.output.setPlainText(result)
        for b in self.buttons: b.setEnabled(True)
    def reject(self):
        if not self.pending: super().reject()
    def closeEvent(self,event):
        if self.pending: event.ignore()
        else: super().closeEvent(event)
    def showEvent(self,event):
        super().showEvent(event); dark_title(self)

class Dashboard(QMainWindow):
    def __init__(self,backend,check_updates=True,remember=True):
        super().__init__(); self.backend=backend; self.remember=remember; self.items=[]; self.busy=False
        self.update_pending=False; self.update_manual=False; self.results=queue.Queue()
        self.cancel=threading.Event(); self.progress_state=None; self.operation=None; self.page='overview'; self.cpu_previous=None
        self.setWindowTitle('PTGamingSK | WOLF PC Cleaner '+wolf_update.VERSION)
        self.setWindowIcon(QIcon(pix('wolf',64))); self.resize(1280,790); self.setMinimumSize(820,580)
        self.setStyleSheet(STYLE); self.settings_store=QSettings('PTGamingSK','WOLF PC Cleaner')
        central=QWidget(); central.setObjectName('central'); self.setCentralWidget(central)
        root=QHBoxLayout(central); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        side=panel('sidebar'); side.setFixedWidth(205); root.addWidget(side)
        nav=QVBoxLayout(side); nav.setContentsMargins(12,18,12,16); nav.setSpacing(8)
        brand=QHBoxLayout(); brand.addWidget(icon_label('wolf',55)); brand_text=QVBoxLayout()
        logo=label('<span style="font-size:23px;font-weight:800;">WOLF</span><br><span style="font-size:12px;color:#a6ff69;font-weight:700;">PC CLEANER</span>')
        brand_text.addWidget(logo); brand.addLayout(brand_text); nav.addLayout(brand)
        badge=label('WOLF EDITION'); badge.setStyleSheet('color:#a6ff69;font-weight:700;border:1px solid #75b94b;border-radius:10px;padding:5px;')
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter); nav.addWidget(badge); nav.addSpacing(15)
        self.nav={}
        for key,text,icon,fn in [('overview','Prehľad','home',lambda:self.set_page('overview')),
              ('clean','Čistenie','clean',lambda:self.set_page('clean')),
              ('storage','Úložisko','disk',lambda:self.set_page('storage')),
              ('protect','Ochrana počítača','shield',self.show_protection),
              ('internet','Optimalizácia internetu','wifi',self.show_network),
              ('settings','Nastavenia','settings',lambda:self.set_page('settings'))]:
            b=button(text,lambda checked=False,k=key,f=fn:self.navigate(k,f),icon)
            b.setObjectName('nav'); b.setCheckable(True); b.setIconSize(QSize(22,22)); self.nav[key]=b; nav.addWidget(b)
        self.nav['overview'].setChecked(True); nav.addStretch(1); nav.addWidget(label('PTGamingSK  •  v'+wolf_update.VERSION,'muted'))
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); root.addWidget(self.scroll,1)
        body=QWidget(); body.setObjectName('body'); self.scroll.setWidget(body)
        self.body=QVBoxLayout(body); self.body.setContentsMargins(16,14,16,14); self.body.setSpacing(10)
        hero=panel('hero'); hl=QHBoxLayout(hero); hl.setContentsMargins(18,9,10,9); hl.setSpacing(8)
        headline=QVBoxLayout(); headline.setSpacing(3)
        title=label('<span style="font-size:29px;font-weight:800;color:#f5f8f6;">WOLF</span> <span style="font-size:29px;font-weight:800;color:#91ff42;">PC CLEANER</span>')
        headline.addWidget(title); headline.addWidget(label('WOLF EDITION  |  v'+wolf_update.VERSION,'heading'))
        desc=label('Bezpečné čistenie, optimalizácia a ochrana počítača.','muted'); desc.setWordWrap(True); headline.addWidget(desc); hl.addLayout(headline,1)
        self.art=QLabel(); image=QPixmap(); image.loadFromData(HEADER)
        self.art.setPixmap(image.scaled(245,124,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)); hl.addWidget(self.art)
        self.hero=hero; self.body.addWidget(hero)
        cards=QGridLayout(); cards.setSpacing(9)
        self.card_grid=cards; self.card_frames=[]
        for i,(icon,title,value,detail) in enumerate([('shield','Stav ochrany','Neoverený','Overiť v Ochrane počítača'),('database','Možné uvoľnenie','—','Výsledok poslednej analýzy'),('monitor','Verzia programu','v'+wolf_update.VERSION,'WOLF EDITION')]):
            card=panel(); row=QHBoxLayout(card); row.setContentsMargins(12,10,12,10); row.setSpacing(10); row.addWidget(icon_label(icon,40))
            col=QVBoxLayout(); col.setSpacing(2); col.addWidget(label(title,'muted')); val=label(value,'value'); col.addWidget(val); d=label(detail,'muted'); d.setWordWrap(True); col.addWidget(d); row.addLayout(col,1)
            if i==0: self.protection_value=val
            if i==1: self.reclaim=val
            self.card_frames.append(card); cards.addWidget(card,0,i); cards.setColumnStretch(i,1)
        self.body.addLayout(cards)
        self.page_title=label('Prehľad','heading'); self.body.addWidget(self.page_title)
        self.system_panel=panel(); sl=QVBoxLayout(self.system_panel); sl.addWidget(label('Využitie systémových prostriedkov','heading'))
        self.cpu_text=label('CPU: —'); self.cpu_bar=QProgressBar(); self.cpu_bar.setRange(0,100); sl.addWidget(self.cpu_text); sl.addWidget(self.cpu_bar)
        self.ram_text=label('RAM: —'); self.ram_bar=QProgressBar(); self.ram_bar.setRange(0,100); sl.addWidget(self.ram_text); sl.addWidget(self.ram_bar)
        self.gpu_text=label('GPU NVIDIA: —'); self.gpu_text.setWordWrap(True); sl.addWidget(self.gpu_text)
        self.gpu_bar=QProgressBar(); self.gpu_bar.setRange(0,100); sl.addWidget(self.gpu_bar); self.gpu_bar.hide()
        self.cpu_temp=label('Teplota CPU: nedostupná bez podporovaného senzora','muted'); sl.addWidget(self.cpu_temp)
        self.gpu_monitor=NvidiaMonitor() if remember else None
        self.overview_history=label('Posledné čistenie: zatiaľ nevykonané','muted'); sl.addWidget(self.overview_history)
        sl.addWidget(button('Otvoriť čistenie',lambda:self.set_page('clean'),'clean',True)); sl.addWidget(button('História čistenia',self.show_history)); sl.addWidget(button('Správca štartu Windows',self.show_startup)); self.body.addWidget(self.system_panel)
        self.sections=QGridLayout(); self.sections.setSpacing(9); self.body.addLayout(self.sections)
        self.storage=panel(); st=QVBoxLayout(self.storage); st.setContentsMargins(14,12,14,12); st.setSpacing(5)
        stitle=QHBoxLayout(); stitle.addWidget(icon_label('disk')); stitle.addWidget(label('Úložisko','heading')); stitle.addStretch(); st.addLayout(stitle)
        self.storage_summary=label('Načítavam…','muted'); st.addWidget(self.storage_summary)
        self.diskrows=QVBoxLayout(); self.diskrows.setSpacing(7); st.addLayout(self.diskrows); st.addStretch()
        self.options=panel(); op=QVBoxLayout(self.options); op.setContentsMargins(14,12,14,12); op.setSpacing(5)
        ot=QHBoxLayout(); ot.addWidget(icon_label('clean')); ot.addWidget(label('Kategórie čistenia','heading')); ot.addStretch(); op.addLayout(ot)
        checks=QGridLayout(); checks.setSpacing(5); self.check_grid=checks; self.choices={}
        for i,(key,name) in enumerate(backend.CATEGORIES.items()):
            cb=QCheckBox(name); cb.setChecked(self.pref('category/'+key,key=='temp') if self.pref('remember_categories',True) else key=='temp'); cb.toggled.connect(self.invalidate); self.choices[key]=cb; checks.addWidget(cb,i//2,i%2)
        op.addLayout(checks)
        self.allbtn=button('Vybrať všetko',lambda:self.select_categories(True)); self.resetbtn=button('Obnoviť výber',lambda:self.select_categories(False)); op.addWidget(self.allbtn); op.addWidget(self.resetbtn); op.addStretch()
        hint=label('Cache sa môže obnoviť. Pred čistením zatvor prehliadače a hry.','muted'); hint.setWordWrap(True); op.addWidget(hint)
        self.scan_summary=panel(); ss=QVBoxLayout(self.scan_summary); ss.addWidget(label('Výsledok analýzy','heading')); self.scan_amount=label('—','value'); ss.addWidget(label('Možné uvoľnenie','muted')); ss.addWidget(self.scan_amount); self.scan_count=label('Nájdené súbory: —'); ss.addWidget(self.scan_count); self.scan_date=label('Posledná analýza: —','muted'); ss.addWidget(self.scan_date); self.clean_date=label('Posledné čistenie: —','muted'); ss.addWidget(self.clean_date); ss.addStretch()
        self.sections.addWidget(self.scan_summary,0,0)
        self.sections.addWidget(self.storage,0,0); self.sections.addWidget(self.options,0,1); self.sections.setColumnStretch(0,1); self.sections.setColumnStretch(1,1)
        self.actions=QGridLayout(); self.actions.setSpacing(8); self.body.addLayout(self.actions)
        self.scanbtn=button('Analyzovať',self.start_scan,'search',True); self.cleanbtn=button('Vyčistiť',self.start_clean,'clean')
        self.netbtn=button('Optimalizácia internetu',self.show_network,'wifi'); self.updatebtn=button('Skontrolovať aktualizácie',lambda:self.start_update(True),'update')
        self.action_buttons=[self.scanbtn,self.cleanbtn,self.netbtn,self.updatebtn]
        for i,b in enumerate(self.action_buttons): self.actions.addWidget(b,0,i); self.actions.setColumnStretch(i,1)
        self.cleanbtn.setEnabled(False)
        self.progress_panel=panel(); pr=QVBoxLayout(self.progress_panel); self.progress_text=label('Pripravené'); pr.addWidget(self.progress_text); self.progress_bar=QProgressBar(); self.progress_bar.setRange(0,100); self.progress_bar.setValue(0); pr.addWidget(self.progress_bar); self.cancelbtn=button('Zastaviť operáciu',self.cancel_operation); self.cancelbtn.setEnabled(False); pr.addWidget(self.cancelbtn); self.body.addWidget(self.progress_panel)
        self.status=label('✓  Pripravené. Analýza nič nevymaže.','status'); self.status.setWordWrap(True); self.body.addWidget(self.status)
        self.update_status=label('Aktualizácie • GitHub','muted'); self.update_status.setWordWrap(True); self.body.addWidget(self.update_status)
        preview=panel(); pl=QVBoxLayout(preview); pl.setContentsMargins(12,9,12,9); pl.setSpacing(5)
        pl.addWidget(label('Náhľad  /  súbory staršie ako 24 hodín','heading'))
        self.table=QTableWidget(0,3); self.table.setHorizontalHeaderLabels(['Kategória','Súbor','Veľkosť'])
        self.table.verticalHeader().hide(); self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(98); self.table.setMaximumHeight(175); pl.addWidget(self.table)
        self.last_clean=label('Zatiaľ nečistené • bez hesiel, histórie a registra','muted'); self.last_clean.setWordWrap(True); pl.addWidget(self.last_clean)
        self.preview=preview; self.body.addWidget(preview)
        self.settings_panel=self.make_settings(); self.body.addWidget(self.settings_panel); self.body.addStretch()
        self.compact=None; self.refresh_disks(); self.restore_history(); self.set_page('overview'); self.apply_theme(); self.refresh_system()
        self.system_timer=QTimer(self); self.system_timer.timeout.connect(self.refresh_system); self.system_timer.start(2000)
        self.tray=None
        if remember and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(self.windowIcon(),self); self.tray.setToolTip('WOLF PC Cleaner'); self.tray.show()
        self.timer=QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(100)
        if remember and self.pref('geometry_enabled',True):
            geom=self.settings_store.value('geometry')
            if geom: self.restoreGeometry(geom)
        if check_updates and self.pref('auto_check',True): QTimer.singleShot(900,lambda:self.start_update(False))
        QTimer.singleShot(0,self.reflow)
    def showEvent(self,event):
        super().showEvent(event); dark_title(self)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'sections'): self.reflow()
    def reflow(self):
        compact=self.width()<1200
        mode=(compact,self.width()<950)
        if mode==self.compact: return
        self.compact=mode; self.art.setVisible(not compact and self.page=='overview')
        self.sections.removeWidget(self.options); self.sections.removeWidget(self.scan_summary)
        self.sections.addWidget(self.options,0,0); self.sections.addWidget(self.scan_summary,1 if compact else 0,0 if compact else 1)
        self.sections.removeWidget(self.storage); self.sections.addWidget(self.storage,0,0,1,2)
        self.sections.setColumnStretch(1,0 if compact else 1)
        for i,cb in enumerate(self.choices.values()):
            self.check_grid.removeWidget(cb); self.check_grid.addWidget(cb,i if compact and self.width()<950 else i//2,0 if compact and self.width()<950 else i%2)
        for i,b in enumerate(self.action_buttons):
            self.actions.removeWidget(b); self.actions.addWidget(b,i//2 if compact else 0,i%2 if compact else i)
            self.actions.setColumnStretch(i,1 if not compact or i<2 else 0)
        for i,card in enumerate(self.card_frames):
            self.card_grid.removeWidget(card); self.card_grid.addWidget(card,i if compact else 0,0 if compact else i)
            self.card_grid.setColumnStretch(i,1 if not compact or i==0 else 0)
    def navigate(self,key,fn):
        if key in ('protect','internet'):
            try: fn()
            finally:
                for k,btn in self.nav.items(): btn.setChecked(k==self.page)
            return
        self.set_page(key)
    def refresh_disks(self):
        while self.diskrows.count():
            item=self.diskrows.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        total_sum=free_sum=0
        for path in self.backend.drives():
            try: total,used,free=shutil.disk_usage(path)
            except OSError: continue
            total_sum+=total; free_sum+=free; pct=round(100*used/total) if total else 0
            row=QWidget(); box=QVBoxLayout(row); box.setContentsMargins(0,0,0,0); box.setSpacing(3)
            line=QHBoxLayout(); line.addWidget(label(path+'   Voľné '+self.backend.fmt(free)+' z '+self.backend.fmt(total)))
            line.addStretch(); line.addWidget(label(str(pct)+' % využité','muted')); box.addLayout(line)
            bar=QProgressBar(); bar.setRange(0,100); bar.setValue(pct); bar.setTextVisible(False); box.addWidget(bar); self.diskrows.addWidget(row)
        self.storage_summary.setText('Celkovo '+self.backend.fmt(total_sum)+'  |  Voľné '+self.backend.fmt(free_sum) if total_sum else 'Žiadne dostupné lokálne disky')
    def invalidate(self,*_):
        self.items=[]; self.table.setRowCount(0); self.reclaim.setText('—'); self.scan_amount.setText('—'); self.scan_count.setText('Nájdené súbory: —')
        if self.remember and self.pref('remember_categories',True):
            for k,cb in self.choices.items(): self.settings_store.setValue('category/'+k,cb.isChecked())
        self.cleanbtn.setEnabled(False); self.status.setText('Výber zmenený. Spusti novú analýzu.')
    def controls(self):
        for b in (self.scanbtn,self.netbtn,self.updatebtn,self.nav['protect'],self.nav['internet']): b.setEnabled(not self.busy)
        self.cleanbtn.setEnabled(not self.busy and bool(self.items))
        for cb in self.choices.values(): cb.setEnabled(not self.busy)
        self.allbtn.setEnabled(not self.busy); self.resetbtn.setEnabled(not self.busy); self.settings_panel.setEnabled(not self.busy); self.cancelbtn.setEnabled(self.busy and self.operation in ('scan','clean') and not self.cancel.is_set())
    def launch(self,kind,fn):
        self.busy=True; self.operation=kind; self.controls()
        def work():
            try: self.results.put((kind,fn(),None))
            except Exception as e: self.results.put((kind,None,str(e)))
        threading.Thread(target=work,daemon=True).start()
    def start_scan(self):
        if self.busy: return
        categories=[k for k,v in self.choices.items() if v.isChecked()]
        if not categories: self.status.setText('Vyber aspoň jednu kategóriu.'); return
        self.invalidate(); self.reclaim.setText('…'); self.status.setText('Analyzujem vybrané kategórie…')
        self.cancel.clear(); self.progress_state=None; self.progress_bar.setRange(0,0); self.progress_text.setText('Analyzujem…')
        self.launch('scan',lambda:self.backend.scan_selected(categories,self.report_progress,self.cancel))
    def confirm(self,title,text):
        return QMessageBox.question(self,title,text,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes
    def start_clean(self):
        if self.busy or not self.items: return
        if not self.confirm('Potvrdenie čistenia',f'Natrvalo odstrániť {len(self.items)} nájdených súborov ({self.backend.fmt(sum(x[3] for x in self.items))})?\n\nPred čistením ulož prácu a zatvor ostatné aplikácie. Súbory nepôjdu do Koša.'): return
        self.status.setText('Čistím potvrdené súbory…'); items=list(self.items); self.cancel.clear(); self.progress_state=None; self.progress_bar.setRange(0,len(items)); self.progress_bar.setValue(0); self.progress_text.setText('Čistím…'); self.launch('clean',lambda:self.backend.clean_selected(items,self.report_progress,self.cancel))
    def start_update(self,manual):
        if self.busy or self.update_pending or QApplication.activeModalWidget(): return
        if getattr(sys,'frozen',False) and os.path.isdir(os.path.join(os.path.dirname(sys.executable),'_internal')):
            self.update_status.setText('Testovacia priečinková verzia • aktualizácie sú vypnuté.')
            return
        self.update_manual=manual; self.update_status.setText('Kontrolujem aktualizácie…'); self.launch('update_check',wolf_update.check)
    def poll(self):
        self.paint_progress()
        try: kind,data,error=self.results.get_nowait()
        except queue.Empty: return
        self.busy=False
        if kind in ('scan','clean'):
            self.progress_state=None; self.progress_bar.setRange(0,100); self.progress_bar.setValue(0 if error or self.cancel.is_set() else 100); self.progress_text.setText('Chyba' if error else 'Zastavené' if self.cancel.is_set() else 'Dokončené'); self.operation=None
        if error:
            if kind.startswith('update_'):
                self.update_pending=False; self.update_status.setText('Aktualizácie: '+error)
                if self.update_manual or kind=='update_download': QMessageBox.warning(self,'Aktualizácia',error)
            else:
                self.invalidate(); self.status.setText('Operácia zlyhala: '+error); QMessageBox.warning(self,'Chyba',error)
        elif kind=='scan' and self.cancel.is_set():
            self.invalidate(); self.status.setText('Analýza zastavená. Spusti novú analýzu.'); self.notify('Analýza zastavená')
        elif kind=='scan':
            self.items,skipped=data; self.table.setRowCount(min(1000,len(self.items)))
            for i,(category,root,p,size,*_) in enumerate(self.items[:1000]):
                for j,value in enumerate((self.backend.CATEGORIES[category],str(p.relative_to(root)),self.backend.fmt(size))):
                    self.table.setItem(i,j,QTableWidgetItem(value))
            amount=self.backend.fmt(sum(x[3] for x in self.items)); self.reclaim.setText(amount); self.scan_amount.setText(amount); self.scan_count.setText('Nájdené súbory: '+str(len(self.items))); self.record('last_scan',self.scan_date,'Posledná analýza: '); self.notify('Analýza dokončená: '+amount)
            self.status.setText(f'Nájdené: {len(self.items)} súborov • {amount} • preskočené: {skipped}'+(' • náhľad prvých 1 000' if len(self.items)>1000 else ''))
        elif kind=='clean':
            count,total,skipped=data; self.invalidate(); self.refresh_disks()
            msg=f'Odstránené: {count} súborov • {self.backend.fmt(total)} • neodstránené: {skipped}'
            if self.cancel.is_set(): msg='Čistenie zastavené • '+msg
            self.last_clean.setText(msg); self.status.setText(msg); self.record('last_clean',self.clean_date,'Posledné čistenie: '); self.overview_history.setText(self.clean_date.text()+' • '+self.backend.fmt(total)); self.append_history(count,total,skipped,self.cancel.is_set()); self.notify(msg)
        elif kind=='update_check':
            if data is None:
                self.update_status.setText('Máš najnovšiu verziu.')
                if self.update_manual: QMessageBox.information(self,'Aktualizácia','Máš najnovšiu verziu.')
            else:
                self.update_status.setText('Dostupná verzia '+data['version'])
                if not getattr(sys,'frozen',False): QMessageBox.information(self,'Aktualizácia','Automatická inštalácia funguje iba v hotovom EXE.')
                elif (not self.update_manual and self.pref('auto_download',False)) or self.confirm('Nová verzia',f"Dostupná verzia {data['version']} ({self.backend.fmt(data['size'])}). Stiahnuť, nainštalovať a reštartovať aplikáciu?"):
                    self.update_pending=True; self.update_status.setText('Sťahujem a overujem aktualizáciu…')
                    self.launch('update_download',lambda:wolf_update.download(data))
        elif kind=='update_download':
            if not self.update_manual and self.pref('auto_download',False) and not self.confirm('Aktualizácia pripravená','Aktualizácia bola stiahnutá a overená. Nainštalovať a reštartovať teraz?'):
                data[0].unlink(missing_ok=True); self.update_pending=False; self.update_status.setText('Inštalácia odložená.'); self.controls(); return
            try: wolf_update.install(data)
            except Exception as e:
                self.update_pending=False; self.update_status.setText('Inštalácia zlyhala.'); QMessageBox.warning(self,'Aktualizácia',str(e))
            else:
                self.update_pending=False; self.close(); return
        self.controls()
    def show_network(self):
        if self.busy: return
        d=TaskDialog(self,'WOLF Internet Optimizer','Diagnostika a bezpečná údržba pripojenia. Bez zmien nastavení siete.','Test odošle päť pingov na 1.1.1.1, overí TCP a DNS. DNS cache sa čistí iba po potvrdení.')
        d.add('Otestovať pripojenie',lambda:d.task(self.backend.diagnose_network),True)
        d.add('Vyčistiť DNS cache',lambda:d.task(self.backend.flush_dns) if self.confirm('Čistenie DNS','Vyčistiť DNS cache Windows? Windows môže vyžiadať potvrdenie UAC. Nastavenia DNS serverov sa nezmenia.') else None)
        d.exec()
    def show_protection(self):
        if self.busy: return
        d=TaskDialog(self,'Ochrana počítača','Microsoft Defender Antivirus • vstavaná ochrana Windows.','Načítavam stav ochrany…')
        def status():
            s=wolf_defender.status()
            def yes(v): return 'zapnutá' if v is True else 'vypnutá' if v is False else 'nezistená'
            return ('Antivírusová ochrana: '+yes(s.get('antivirus'))+'\nOchrana v reálnom čase: '+yes(s.get('realtime'))+'\nRežim: '+str(s.get('mode') or 'nezistený')+'\nVírusová databáza: '+str(s.get('signature') or 'nezistená')+'\n\nVýsledky kontrol over v Zabezpečení Windows. Stav ochrany nie je dôkazom, že počítač je bez vírusov.')
        def guarded(action,description):
            if self.confirm('Microsoft Defender',description+'\nWindows môže vyžiadať oprávnenie správcu. Defender použije svoje vlastné pravidlá pre zistené hrozby. Výsledok over v Zabezpečení Windows.'):
                def launch():
                    wolf_defender.run_action(action); return 'Príkaz bol spustený. Výsledky over v Zabezpečení Windows.'
                d.task(launch)
        def security():
            try: wolf_defender.open_security()
            except Exception as e: QMessageBox.warning(d,'Zabezpečenie Windows',str(e))
        d.add('Rýchla kontrola vírusov',lambda:guarded('quick','Spustiť rýchlu antivírusovú kontrolu?'),True)
        d.add('Úplná kontrola',lambda:guarded('full','Spustiť úplnú kontrolu? Môže výrazne zaťažiť počítač.'))
        d.add('Aktualizovať vírusovú databázu',lambda:guarded('update','Vyhľadať nové bezpečnostné definície?'))
        d.add('Obnoviť stav ochrany',lambda:d.task(status)); d.add('Otvoriť Zabezpečenie Windows',security)
        d.task(status); d.exec()
        self.protection_value.setText('Pozri ochranu')
    def pref(self,key,default):
        return self.settings_store.value(key,default,type=type(default)) if self.remember else default
    def save_pref(self,key,value):
        if self.remember: self.settings_store.setValue(key,value)
    def set_page(self,key):
        self.page=key
        for k,btn in self.nav.items(): btn.setChecked(k==key)
        self.page_title.setText({'overview':'Prehľad','clean':'Čistenie počítača','storage':'Úložisko','settings':'Nastavenia'}[key])
        self.hero.setVisible(key=='overview')
        self.system_panel.setVisible(key=='overview')
        for card in self.card_frames: card.setVisible(key=='overview')
        self.storage.setVisible(key=='storage')
        self.options.setVisible(key=='clean'); self.scan_summary.setVisible(key=='clean')
        self.preview.setVisible(key=='clean'); self.progress_panel.setVisible(key=='clean')
        self.scanbtn.setVisible(key=='clean'); self.cleanbtn.setVisible(key=='clean')
        self.netbtn.setVisible(key=='overview'); self.updatebtn.setVisible(key=='overview' or key=='settings')
        self.settings_panel.setVisible(key=='settings')
        self.status.setVisible(key in ('overview','clean')); self.update_status.setVisible(key in ('overview','settings'))
        self.scroll.verticalScrollBar().setValue(0)
        self.compact=None; self.reflow()
        if key=='storage': self.refresh_disks()
    def select_categories(self,all_selected):
        if self.busy: return
        for key,cb in self.choices.items(): cb.setChecked(all_selected or key=='temp')
    def cancel_operation(self):
        if self.operation in ('scan','clean'):
            self.cancel.set(); self.cancelbtn.setEnabled(False); self.progress_text.setText('Zastavujem po aktuálnom súbore…')
    def report_progress(self,category,n,total):
        self.progress_state=(category,n,total)
    def paint_progress(self):
        if not self.busy or self.cancel.is_set() or self.progress_state is None: return
        category,n,total=self.progress_state
        name=self.backend.CATEGORIES.get(category,category)
        if self.operation=='scan':
            self.progress_text.setText('Analyzujem: '+name+' • nájdené '+str(n)+' • '+self.backend.fmt(total))
        elif self.operation=='clean':
            self.progress_bar.setRange(0,max(total,1)); self.progress_bar.setValue(n)
            self.progress_text.setText(f'Čistenie: {name} • {n}/{total} • {100*n//max(total,1)} %')
    def record(self,key,widget,prefix):
        stamp=datetime.datetime.now().strftime('%d.%m.%Y %H:%M')
        self.save_pref(key,stamp); widget.setText(prefix+stamp)
    def restore_history(self):
        self.scan_date.setText('Posledná analýza: '+self.pref('last_scan','—'))
        self.clean_date.setText('Posledné čistenie: '+self.pref('last_clean','—'))
        self.overview_history.setText(self.clean_date.text())
        self.refresh_history_summary()
    def history_rows(self):
        try:
            rows=json.loads(self.pref('history_v1','[]'))
            return [r for r in rows if isinstance(r,dict) and isinstance(r.get('time'),str) and all(type(r.get(k)) is int and r[k]>=0 for k in ('count','bytes','skipped'))][-200:]
        except (ValueError,TypeError): return []
    def append_history(self,count,total,skipped,cancelled):
        rows=self.history_rows()
        rows.append(dict(time=datetime.datetime.now().strftime('%d.%m.%Y %H:%M'),count=count,bytes=total,skipped=skipped,cancelled=bool(cancelled)))
        self.save_pref('history_v1',json.dumps(rows[-200:],ensure_ascii=False))
        for key,value in [('history_count',1),('history_files',count),('history_bytes',total)]:
            # Store large counters as decimal strings to avoid 32-bit conversion.
            try: previous=max(0,int(self.pref(key,'0')))
            except ValueError: previous=0
            self.save_pref(key,str(previous+value))
        self.refresh_history_summary()
    def refresh_history_summary(self):
        self.overview_history.setText(self.clean_date.text()+' • Celkovo uvoľnené: '+self.backend.fmt(int(self.pref('history_bytes','0'))) if self.pref('history_bytes','0').isdigit() else self.clean_date.text())
    def show_history(self):
        d=QDialog(self); d.setWindowTitle('WOLF • História čistenia'); d.resize(760,470)
        l=QVBoxLayout(d); l.addWidget(label('História čistenia','heading'))
        l.addWidget(label('Operácie: '+self.pref('history_count','0')+' • Súbory: '+self.pref('history_files','0')))
        l.addWidget(label('Celkovo uvoľnené: '+self.backend.fmt(int(self.pref('history_bytes','0'))) if self.pref('history_bytes','0').isdigit() else '—','value'))
        t=QTableWidget(0,5); t.setHorizontalHeaderLabels(['Dátum','Súbory','Uvoľnené','Preskočené','Stav'])
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        rows=self.history_rows()[::-1]; t.setRowCount(len(rows))
        for i,r in enumerate(rows):
            for j,v in enumerate((r['time'],str(r['count']),self.backend.fmt(r['bytes']),str(r['skipped']),'Zastavené' if r.get('cancelled') else 'Dokončené')):
                t.setItem(i,j,QTableWidgetItem(v))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); l.addWidget(t,1)
        l.addWidget(label('Lokálna história od v2.0.7 • posledných 200 operácií.','muted'))
        l.addWidget(button('Zatvoriť',d.accept,primary=True)); d.exec()
    def show_startup(self):
        d=QDialog(self); d.setWindowTitle('WOLF • Správca štartu Windows'); d.resize(780,480)
        l=QVBoxLayout(d); l.addWidget(label('Aplikácie pri štarte Windows','heading'))
        hint=label('Prehľad položiek registra Run (nie úplný zoznam ani potvrdenie, že sú povolené). Zmeny vykonaj bezpečne v nastaveniach Windows.','muted'); hint.setWordWrap(True); l.addWidget(hint)
        t=QTableWidget(0,3); t.setHorizontalHeaderLabels(['Názov','Rozsah','Príkaz'])
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        rows=[]
        if sys.platform=='win32':
            import winreg
            for hive,scope,view in [(winreg.HKEY_CURRENT_USER,'Používateľ',0),(winreg.HKEY_LOCAL_MACHINE,'Počítač 64-bit',winreg.KEY_WOW64_64KEY),(winreg.HKEY_LOCAL_MACHINE,'Počítač 32-bit',winreg.KEY_WOW64_32KEY)]:
                try:
                    with winreg.OpenKey(hive,r'Software\Microsoft\Windows\CurrentVersion\Run',0,winreg.KEY_READ|view) as key:
                        for i in range(winreg.QueryInfoKey(key)[1]):
                            name,val,kind=winreg.EnumValue(key,i)
                            if kind in (winreg.REG_SZ,winreg.REG_EXPAND_SZ): rows.append((name,scope,str(val)))
                except OSError: continue
        t.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,v in enumerate(row): t.setItem(i,j,QTableWidgetItem(v))
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents); t.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        l.addWidget(t,1)
        l.addWidget(button('Otvoriť nastavenia spúšťania Windows',lambda:QDesktopServices.openUrl(QUrl('ms-settings:startupapps')),primary=True))
        l.addWidget(button('Zatvoriť',d.accept)); d.exec()
    def notify(self,msg):
        if self.tray and self.pref('notifications',True):
            self.tray.showMessage('WOLF PC Cleaner',msg,QSystemTrayIcon.MessageIcon.Information,5000)
    def refresh_system(self):
        if self.page!='overview' or sys.platform!='win32': return
        from ctypes import wintypes
        class Memory(ctypes.Structure):
            _fields_=[('length',wintypes.DWORD),('load',wintypes.DWORD)]+[(k,ctypes.c_ulonglong) for k in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
        m=Memory(); m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            self.ram_bar.setValue(m.load); self.ram_text.setText(f'RAM: {self.backend.fmt(m.total-m.available)} / {self.backend.fmt(m.total)}')
        idle,kernel,user=(wintypes.FILETIME() for _ in range(3))
        if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle),ctypes.byref(kernel),ctypes.byref(user)):
            val=lambda f:(f.dwHighDateTime<<32)|f.dwLowDateTime
            now=(val(idle),val(kernel)+val(user))
            if self.cpu_previous:
                di=now[0]-self.cpu_previous[0]; dt=now[1]-self.cpu_previous[1]
                if dt>0:
                    pct=max(0,min(100,round(100*(dt-di)/dt))); self.cpu_bar.setValue(pct); self.cpu_text.setText(f'CPU: {pct} %')
            self.cpu_previous=now
        samples=self.gpu_monitor.sample() if self.gpu_monitor else []
        if samples:
            parts=[]
            for name,load,temp in samples:
                parts.append(name+' • '+(str(load)+' %' if load is not None else 'využitie nedostupné')+' • '+(str(temp)+' °C' if temp is not None else 'teplota nedostupná'))
            self.gpu_text.setText('\n'.join(parts))
            load=samples[0][1]; self.gpu_bar.setVisible(load is not None)
            if load is not None: self.gpu_bar.setValue(load)
        else:
            self.gpu_text.setText('GPU: údaje NVIDIA NVML nie sú dostupné'); self.gpu_bar.hide()
    def apply_theme(self):
        theme=self.pref('theme','wolf')
        if theme=='dark':
            style=STYLE.replace('#53fc18','#8da6b6').replace('#91ff42','#c9e2f2').replace('#a3ff32','#b5cddc').replace('#aaff66','#bfd4e0').replace('#18341b','#1a2630').replace('#315926','#30424d')
        elif theme=='light':
            style=STYLE.replace('#eef3f1','#17251b').replace('#0b1011','#eef3ee').replace('#101719','#dbe7db').replace('#0d1414','#e7eee6').replace('#18341b','#b8d5b3').replace('#111b1b','#dce9da').replace('#101817','#e3eee0').replace('#142919','#bad5b7').replace('#1b2425','#f8fbf7').replace('#111819','#e8f0e5').replace('#aab8b3','#465b48').replace('#91ff42','#22621c').replace('#1b2826','#dce8da').replace('#141c1a','#edf3ea').replace('#303a3a','#c8d6c6').replace('#182020','#edf4eb').replace('#202b29','#c9ddc7')
        else: style=STYLE
        self.setStyleSheet(style)
    def startup_enabled(self):
        if sys.platform!='win32' or not getattr(sys,'frozen',False): return False
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
                return winreg.QueryValueEx(key,'WOLF PC Cleaner')[0]=='"'+sys.executable+'"'
        except OSError: return False
    def change_startup(self,checked):
        import winreg
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run',0,winreg.KEY_SET_VALUE) as key:
                if checked: winreg.SetValueEx(key,'WOLF PC Cleaner',0,winreg.REG_SZ,'"'+sys.executable+'"')
                else:
                    try: winreg.DeleteValue(key,'WOLF PC Cleaner')
                    except FileNotFoundError: pass
        except OSError as e:
            QMessageBox.warning(self,'Spustenie s Windows',str(e)); self.startup_cb.blockSignals(True); self.startup_cb.setChecked(self.startup_enabled()); self.startup_cb.blockSignals(False)
    def make_settings(self):
        container=QWidget(); layout=QVBoxLayout(container); layout.setContentsMargins(0,0,0,0); self.pref_widgets={}
        def group(title):
            p=panel(); l=QVBoxLayout(p); l.addWidget(label(title,'heading')); layout.addWidget(p); return l
        def setting(l,key,name,default,description):
            cb=QCheckBox(name); cb.setChecked(self.pref(key,default)); cb.toggled.connect(lambda v:self.save_pref(key,v)); l.addWidget(cb); t=label(description,'muted'); t.setWordWrap(True); l.addWidget(t); self.pref_widgets[key]=(cb,default)
        general=group('Všeobecné nastavenia')
        general.addWidget(label('Jazyk: slovenčina • ďalšie preklady v príprave','muted'))
        general.addWidget(button('Správca štartu Windows',self.show_startup))
        general.addWidget(label('Vzhľad')); self.theme_combo=QComboBox()
        for text,key in [('WOLF EDITION','wolf'),('Tmavý','dark'),('Svetlý','light')]: self.theme_combo.addItem(text,key)
        self.theme_combo.setCurrentIndex(max(0,self.theme_combo.findData(self.pref('theme','wolf'))))
        self.theme_combo.currentIndexChanged.connect(lambda _: (self.save_pref('theme',self.theme_combo.currentData()),self.apply_theme())); general.addWidget(self.theme_combo)
        self.startup_cb=QCheckBox('Spustiť spolu s Windows'); self.startup_cb.setChecked(self.startup_enabled()); self.startup_cb.setEnabled(self.remember and sys.platform=='win32' and getattr(sys,'frozen',False)); self.startup_cb.toggled.connect(self.change_startup); general.addWidget(self.startup_cb)
        setting(general,'geometry_enabled','Zapamätať veľkosť okna',True,'Obnoví poslednú polohu a veľkosť okna.')
        setting(general,'notifications','Oznámenia Windows',True,'Upozornenia po dokončení analýzy a čistenia, ak ich Windows povoľuje.')
        updates=group('WOLF Update')
        setting(updates,'auto_check','Automatická kontrola aktualizácií',True,'Kontrola pri spustení programu.')
        setting(updates,'auto_download','Automatické sťahovanie aktualizácií',False,'Stiahne a overí novú verziu, inštaláciu musíš potvrdiť.')
        updates.addWidget(label('Verzia: '+wolf_update.VERSION,'value'))
        cleaning=group('Nastavenia čistenia'); cleaning.addWidget(button('História čistenia',self.show_history))
        cleaning.addWidget(label('Potvrdenie pred čistením: vždy zapnuté','muted'))
        setting(cleaning,'remember_categories','Zapamätať kategórie čistenia',True,'Uloží vybrané kategórie pri zmene výberu.')
        about=group('O programe'); about.addWidget(label('WOLF PC CLEANER • WOLF EDITION','value')); about.addWidget(label('Vyvinul: Pavol Tichy – PTGamingSK')); about.addWidget(label('© 2026 PTGamingSK')); about.addWidget(button('Oficiálna webová stránka',lambda:QDesktopServices.openUrl(QUrl('https://ptgamingsk.github.io/'))))
        layout.addWidget(button('Obnoviť predvolené nastavenia',self.reset_settings))
        return container
    def reset_settings(self):
        for cb,default in self.pref_widgets.values(): cb.setChecked(default)
        self.theme_combo.setCurrentIndex(0)
        if self.startup_cb.isEnabled(): self.startup_cb.setChecked(False)
        self.select_categories(False)
    def closeEvent(self,event):
        if self.busy:
            event.ignore(); return
        if self.remember:
            if self.pref('geometry_enabled',True): self.settings_store.setValue('geometry',self.saveGeometry())
            else: self.settings_store.remove('geometry')
        if self.tray: self.tray.hide()
        if self.gpu_monitor: self.gpu_monitor.close()
        super().closeEvent(event)

def run(backend):
    testing='--self-test' in sys.argv
    if sys.platform=='win32':
        try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('PTGamingSK.WOLF.PCCleaner')
        except Exception: pass
    app=QApplication([sys.argv[0]] if testing else sys.argv); app.setApplicationName('WOLF PC Cleaner'); app.setStyle('Fusion')
    dashboard=Dashboard(backend,check_updates=not testing,remember=not testing); dashboard.show()
    if testing:
        app.processEvents()
        if not dashboard.isVisible() or dashboard.art.pixmap().isNull() or dashboard.cleanbtn.isEnabled():
            raise RuntimeError('Dashboard self-test failed.')
        from pathlib import Path
        Path(sys.argv[sys.argv.index('--self-test')+1]).write_text('WOLF '+wolf_update.VERSION+' OK',encoding='utf-8')
        QTimer.singleShot(200,app.quit)
    return app.exec()
