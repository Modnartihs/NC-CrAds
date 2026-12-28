from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QListWidget,
                               QVBoxLayout)

from ..i18n import tr
from . import theme


class CustomPresetDialog(QDialog):
    def __init__(self, parent, lines: list[str], folders: list[str], name: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("pd.title", "Créer un préréglage perso"))
        self.name = QLineEdit(name)
        self.name.setToolTip(tr("pd.name_tip", "Le nom du préréglage, dans « Mes préréglages ». Obligatoire."))
        self.tip = QLineEdit()
        self.tip.setPlaceholderText(tr("pd.tip_ph", "Ce que fait le préréglage (facultatif)"))
        self.tip.setToolTip(tr("pd.tip_tip", "La description, affichée en infobulle et dans l'onglet Préréglages."))
        self.folder = QComboBox()
        self.folder.setEditable(True)
        self.folder.addItem("")
        for f in folders:
            self.folder.addItem(f)
        self.folder.setToolTip(tr("pd.folder_tip", "Un dossier dans « Mes préréglages », pour les ranger "
                                                   "(facultatif) : choisissez-en un ou tapez un nouveau nom."))
        self.items = QListWidget()
        self.items.addItems(lines)
        self.items.setToolTip(tr("pd.items_tip", "Ce qui sera enregistré : ces animations et ces effets fixes, "
                                                 "avec leurs réglages et leurs temps."))
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_btn = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_btn.setText(tr("pd.save", "Enregistrer"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form = QFormLayout()
        form.addRow(tr("pd.name", "Nom"), self.name)
        form.addRow(tr("pd.tip", "Description"), self.tip)
        form.addRow(tr("pd.folder", "Dossier"), self.folder)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel(tr("pd.contents", "Sera enregistré :")))
        lay.addWidget(self.items, 1)
        note = QLabel(tr("pd.note", "Les temps sont gardés tels quels ; le préréglage se posera actif dans tous "
                                    "les formats."))
        note.setWordWrap(True)
        theme.mark(note, "hint")
        lay.addWidget(note)
        lay.addWidget(self.buttons)
        self.name.textChanged.connect(self._check)
        self._check()
        self.resize(460, 380)

    def _check(self, *_):
        self.ok_btn.setEnabled(bool(self.name.text().strip()))

    def values(self) -> tuple[str, str, str]:
        return self.name.text().strip(), self.tip.text().strip(), self.folder.currentText().strip()


def ask(parent, lines: list[str], folders: list[str], name: str = "") -> tuple[str, str, str] | None:
    dlg = CustomPresetDialog(parent, lines, folders, name)
    return dlg.values() if dlg.exec() == QDialog.DialogCode.Accepted else None
