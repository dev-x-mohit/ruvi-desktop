"""Dialog to inspect and delete user-approved persistent memories."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from ruvi.assistant.memory import PersistentMemoryStore
from ruvi.ui.theme import SECONDARY_TEXT


class MemoryDialog(QDialog):
    """Inspect, delete, or clear saved local SQLite memories."""

    def __init__(self, store: PersistentMemoryStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("RŪVI Saved Memories")
        self.setMinimumSize(420, 340)
        self._store = store

        layout = QVBoxLayout(self)
        note = QLabel(
            "Only explicitly saved items are stored locally in SQLite. "
            "Secrets and raw audio are never stored."
        )
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {SECONDARY_TEXT}; font-size: 11px;")

        self._list = QListWidget()
        self._reload()

        btn_row = QHBoxLayout()
        del_btn = QPushButton("Delete Selected")
        clear_btn = QPushButton("Clear All")
        close_btn = QPushButton("Close")

        del_btn.clicked.connect(self._delete_selected)
        clear_btn.clicked.connect(self._clear_all)
        close_btn.clicked.connect(self.accept)

        btn_row.addWidget(del_btn)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)

        layout.addWidget(note)
        layout.addWidget(self._list, 1)
        layout.addLayout(btn_row)

    def _reload(self) -> None:
        self._list.clear()
        for mem in self._store.list_memories():
            item = QListWidgetItem(f"[{mem.category}] {mem.content}")
            item.setData(Qt.ItemDataRole.UserRole, mem.id)
            self._list.addItem(item)

    def _delete_selected(self) -> None:
        item = self._list.currentItem()
        if item is None:
            return
        mem_id = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(mem_id, int):
            self._store.forget_by_id(mem_id)
            self._reload()

    def _clear_all(self) -> None:
        if self._list.count() == 0:
            return
        ans = QMessageBox.question(
            self,
            "Clear All Saved Memories",
            "Permanently delete all saved memories?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._store.clear_all()
            self._reload()
