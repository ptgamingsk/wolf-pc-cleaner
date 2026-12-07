"""Qt presentation for WOLF PC Cleaner. All cleaning and OS operations use the existing backend."""
import ctypes
import os
import queue
import shutil
import sys
import threading
from PySide6.QtCore import Qt, QSize, QTimer, QByteArray, QSettings
from PySide6.QtGui import QPixmap, QIcon, QPainter, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QFrame,QLabel,QPushButton,
    QVBoxLayout,QHBoxLayout,QGridLayout,QScrollArea,QCheckBox,QProgressBar,QTableWidget,
    QTableWidgetItem,QHeaderView,QAbstractItemView,QMessageBox,QDialog,QPlainTextEdit)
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
        for key,text,icon,fn in [('overview','Prehľad','home',lambda:self.scroll.verticalScrollBar().setValue(0)),
              ('clean','Čistenie','clean',lambda:self.scroll.ensureWidgetVisible(self.options)),
              ('storage','Úložisko','disk',lambda:self.scroll.ensureWidgetVisible(self.storage)),
              ('protect','Ochrana počítača','shield',self.show_protection),
              ('internet','Optimalizácia internetu','wifi',self.show_network),
              ('settings','Nastavenia','settings',self.show_settings)]:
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
        self.body.addWidget(hero)
        cards=QGridLayout(); cards.setSpacing(9)
        self.card_grid=cards; self.card_frames=[]
        for i,(icon,title,value,detail) in enumerate([('shield','Stav ochrany','Neoverený','Overiť v Ochrane počítača'),('database','Možné uvoľnenie','—','Výsledok poslednej analýzy'),('monitor','Verzia programu','v'+wolf_update.VERSION,'WOLF EDITION')]):
            card=panel(); row=QHBoxLayout(card); row.setContentsMargins(12,10,12,10); row.setSpacing(10); row.addWidget(icon_label(icon,40))
            col=QVBoxLayout(); col.setSpacing(2); col.addWidget(label(title,'muted')); val=label(value,'value'); col.addWidget(val); d=label(detail,'muted'); d.setWordWrap(True); col.addWidget(d); row.addLayout(col,1)
            if i==0: self.protection_value=val
            if i==1: self.reclaim=val
            self.card_frames.append(card); cards.addWidget(card,0,i); cards.setColumnStretch(i,1)
        self.body.addLayout(cards)
        self.sections=QGridLayout(); self.sections.setSpacing(9); self.body.addLayout(self.sections)
        self.storage=panel(); st=QVBoxLayout(self.storage); st.setContentsMargins(14,12,14,12); st.setSpacing(5)
        stitle=QHBoxLayout(); stitle.addWidget(icon_label('disk')); stitle.addWidget(label('Úložisko','heading')); stitle.addStretch(); st.addLayout(stitle)
        self.storage_summary=label('Načítavam…','muted'); st.addWidget(self.storage_summary)
        self.diskrows=QVBoxLayout(); self.diskrows.setSpacing(7); st.addLayout(self.diskrows); st.addStretch()
        self.options=panel(); op=QVBoxLayout(self.options); op.setContentsMargins(14,12,14,12); op.setSpacing(5)
        ot=QHBoxLayout(); ot.addWidget(icon_label('clean')); ot.addWidget(label('Kategórie čistenia','heading')); ot.addStretch(); op.addLayout(ot)
        checks=QGridLayout(); checks.setSpacing(5); self.check_grid=checks; self.choices={}
        for i,(key,name) in enumerate(backend.CATEGORIES.items()):
            cb=QCheckBox(name); cb.setChecked(key=='temp'); cb.toggled.connect(self.invalidate); self.choices[key]=cb; checks.addWidget(cb,i//2,i%2)
        op.addLayout(checks); op.addStretch()
        hint=label('Cache sa môže obnoviť. Pred čistením zatvor prehliadače a hry.','muted'); hint.setWordWrap(True); op.addWidget(hint)
        self.sections.addWidget(self.storage,0,0); self.sections.addWidget(self.options,0,1); self.sections.setColumnStretch(0,1); self.sections.setColumnStretch(1,1)
        self.actions=QGridLayout(); self.actions.setSpacing(8); self.body.addLayout(self.actions)
        self.scanbtn=button('Analyzovať',self.start_scan,'search',True); self.cleanbtn=button('Vyčistiť',self.start_clean,'clean')
        self.netbtn=button('Optimalizácia internetu',self.show_network,'wifi'); self.updatebtn=button('Skontrolovať aktualizácie',lambda:self.start_update(True),'update')
        self.action_buttons=[self.scanbtn,self.cleanbtn,self.netbtn,self.updatebtn]
        for i,b in enumerate(self.action_buttons): self.actions.addWidget(b,0,i); self.actions.setColumnStretch(i,1)
        self.cleanbtn.setEnabled(False)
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
        self.body.addWidget(preview); self.body.addStretch()
        self.compact=None; self.refresh_disks()
        self.timer=QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(100)
        if remember:
            geom=self.settings_store.value('geometry')
            if geom: self.restoreGeometry(geom)
        if check_updates: QTimer.singleShot(900,lambda:self.start_update(False))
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
        self.compact=mode; self.art.setVisible(not compact)
        self.sections.removeWidget(self.options)
        self.sections.addWidget(self.options,1 if compact else 0,0 if compact else 1)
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
        for k,b in self.nav.items(): b.setChecked(k==key)
        fn()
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
        self.items=[]; self.table.setRowCount(0); self.reclaim.setText('—')
        self.cleanbtn.setEnabled(False); self.status.setText('Výber zmenený. Spusti novú analýzu.')
    def controls(self):
        for b in (self.scanbtn,self.netbtn,self.updatebtn,self.nav['protect'],self.nav['internet']): b.setEnabled(not self.busy)
        self.cleanbtn.setEnabled(not self.busy and bool(self.items))
        for cb in self.choices.values(): cb.setEnabled(not self.busy)
    def launch(self,kind,fn):
        self.busy=True; self.controls()
        def work():
            try: self.results.put((kind,fn(),None))
            except Exception as e: self.results.put((kind,None,str(e)))
        threading.Thread(target=work,daemon=True).start()
    def start_scan(self):
        if self.busy: return
        categories=[k for k,v in self.choices.items() if v.isChecked()]
        if not categories: self.status.setText('Vyber aspoň jednu kategóriu.'); return
        self.invalidate(); self.reclaim.setText('…'); self.status.setText('Analyzujem vybrané kategórie…')
        self.launch('scan',lambda:self.backend.scan_selected(categories))
    def confirm(self,title,text):
        return QMessageBox.question(self,title,text,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes
    def start_clean(self):
        if self.busy or not self.items: return
        if not self.confirm('Potvrdenie čistenia',f'Natrvalo odstrániť {len(self.items)} nájdených súborov ({self.backend.fmt(sum(x[3] for x in self.items))})?\n\nPred čistením ulož prácu a zatvor ostatné aplikácie. Súbory nepôjdu do Koša.'): return
        self.status.setText('Čistím potvrdené súbory…'); items=list(self.items); self.launch('clean',lambda:self.backend.clean_selected(items))
    def start_update(self,manual):
        if self.busy or self.update_pending or QApplication.activeModalWidget(): return
        if getattr(sys,'frozen',False) and os.path.isdir(os.path.join(os.path.dirname(sys.executable),'_internal')):
            self.update_status.setText('Testovacia priečinková verzia • aktualizácie sú vypnuté.')
            return
        self.update_manual=manual; self.update_status.setText('Kontrolujem aktualizácie…'); self.launch('update_check',wolf_update.check)
    def poll(self):
        try: kind,data,error=self.results.get_nowait()
        except queue.Empty: return
        self.busy=False
        if error:
            if kind.startswith('update_'):
                self.update_pending=False; self.update_status.setText('Aktualizácie: '+error)
                if self.update_manual or kind=='update_download': QMessageBox.warning(self,'Aktualizácia',error)
            else:
                self.invalidate(); self.status.setText('Operácia zlyhala: '+error); QMessageBox.warning(self,'Chyba',error)
        elif kind=='scan':
            self.items,skipped=data; self.table.setRowCount(min(1000,len(self.items)))
            for i,(category,root,p,size,*_) in enumerate(self.items[:1000]):
                for j,value in enumerate((self.backend.CATEGORIES[category],str(p.relative_to(root)),self.backend.fmt(size))):
                    self.table.setItem(i,j,QTableWidgetItem(value))
            amount=self.backend.fmt(sum(x[3] for x in self.items)); self.reclaim.setText(amount)
            self.status.setText(f'Nájdené: {len(self.items)} súborov • {amount} • preskočené: {skipped}'+(' • náhľad prvých 1 000' if len(self.items)>1000 else ''))
        elif kind=='clean':
            count,total,skipped=data; self.invalidate(); self.refresh_disks()
            msg=f'Odstránené: {count} súborov • {self.backend.fmt(total)} • neodstránené: {skipped}'
            self.last_clean.setText(msg); self.status.setText(msg)
        elif kind=='update_check':
            if data is None:
                self.update_status.setText('Máš najnovšiu verziu.')
                if self.update_manual: QMessageBox.information(self,'Aktualizácia','Máš najnovšiu verziu.')
            else:
                self.update_status.setText('Dostupná verzia '+data['version'])
                if not getattr(sys,'frozen',False): QMessageBox.information(self,'Aktualizácia','Automatická inštalácia funguje iba v hotovom EXE.')
                elif self.confirm('Nová verzia',f"Dostupná verzia {data['version']} ({self.backend.fmt(data['size'])}). Stiahnuť, nainštalovať a reštartovať aplikáciu?"):
                    self.update_pending=True; self.update_status.setText('Sťahujem a overujem aktualizáciu…')
                    self.launch('update_download',lambda:wolf_update.download(data))
        elif kind=='update_download':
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
    def show_settings(self):
        d=QDialog(self); d.setWindowTitle('Nastavenia • WOLF EDITION'); d.resize(460,220)
        l=QVBoxLayout(d); l.addWidget(label('Nastavenia','heading'))
        t=label('WOLF PC Cleaner v'+wolf_update.VERSION+'\nAutor: PTGamingSK\nMotív: WOLF EDITION – čierna a neónová zelená\nVeľkosť okna sa ukladá pri ukončení.\nAktualizácie: GitHub.'); t.setWordWrap(True); l.addWidget(t); l.addStretch()
        l.addWidget(button('Zatvoriť',d.accept,primary=True)); dark_title(d); d.exec()
    def closeEvent(self,event):
        if self.busy:
            event.ignore(); return
        if self.remember: self.settings_store.setValue('geometry',self.saveGeometry())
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
