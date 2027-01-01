#!/usr/bin/python
"""Central de Atualizações TitanOS 0.4, desenvolvimento experimental.
--demo usa dados fictícios e não executa comandos.
"""
from pathlib import Path
import os, sys
from PyQt6.QtCore import QProcess, QProcessEnvironment, QTimer
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QMessageBox)
from update_core import interpret

class Central(QMainWindow):
    def __init__(self, demo=False):
        super().__init__()
        self.demo = demo
        self.setWindowTitle("TitanOS 0.4 | Central de Atualizações (experimental)")
        self.resize(800, 500)
        root = QWidget(); self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(24,24,24,24); v.setSpacing(16)
        self.setStyleSheet("""
        QWidget {background:#0b1927;color:#eef7fb;font-size:14px}
        QLabel#title {font-size:27px;font-weight:700;color:#53e6db}
        QLabel#sub {color:#b7c9d2}
        QPushButton {background:#193347;border:1px solid #315168;padding:12px;border-radius:7px}
        QPushButton:hover {border-color:#53e6db}
        QPushButton:disabled {color:#85999f}
        QTableWidget {gridline-color:#25434d;background:#07131c}
        QHeaderView::section {background:#193347;color:#eef7fb;padding:8px}
        """)
        v.addWidget(QLabel("Central de Atualizações", objectName="title"))
        self.banner = QLabel("DEMONSTRAÇÃO: dados fictícios, sem downloads." if demo else
                            "Consulta segura; a instalação abre o Pacman no terminal com sua autorização.", objectName="sub")
        self.banner.setWordWrap(True); v.addWidget(self.banner)
        self.status = QLabel("Aguardando consulta."); self.status.setWordWrap(True); v.addWidget(self.status)
        self.table = QTableWidget(0,3); self.table.setHorizontalHeaderLabels(["Pacote","Versão instalada","Nova versão"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v.addWidget(self.table)
        row = QHBoxLayout()
        self.check = QPushButton("Verificar atualizações"); self.check.clicked.connect(self.refresh)
        row.addWidget(self.check); row.addStretch()
        self.install_btn = QPushButton("Atualizar sistema"); self.install_btn.setEnabled(False)
        self.install_btn.setToolTip("Atualização completa com autenticação e confirmação no terminal.")
        self.install_btn.clicked.connect(self.install_updates)
        row.addWidget(self.install_btn); v.addLayout(row)
        self.process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment(); env.insert("LC_ALL","C")
        # Evitar reaproveitar override externo do caminho temporário do Pacman.
        env.remove("CHECKUPDATES_DB")
        self.process.setProcessEnvironment(env)
        self.process.finished.connect(self.done); self.process.errorOccurred.connect(self.process_error)
        self.timer=QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.timeout)
    def refresh(self):
        if self.demo:
            self.show_result(interpret(0,"titanos-branding 0.3-1 -> 0.4-1\ntitanos-wallpapers 0.3-1 -> 0.4-1"))
            return
        if os.geteuid()==0 or Path("/etc/titanos-live").exists():
            self.status.setText("Consulta bloqueada nesta sessão. Use uma conta comum em sistema instalado.")
            return
        if not Path("/usr/bin/checkupdates").is_file():
            self.status.setText("Instale pacman-contrib na imagem de desenvolvimento; consulta indisponível.")
            return
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return
        self.table.setRowCount(0); self.install_btn.setEnabled(False); self.check.setEnabled(False); self.status.setText("Consultando os repositórios…")
        self.process.start("/usr/bin/checkupdates",[])
        self.timer.start(120000)
    def done(self, code, exit_status):
        self.timer.stop()
        self.check.setEnabled(True)
        if exit_status != QProcess.ExitStatus.NormalExit:
            self.status.setText("Consulta interrompida. Tente novamente.")
            return
        self.show_result(interpret(code,bytes(self.process.readAllStandardOutput()).decode("utf-8","replace"),
                                  bytes(self.process.readAllStandardError()).decode("utf-8","replace")))
    def process_error(self, _):
        self.timer.stop(); self.check.setEnabled(True); self.status.setText("Falha ao iniciar ou executar a consulta.")
    def timeout(self):
        self.process.kill()
        self.status.setText("Tempo de consulta excedido.")
    def show_result(self, r):
        self.table.setRowCount(0)
        self.install_btn.setEnabled(False)
        if r.state=="error":
            self.status.setText(r.error); return
        if r.state=="none":
            self.status.setText("Nenhuma atualização disponível na consulta."); return
        self.status.setText(f"{len(r.updates)} atualização(ões) {'de exemplo' if self.demo else 'encontrada(s)'}.")
        self.table.setRowCount(len(r.updates))
        self.install_btn.setEnabled(not self.demo and os.geteuid()!=0 and not Path("/etc/titanos-live").exists())
        for i,u in enumerate(r.updates):
            for j,x in enumerate((u.package,u.current,u.available)):
                self.table.setItem(i,j,QTableWidgetItem(x))

    def install_updates(self):
        if self.demo or os.geteuid()==0 or Path("/etc/titanos-live").exists():
            QMessageBox.warning(self,"TitanOS","Atualizações só podem ser instaladas em uma sessão de usuário instalada.")
            return
        if Path("/var/lib/pacman/db.lck").exists():
            QMessageBox.warning(self,"TitanOS","Outra operação do Pacman está em andamento.")
            return
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return
        if not all(Path(x).is_file() for x in ("/usr/bin/konsole","/usr/bin/sudo","/usr/bin/pacman")):
            QMessageBox.warning(self,"TitanOS","Konsole, sudo ou Pacman indisponível.")
            return
        choice=QMessageBox.question(self,"Atualizar TitanOS?",
            "O terminal abrirá a atualização completa do sistema (pacman -Syu). Salve seu trabalho. "
            "Verifique avisos do Arch, o espaço livre e os detalhes antes de confirmar no terminal.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if choice != QMessageBox.StandardButton.Yes:
            return
        ok,_pid=QProcess.startDetached("/usr/bin/konsole",["--hold","-e","/usr/bin/sudo","/usr/bin/pacman","-Syu"])
        if not ok:
            QMessageBox.warning(self,"TitanOS","Não foi possível abrir o terminal.")
            return
        self.install_btn.setEnabled(False)
        self.status.setText("A atualização foi aberta no terminal. Confira o resultado e consulte novamente.")

if __name__=="__main__":
    demo="--demo" in sys.argv
    app=QApplication([sys.argv[0]])
    window=Central(demo)
    window.show()
    sys.exit(app.exec())
