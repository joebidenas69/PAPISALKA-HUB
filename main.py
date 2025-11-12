# main.py
import sys, os, json, time, random, threading, hashlib, platform, uuid, requests
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTextEdit, QMessageBox, QSystemTrayIcon, QMenu, QAction,
    QCheckBox, QFormLayout, QScrollArea, QFrame, QFileDialog, QInputDialog
)
from PyQt5.QtGui import QIcon, QFont
from PyQt5.QtCore import Qt

# ---------------- Config ----------------
SERVER = "https://activation-server-py-1.onrender.com"
LOCK_FILE = "activation.lock"
SETTINGS_FILE = "settings.json"
APP_ICON = "app_icon.png"

# ---------------- HWID & Activation ----------------
def get_hwid():
    node = platform.node() or ""
    mac = uuid.getnode()
    cpu = platform.processor() or ""
    hwid_raw = f"{node}-{mac}-{cpu}"
    return hashlib.sha256(hwid_raw.encode()).hexdigest()

def is_activated_locally():
    if not os.path.exists(LOCK_FILE):
        return False
    try:
        data = json.load(open(LOCK_FILE, "r"))
        return data.get("bound_hwid") == get_hwid()
    except:
        return False

def activate_via_server(key):
    hwid = get_hwid()
    try:
        r = requests.post(SERVER + "/activate", json={"key": key, "hwid": hwid}, timeout=10)
    except Exception as e:
        return False, f"Network error: {e}"
    try:
        payload = r.json()
    except:
        return False, f"Bad response: {r.status_code}"
    if r.status_code == 200 and payload.get("success"):
        with open(LOCK_FILE, "w") as f:
            json.dump({"key": key, "bound_hwid": hwid, "activated_at": payload.get("message","")}, f)
        return True, "Activated!"
    else:
        return False, payload.get("error","Activation failed")

