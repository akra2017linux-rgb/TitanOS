#!/usr/bin/python
"""Boas-vindas e seletor de fundos da sessão live."""
from pathlib import Path
import sys

from PyQt6.QtCore import QProcess, QSize, Qt
from PyQt6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QGridLayout, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QToolButton, QVBoxLayout,
)

FUNDO = Path("/usr/share/wallpapers/TitanOS")
LOGO = "/usr/share/pixmaps/titanos.png"
TEMAS = {"horizonte": "Horizonte glacial", "aurora": "Aurora violeta",
         "crepusculo": "Crepúsculo dourado", "eclipse": "Eclipse anular",
         "safira": "Nebulosa safira", "rubra": "Aurora rubra",
         "esmeralda": "Oásis esmeralda", "orbital": "Cidade orbital",
         "cobre": "Dunas de cobre", "prisma": "Anel prismático",
         "opala": "Céu de opala", "prata": "Mar de prata"}


class BoasVindas(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Boas-vindas ao TitanOS")
        self.setWindowIcon(QIcon(LOGO))
        self.setStyleSheet("""
            QDialog { background:#0b1927; }
            QLabel {color:#eaf4fb; font-size:14px; background:transparent}
            #produto {font-size:21px; font-weight:700}
            #edicao {color:#78ebdd; font-size:12px; font-weight:600}
            #titulo {font-size:29px; font-weight:650}
            #descricao {color:#b5cada; font-size:15px}
            #aviso {color:#b5cada; font-size:12px}
            QToolButton {background:#132637; color:#dfedf5; font-size:12px;
                         border:2px solid #213a4b; border-radius:9px; padding:5px}
            QToolButton:hover {border-color:#8eafc2}
            QToolButton:checked {border-color:#44e7d1; background:#12363e}
            QPushButton {background:#193347; color:#f2f9ff; font-size:14px;
                         border:1px solid #315168; border-radius:8px; padding:10px 18px}
            QPushButton:hover {border-color:#6fdad0}
            #entrar {background:#55ebd3; color:#072023; border:none; font-weight:650}
            #entrar:hover {background:#87f5e5}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 24, 30, 26)
        layout.setSpacing(10)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(LOGO).scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        header.addWidget(QLabel("TitanOS", objectName="produto"))
        header.addStretch()
        header.addWidget(QLabel("0.4   /   SESSÃO LIVE", objectName="edicao"))
        layout.addLayout(header)
        layout.addSpacing(5)
        layout.addWidget(QLabel("Que bom ter você aqui!", objectName="titulo"))
        layout.addWidget(QLabel("Escolha uma paisagem para sua área de trabalho.", objectName="descricao"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        self.buttons = {}
        self.aplicador = QProcess(self)
        self.aplicador.finished.connect(self.resultado)
        self.aplicador.errorOccurred.connect(self.erro)
        self.atual = "horizonte"
        self.escolha = self.atual
        for indice, (chave, nome) in enumerate(TEMAS.items()):
            button = QToolButton()
            button.setText(nome)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setCheckable(True)
            button.setIcon(QIcon(str(FUNDO / (chave + ".jpg"))))
            button.setIconSize(QSize(132, 74))
            button.setFixedSize(152, 106)
            button.clicked.connect(lambda _checked, c=chave: self.aplicar(c))
            self.buttons[chave] = button
            self.group.addButton(button)
            grid.addWidget(button, indice // 4, indice % 4)
        self.buttons[self.atual].setChecked(True)
        layout.addLayout(grid)
        self.estado = QLabel("Português do Brasil    •    Teclado ABNT2    •    Horário de Brasília",
                             objectName="aviso")
        layout.addWidget(self.estado)
        layout.addSpacing(13)
        footer = QHBoxLayout()
        instalar = QPushButton("Instalar TitanOS")
        instalar.setAutoDefault(False)
        instalar.clicked.connect(self.instalar)
        footer.addWidget(instalar)
        footer.addStretch()
        entrar = QPushButton("Explorar o sistema", objectName="entrar")
        entrar.clicked.connect(self.accept)
        entrar.setDefault(True)
        footer.addWidget(entrar)
        layout.addLayout(footer)
        QShortcut(QKeySequence("F8"), self, activated=self.instalar)
        self.setFixedSize(self.sizeHint())

    def aplicar(self, chave):
        self.escolha = chave
        for botao in self.buttons.values():
            botao.setEnabled(False)
        self.aplicador.start("/usr/bin/plasma-apply-wallpaperimage", [str(FUNDO / (chave + ".jpg"))])

    def resultado(self, codigo, *_):
        for botao in self.buttons.values():
            botao.setEnabled(True)
        if codigo == 0:
            self.atual = self.escolha
            self.estado.setText("Papel de parede aplicado • " + TEMAS[self.atual])
        else:
            self.buttons[self.atual].setChecked(True)
            self.estado.setText("Não foi possível trocar a imagem. Tente novamente pelo menu da área de trabalho.")

    def erro(self, *_):
        self.resultado(1)

    def instalar(self):
        if QProcess.startDetached("/usr/bin/calamares", []):
            self.accept()
        else:
            QMessageBox.warning(self, "TitanOS", "Não foi possível abrir o instalador.")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setDesktopFileName("titanos-inicio")
    janela = BoasVindas()
    janela.show()
    sys.exit(app.exec())
