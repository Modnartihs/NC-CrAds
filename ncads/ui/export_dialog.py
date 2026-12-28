from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRegularExpression, QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QRegularExpressionValidator
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
                               QVBoxLayout)

from .. import formats as F
from ..export import writer
from ..export.verify import ERR
from ..i18n import tr
from .document import Document


class ExportDialog(QDialog):
    def __init__(self, doc: Document, settings: QSettings, parent=None):
        super().__init__(parent)
        self.doc, self.settings = doc, settings
        self.setWindowTitle(tr("export.title", "Exporter la pub"))
        self.resize(720, 640)
        p = doc.project
        self.ad_id = QLineEdit(p.ad_id)
        self.ad_id.setValidator(QRegularExpressionValidator(QRegularExpression("[a-z][a-z0-9_]*")))
        self.author = QLineEdit(p.author)
        self.root = QLineEdit(p.depot_root)
        self.root.setPlaceholderText(p.root())
        home = writer.wolvenkit_project_of(doc.dir) if doc.path else None
        self.wk = QLineEdit(str(home) if home else settings.value("export/wk_project", ""))
        b_wk = QPushButton(tr("export.browse", "Parcourir…"))
        b_wk.clicked.connect(self._browse)
        wk_row = QHBoxLayout()
        wk_row.addWidget(self.wk)
        wk_row.addWidget(b_wk)
        self.mode_json = QRadioButton(tr("export.mode_json", "JSON à importer dans WolvenKit"))
        self.mode_json.setChecked(True)
        self.mode_native = QRadioButton(tr("export.mode_native", "Fichiers natifs (WolvenKit CLI)"))
        self.mode_native.setEnabled(False)
        self.mode_native.setToolTip(tr("export.native_later", "Plus tard : demande la CLI de WolvenKit et le runtime .NET 10."))
        self.districts = QListWidget()
        for d in F.DISTRICTS:
            it = QListWidgetItem(d)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if d in p.districts else Qt.CheckState.Unchecked)
            self.districts.addItem(it)
        b_all = QPushButton(tr("export.all", "Tous"))
        b_none = QPushButton(tr("export.none", "Aucun"))
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none.clicked.connect(lambda: self._check_all(False))
        drow = QHBoxLayout()
        drow.addWidget(b_all)
        drow.addWidget(b_none)
        drow.addStretch(1)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        form = QFormLayout()
        form.addRow(tr("kind.ad_id", "Identifiant de la pub"), self.ad_id)
        form.addRow(tr("export.author", "Auteur"), self.author)
        form.addRow(tr("export.root", "Dossier dans l'archive"), self.root)
        form.addRow(tr("export.wk", "Projet WolvenKit"), wk_row)
        form.addRow(tr("export.mode", "Sortie"), self.mode_json)
        form.addRow("", self.mode_native)
        form.addRow(tr("export.districts", "Districts"), self.districts)
        form.addRow("", drow)
        self.buttons = QDialogButtonBox()
        self.b_check = self.buttons.addButton(tr("export.check", "Vérifier"), QDialogButtonBox.ButtonRole.ActionRole)
        self.b_export = self.buttons.addButton(tr("export.go", "Exporter"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.b_open = self.buttons.addButton(tr("export.open", "Ouvrir le dossier"), QDialogButtonBox.ButtonRole.ActionRole)
        self.b_open.setEnabled(False)
        self.buttons.addButton(QDialogButtonBox.StandardButton.Close)
        self.b_check.clicked.connect(self.check)
        self.b_export.clicked.connect(self.export)
        self.b_open.clicked.connect(self._open_folder)
        self.buttons.rejected.connect(self.reject)
        for w, tip in (
                (self.ad_id, tr("kind.ad_id_tip", "Identifiant unique de la pub : il nomme les fichiers et les "
                                                  "records TweakXL. Lettres minuscules, chiffres et _.")),
                (self.author, tr("kind.ad_author_tip", "Votre nom de moddeur : il range les fichiers de la pub dans "
                                                       "l'archive (ncads\\<auteur>\\<pub>).")),
                (self.root, tr("export.root_tip", "Dossier des fichiers dans l'archive du jeu. Vide : la valeur "
                                                  "grisée, construite depuis l'auteur et l'identifiant.")),
                (self.wk, tr("export.wk_tip", "Le dossier de votre projet WolvenKit (celui qui contient le "
                                              ".cpmodproj) : les fichiers y sont écrits, prêts à importer.")),
                (b_wk, tr("export.browse_tip", "Choisir le dossier du projet WolvenKit.")),
                (self.mode_json, tr("export.mode_json_tip", "Écrit des .json que WolvenKit importe (clic droit > "
                                                            "Importer), plus les PNG des textures.")),
                (self.districts, tr("export.districts_tip", "Les quartiers de Night City où la pub peut apparaître "
                                                            "sur les panneaux.")),
                (b_all, tr("export.all_tip", "Cocher tous les quartiers.")),
                (b_none, tr("export.none_tip", "Décocher tous les quartiers.")),
                (self.b_check, tr("kind.ad_check_tip", "Vérifier la pub sans rien écrire.")),
                (self.b_export, tr("export.go_tip", "Vérifier, puis écrire les fichiers dans le projet WolvenKit.")),
                (self.b_open, tr("export.open_tip", "Ouvrir le dossier où les fichiers viennent d'être écrits.")),
                (self.buttons.button(QDialogButtonBox.StandardButton.Close),
                 tr("export.close_tip", "Fermer sans exporter (les réglages saisis sont gardés)."))):
            w.setToolTip(tip)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel(tr("export.report", "Rapport")))
        lay.addWidget(self.report, 1)
        lay.addWidget(self.buttons)
        self._last_dir: Path | None = None

    def _check_all(self, on: bool):
        state = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
        for i in range(self.districts.count()):
            self.districts.item(i).setCheckState(state)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("export.wk", "Projet WolvenKit"), self.wk.text())
        if d:
            self.wk.setText(d)

    def _apply_fields(self) -> bool:
        ad = self.ad_id.text().strip()
        if not ad:
            self.report.setPlainText(tr("err.ad_id", "Identifiant invalide : lettres minuscules, chiffres et _ "
                                                     "(commence par une lettre)."))
            return False
        dist = [self.districts.item(i).text() for i in range(self.districts.count())
                if self.districts.item(i).checkState() == Qt.CheckState.Checked]
        author, root = self.author.text().strip(), self.root.text().strip()

        def fn(p):
            p.ad_id, p.author, p.depot_root = ad, author, root
            p.districts = dist
        self.doc.edit(tr("undo.export_settings", "Réglages d'export"), fn)
        return True

    def _show(self, findings, extra: list[str] | None = None):
        lines = []
        errs = [m for lvl, m in findings if lvl == ERR]
        warns = [m for lvl, m in findings if lvl != ERR]
        lines.append(tr("export.summary", "{e} erreur(s), {w} avertissement(s).", e=len(errs), w=len(warns)))
        lines += [f"ERREUR  {m}" for m in errs] + [f"AVERT   {m}" for m in warns]
        lines += extra or []
        self.report.setPlainText("\n".join(lines))

    def check(self):
        if not self._apply_fields():
            return None
        try:
            built = writer.build(self.doc.project, self.doc.dir)
        except Exception as e:
            self.report.setPlainText(f"ERREUR  {e}")
            return None
        self._show(built.findings)
        return built

    def export(self):
        built = self.check()
        if built is None:
            return
        if any(lvl == ERR for lvl, _m in built.findings):
            return
        wk = Path(self.wk.text().strip())
        if not wk.is_dir() or not any(wk.glob("*.cpmodproj")):
            QMessageBox.warning(self, self.windowTitle(),
                                tr("export.not_wk", "Choisir le dossier d'un projet WolvenKit (il contient un .cpmodproj)."))
            return
        if (wk / "source" / "archive" / "base").exists():
            r = QMessageBox.question(self, self.windowTitle(), tr(
                "export.base_warn", "Ce projet contient source/archive/base/ : ces fichiers partiront eux aussi dans le .archive au moment du pack. Exporter quand même ?"))
            if r != QMessageBox.StandardButton.Yes:
                return
        self.settings.setValue("export/wk_project", str(wk))
        try:
            files = writer.write_json_mode(built, self.doc.project, wk)
        except Exception as e:
            self.report.appendPlainText(f"ERREUR  {e}")
            return
        self._last_dir = wk / "source" / "raw" / Path(*self.doc.project.root().split("\\"))
        notice = [f for f in files if f.name.startswith("LISEZ-MOI")]
        extra = ["", tr("export.done", "{n} fichiers écrits dans {wk}.", n=len(files), wk=wk)]
        if notice:
            extra.append(tr("export.notice", "Étapes suivantes dans WolvenKit : {f}", f=notice[0]))
        self._show(built.findings, extra)
        self.b_open.setEnabled(True)

    def _open_folder(self):
        if self._last_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._last_dir)))