# ---------------- Persistence ----------------
def load_settings():
    if not os.path.exists(SETTINGS_FILE):
        return {}
    try:
        with open(SETTINGS_FILE,"r",encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def save_settings(data):
    try:
        with open(SETTINGS_FILE,"w",encoding="utf-8") as f:
            json.dump(data,f,indent=2)
    except Exception as e:
        print("Error saving settings:",e)

# ---------------- Message Loops ----------------
def safe_sleep(delay):
    try:
        if delay>0: time.sleep(delay)
    except: time.sleep(1)

def send_message_loop(token, channels, message, repeat_bypass, delay, control):
    headers = {"Authorization": token}
    while control.running:
        content = message
        if repeat_bypass: content += "\n" + str(random.randint(1000000,9999999))
        for channel in channels:
            if not control.running: break
            try:
                requests.post(f"https://discord.com/api/v10/channels/{channel}/messages", headers=headers, json={"content": content},timeout=5)
            except: pass
        safe_sleep(delay)

# ---------------- GUI ----------------
class ThreadControl:
    def __init__(self):
        self.running=True

class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PAPISALKA HUB")
        self.setFixedSize(800,600)
        self.icon = QIcon(APP_ICON) if os.path.exists(APP_ICON) else QIcon()
        self.setWindowIcon(self.icon)
        self.threads=[]
        self.thread_controls=[]
        self.tokens=[]
        self.settings = load_settings()
        self.init_ui()
        self.setup_tray()
        self.load_state()
        if is_activated_locally():
            self.on_activated_local()
        else:
            self.start_btn.setEnabled(False)

    def init_ui(self):
        font_label = QFont("Segoe UI",10)
        font_input = QFont("Segoe UI",9)
        layout = QVBoxLayout()
        layout.setContentsMargins(20,20,20,20)
        layout.setSpacing(10)
        header = QLabel("PAPISALKA HUB")
        header.setFont(QFont("Segoe UI",18,QFont.Bold))
        header.setAlignment(Qt.AlignCenter)
        layout.addWidget(header)

        # Activation
        act_row = QHBoxLayout()
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Activation key")
        self.activate_btn = QPushButton("Activate Key")
        self.activate_btn.clicked.connect(self.activate_key_clicked)
        act_row.addWidget(self.key_input,1)
        act_row.addWidget(self.activate_btn)
        layout.addLayout(act_row)

        # Channels / delay / bypass
        form = QFormLayout()
        self.channels_input = QLineEdit()
        self.channels_input.setPlaceholderText("Channel IDs space separated")
        self.delay_input = QLineEdit()
        self.delay_input.setPlaceholderText("Delay seconds")
        self.repeat_input = QLineEdit()
        self.repeat_input.setPlaceholderText("Repeat bypass y/n")
        form.addRow("Channels:",self.channels_input)
        form.addRow("Delay:",self.delay_input)
        form.addRow("Repeat:",self.repeat_input)
        layout.addLayout(form)

        # Message
        self.message_input = QTextEdit()
        self.message_input.setPlaceholderText("Message to send")
        layout.addWidget(self.message_input)

        # Tokens
        trow = QHBoxLayout()
        self.add_token_btn = QPushButton("Add Token")
        self.add_token_btn.clicked.connect(self.add_token)
        trow.addWidget(self.add_token_btn)
        layout.addLayout(trow)
        self.token_area = QScrollArea()
        self.token_frame = QFrame()
        self.token_layout = QVBoxLayout()
        self.token_frame.setLayout(self.token_layout)
        self.token_area.setWidget(self.token_frame)
        self.token_area.setWidgetResizable(True)
        layout.addWidget(self.token_area,1)

        # Start/Stop
        btns = QHBoxLayout()
        self.start_btn = QPushButton("Start Advertising")
        self.start_btn.clicked.connect(self.start_advertising)
        self.stop_btn = QPushButton("Stop Advertising")
        self.stop_btn.clicked.connect(self.stop_advertising)
        self.stop_btn.setEnabled(False)
        btns.addWidget(self.start_btn)
        btns.addWidget(self.stop_btn)
        layout.addLayout(btns)

        # Status
        self.status_label = QLabel("Status: Idle")
        self.status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_label)
        self.setLayout(layout)

        # Styles
        self.setStyleSheet("""
            QWidget {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #1f2d3d,stop:1 #141821); color:#e6eef6;}
            QLineEdit,QTextEdit{background:#243242;color:#e6eef6;border:1px solid #2b6f9e;border-radius:6px;padding:5px;}
            QPushButton{background:#2ea44f;color:white;border-radius:8px;padding:8px;font-weight:bold;}
            QPushButton:disabled{background:#4b5563;}
            QScrollArea{border:none;background:transparent;}
        """)

    # ---------------- State ----------------
    def load_state(self):
        s=self.settings
        for t in s.get("tokens",[]): self._append_token(t.get("token"))
        self.channels_input.setText(s.get("channels",""))
        self.message_input.setPlainText(s.get("message",""))
        self.delay_input.setText(s.get("delay",""))
        self.repeat_input.setText(s.get("repeat",""))

    def save_state(self):
        s={}
        s["tokens"]=[{"token":t["token"]} for t in self.tokens]
        s["channels"]=self.channels_input.text()
        s["message"]=self.message_input.toPlainText()
        s["delay"]=self.delay_input.text()
        s["repeat"]=self.repeat_input.text()
        save_settings(s)

    # ---------------- Tokens ----------------
    def _append_token(self,token):
        cb=QCheckBox(token[:8]+"...")
        self.token_layout.addWidget(cb)
        self.tokens.append({"token":token,"checkbox":cb})

    def add_token(self):
        token,ok=QInputDialog.getText(self,"Add Token","Discord token:")
        if ok and token.strip():
            self._append_token(token.strip())
            self.save_state()

    # ---------------- Activation ----------------
    def activate_key_clicked(self):
        key=self.key_input.text().strip()
        if not key: QMessageBox.warning(self,"Error","Enter a key"); return
        self.activate_btn.setEnabled(False)
        self.status_label.setText("Activating...")
        QApplication.processEvents()
        ok,msg=activate_via_server(key)
        self.status_label.setText(msg)
        if ok:
            QMessageBox.information(self,"Activated","Key bound to this PC")
            self.on_activated_local()
        else:
            QMessageBox.warning(self,"Failed",msg)
            self.activate_btn.setEnabled(True)

    def on_activated_local(self):
        self.start_btn.setEnabled(True)
        self.activate_btn.setEnabled(False)
        self.key_input.setDisabled(True)

    # ---------------- Advertising ----------------
    def start_advertising(self):
        tokens=[t["token"] for t in self.tokens if t["checkbox"].isChecked()]
        channels=[c.strip() for c in self.channels_input.text().split() if c.strip()]
        message=self.message_input.toPlainText().strip()
        try: delay=int(self.delay_input.text() or "5")
        except: QMessageBox.warning(self,"Error","Delay must be integer"); return
        repeat=self.repeat_input.text().strip().lower()=="y"
        if not tokens: QMessageBox.warning(self,"Error","Select at least one token"); return
        self.status_label.setText("Status: Advertising...")
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        # Start threads with own control
        for token in tokens:
            control=ThreadControl()
            th=threading.Thread(target=send_message_loop,args=(token,channels,message,repeat,delay,control),daemon=True)
            th.start()
            self.threads.append(th)
            self.thread_controls.append(control)
        self.save_state()

    def stop_advertising(self):
        for c in self.thread_controls: c.running=False
        for t in self.threads: t.join(timeout=0.2)
        self.threads.clear()
        self.thread_controls.clear()
        self.status_label.setText("Status: Idle")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        QMessageBox.information(self,"Stopped","Advertising stopped")

    # ---------------- Tray ----------------
    def setup_tray(self):
        self.tray=QSystemTrayIcon(self)
        self.tray.setIcon(self.icon)
        self.tray.setToolTip("PAPISALKA HUB")
        menu=QMenu()
        open_action=QAction("Open",self); open_action.triggered.connect(self.show_normal)
        exit_action=QAction("Exit",self); exit_action.triggered.connect(self.exit_app)
        menu.addAction(open_action); menu.addAction(exit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray)
        self.tray.show()

    def show_normal(self):
        self.show(); self.raise_(); self.activateWindow()

    def on_tray(self,reason):
        if reason==QSystemTrayIcon.Trigger:
            if self.isVisible(): self.hide()
            else: self.show_normal()

    def closeEvent(self,event):
        event.ignore(); self.hide(); self.tray.showMessage("PAPISALKA HUB","Minimized to tray",QSystemTrayIcon.Information,2000)

    def exit_app(self):
        for c in self.thread_controls: c.running=False
        time.sleep(0.2)
        self.tray.hide()
        self.save_state()
        QApplication.quit()

# ---------------- Run ----------------
def main():
    app=QApplication(sys.argv)
    gui=App()
    gui.show()
    sys.exit(app.exec_())

if __name__=="__main__":
    main()
