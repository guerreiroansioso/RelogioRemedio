from __future__ import annotations

import json
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, QTime, Qt
from PySide6.QtGui import QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDateEdit,
    QFormLayout,
    QFrame,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTimeEdit,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
)


DATA_FILE = Path(__file__).with_name("medications.json")


def clock_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setFont(QFont("Segoe UI Emoji", 38))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "⏰")
    painter.end()

    return QIcon(pixmap)


@dataclass
class Medication:
    id: str
    name: str
    dosage: str
    times: list[str]
    start_date: str
    interval_hours: int = 8
    repeat_days: int = 1
    active: bool = True
    notes: str = ""
    last_taken: dict[str, str] | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "Medication":
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            name=data.get("name", ""),
            dosage=data.get("dosage", ""),
            times=list(data.get("times", [])),
            start_date=data.get("start_date", date.today().isoformat()),
            interval_hours=int(data.get("interval_hours", 8)),
            repeat_days=int(data.get("repeat_days", 1)),
            active=bool(data.get("active", True)),
            notes=data.get("notes", ""),
            last_taken=dict(data.get("last_taken") or {}),
        )


class MedicationStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.medications: list[Medication] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.medications = []
            return

        try:
            payload = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            self.medications = []
            return

        self.medications = [Medication.from_dict(item) for item in payload]

    def save(self) -> None:
        payload = [asdict(medication) for medication in self.medications]
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def upsert(self, medication: Medication) -> None:
        for index, existing in enumerate(self.medications):
            if existing.id == medication.id:
                self.medications[index] = medication
                break
        else:
            self.medications.append(medication)
        self.save()

    def remove(self, medication_id: str) -> None:
        self.medications = [med for med in self.medications if med.id != medication_id]
        self.save()


class MedicationWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.store = MedicationStore(DATA_FILE)
        self.current_medication_id: str | None = None
        self.updating_table = False

        self.setWindowTitle("Medication Clock")
        self.setWindowIcon(clock_icon())
        self.resize(920, 560)
        self.setMinimumSize(780, 480)

        self._build_ui()
        self._connect_signals()
        self.refresh_table()

    def _build_ui(self) -> None:
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(16)
        self.setCentralWidget(root)

        form_panel = QFrame()
        form_panel.setObjectName("panel")
        form_layout = QVBoxLayout(form_panel)
        form_layout.setSpacing(12)

        title = QLabel("Medication")
        title.setObjectName("title")
        form_layout.addWidget(title)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Medicine name")

        self.dosage_input = QLineEdit()
        self.dosage_input.setPlaceholderText("Dose, for example 500 mg")

        self.start_date_input = QDateEdit()
        self.start_date_input.setCalendarPopup(True)
        self.start_date_input.setDate(QDate.currentDate())

        self.active_input = QCheckBox("Active")
        self.active_input.setChecked(True)

        self.first_time_input = QTimeEdit()
        self.first_time_input.setDisplayFormat("HH:mm")
        self.first_time_input.setTime(QTime(8, 0))

        self.interval_input = QSpinBox()
        self.interval_input.setRange(1, 24)
        self.interval_input.setValue(8)
        self.interval_input.setSuffix(" hours")

        self.repeat_days_input = QSpinBox()
        self.repeat_days_input.setRange(1, 365)
        self.repeat_days_input.setValue(1)
        self.repeat_days_input.setSuffix(" days")

        self.schedule_preview = QLabel()
        self.schedule_preview.setObjectName("preview")
        self.schedule_preview.setWordWrap(True)

        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("Optional notes")

        details = QFormLayout()
        details.setLabelAlignment(Qt.AlignLeft)
        details.addRow("Name", self.name_input)
        details.addRow("Dosage", self.dosage_input)
        details.addRow("Start", self.start_date_input)
        details.addRow("First time", self.first_time_input)
        details.addRow("Every", self.interval_input)
        details.addRow("Repeat", self.repeat_days_input)
        details.addRow("Times", self.schedule_preview)
        details.addRow("Status", self.active_input)
        details.addRow("Notes", self.notes_input)
        form_layout.addLayout(details)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.save_button = QPushButton("Save")
        self.delete_button = QPushButton("Delete")
        self.clear_button = QPushButton("Clear")
        self.delete_button.setObjectName("dangerButton")
        for button in (self.save_button, self.clear_button, self.delete_button):
            button.setMinimumHeight(38)
            actions.addWidget(button, 1)
        form_layout.addLayout(actions)
        form_layout.addStretch()

        right_panel = QVBoxLayout()
        table_title = QLabel("Schedule")
        table_title.setObjectName("title")

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Date", "Time", "Name", "Dose", "Taken", "Notes"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)

        right_panel.addWidget(table_title)
        right_panel.addWidget(self.table)

        root_layout.addWidget(form_panel, 0)
        root_layout.addLayout(right_panel, 1)

        self.update_schedule_preview()

    def _connect_signals(self) -> None:
        self.first_time_input.timeChanged.connect(self.update_schedule_preview)
        self.interval_input.valueChanged.connect(self.update_schedule_preview)
        self.repeat_days_input.valueChanged.connect(self.update_schedule_preview)
        self.save_button.clicked.connect(self.save_medication)
        self.delete_button.clicked.connect(self.delete_selected)
        self.clear_button.clicked.connect(self.clear_form)
        self.table.itemSelectionChanged.connect(self.load_selected_medication)

    def update_schedule_preview(self) -> None:
        self.schedule_preview.setText(", ".join(self.generated_times()))

    def generated_times(self) -> list[str]:
        first_time = self.first_time_input.time()
        interval = self.interval_input.value()
        first_minutes = first_time.hour() * 60 + first_time.minute()
        current_minutes = first_minutes
        times: list[str] = []

        while current_minutes < first_minutes + 24 * 60:
            clock_minutes = current_minutes % (24 * 60)
            hours = clock_minutes // 60
            minutes = clock_minutes % 60
            times.append(f"{hours:02d}:{minutes:02d}")
            current_minutes += interval * 60

        return times

    def save_medication(self) -> None:
        name = self.name_input.text().strip()
        dosage = self.dosage_input.text().strip()
        times = self.generated_times()

        if not name:
            QMessageBox.warning(self, "Missing name", "Enter the medicine name.")
            return

        existing = self.find_medication(self.current_medication_id)
        medication = Medication(
            id=self.current_medication_id or str(uuid.uuid4()),
            name=name,
            dosage=dosage,
            times=times,
            start_date=self.start_date_input.date().toString("yyyy-MM-dd"),
            interval_hours=self.interval_input.value(),
            repeat_days=self.repeat_days_input.value(),
            active=self.active_input.isChecked(),
            notes=self.notes_input.text().strip(),
            last_taken=(existing.last_taken if existing else {}),
        )
        self.store.upsert(medication)
        self.current_medication_id = medication.id
        self.refresh_table(select_id=medication.id)
        self.status_bar.showMessage(f"Saved {medication.name}", 4000)

    def delete_selected(self) -> None:
        if not self.current_medication_id:
            return

        medication = self.find_medication(self.current_medication_id)
        if not medication:
            return

        answer = QMessageBox.question(
            self,
            "Delete medicine",
            f"Delete {medication.name} from the schedule?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.store.remove(medication.id)
        self.clear_form()
        self.refresh_table()
        self.status_bar.showMessage("Medicine deleted", 4000)

    def clear_form(self) -> None:
        self.current_medication_id = None
        self.name_input.clear()
        self.dosage_input.clear()
        self.start_date_input.setDate(QDate.currentDate())
        self.first_time_input.setTime(QTime(8, 0))
        self.interval_input.setValue(8)
        self.repeat_days_input.setValue(1)
        self.active_input.setChecked(True)
        self.notes_input.clear()
        self.update_schedule_preview()
        self.table.clearSelection()

    def load_selected_medication(self) -> None:
        if self.updating_table:
            return

        selected = self.table.selectedItems()
        if not selected:
            return

        row = selected[0].row()
        item = self.table.item(row, 0)
        medication_id = item.data(Qt.UserRole) if item else None
        medication = self.find_medication(medication_id)
        if not medication:
            return

        first_time = medication.times[0] if medication.times else "08:00"

        self.current_medication_id = medication.id
        self.name_input.setText(medication.name)
        self.dosage_input.setText(medication.dosage)
        self.start_date_input.setDate(QDate.fromString(medication.start_date, "yyyy-MM-dd"))
        self.first_time_input.setTime(QTime.fromString(first_time, "HH:mm"))
        self.interval_input.setValue(medication.interval_hours)
        self.repeat_days_input.setValue(medication.repeat_days)
        self.active_input.setChecked(medication.active)
        self.notes_input.setText(medication.notes)
        self.update_schedule_preview()

    def refresh_table(self, select_id: str | None = None) -> None:
        self.updating_table = True
        self.table.setRowCount(0)

        for dose_date, time_value, medication in self.schedule_rows():
            row = self.table.rowCount()
            self.table.insertRow(row)

            dose_date_text = dose_date.isoformat()
            values = [
                dose_date_text,
                time_value,
                medication.name,
                medication.dosage or "-",
                "",
                medication.notes or "-",
            ]

            taken = self.is_taken(medication, dose_date_text, time_value)

            for column, value in enumerate(values):
                table_item = QTableWidgetItem(value)
                table_item.setData(Qt.UserRole, medication.id)
                table_item.setData(Qt.UserRole + 1, time_value)
                table_item.setData(Qt.UserRole + 2, dose_date_text)
                table_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.table.setItem(row, column, table_item)

            taken_box = QCheckBox("Taken")
            taken_box.setChecked(taken)
            taken_box.setEnabled(medication.active)
            taken_box.stateChanged.connect(
                lambda state, med_id=medication.id, dose_time=time_value, dose_date=dose_date_text: self.set_taken_status(
                    med_id,
                    dose_time,
                    dose_date,
                    state == Qt.Checked.value,
                )
            )

            taken_cell = QWidget()
            taken_layout = QHBoxLayout(taken_cell)
            taken_layout.setContentsMargins(8, 0, 8, 0)
            taken_layout.addWidget(taken_box)
            taken_layout.setAlignment(Qt.AlignCenter)
            self.table.setCellWidget(row, 4, taken_cell)

            if medication.id == select_id:
                self.table.selectRow(row)

        self.table.resizeRowsToContents()
        self.updating_table = False

    def schedule_rows(self) -> list[tuple[date, str, Medication]]:
        rows: list[tuple[date, str, Medication]] = []

        for medication in self.store.medications:
            if not medication.times:
                continue

            start_date = self.parse_date(medication.start_date)
            first_minutes = self.minutes_from_time(medication.times[0])
            interval_minutes = medication.interval_hours * 60
            total_duration_minutes = medication.repeat_days * 24 * 60
            elapsed_minutes = 0

            while elapsed_minutes < total_duration_minutes:
                absolute_minutes = first_minutes + elapsed_minutes
                dose_date = start_date + timedelta(days=absolute_minutes // (24 * 60))
                clock_minutes = absolute_minutes % (24 * 60)
                dose_time = f"{clock_minutes // 60:02d}:{clock_minutes % 60:02d}"
                rows.append((dose_date, dose_time, medication))
                elapsed_minutes += interval_minutes

        return sorted(rows, key=lambda row: (row[0], self.minutes_from_time(row[1]), row[2].name.lower()))

    def taken_key(self, dose_date: str, time_value: str) -> str:
        return f"{dose_date} {time_value}"

    def is_taken(self, medication: Medication, dose_date: str, time_value: str) -> bool:
        if not medication.last_taken:
            return False

        key = self.taken_key(dose_date, time_value)
        return medication.last_taken.get(key) == dose_date or medication.last_taken.get(time_value) == dose_date

    def parse_date(self, value: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError:
            return date.today()

    def minutes_from_time(self, value: str) -> int:
        parsed = datetime.strptime(value, "%H:%M")
        return parsed.hour * 60 + parsed.minute

    def set_taken_status(self, medication_id: str, time_value: str, dose_date: str, taken: bool) -> None:
        if self.updating_table:
            return

        medication = self.find_medication(medication_id)
        if not medication:
            return

        if medication.last_taken is None:
            medication.last_taken = {}

        key = self.taken_key(dose_date, time_value)
        if taken:
            medication.last_taken[key] = dose_date
            medication.last_taken.pop(time_value, None)
            message = f"Marked {medication.name} at {dose_date} {time_value} as taken"
        else:
            medication.last_taken.pop(key, None)
            if medication.last_taken.get(time_value) == dose_date:
                medication.last_taken.pop(time_value, None)
            message = f"Unmarked {medication.name} at {dose_date} {time_value}"

        self.store.upsert(medication)
        self.status_bar.showMessage(message, 4000)
    def find_medication(self, medication_id: str | None) -> Medication | None:
        if not medication_id:
            return None
        return next((med for med in self.store.medications if med.id == medication_id), None)


def main() -> int:
    app = QApplication(sys.argv)
    app.setWindowIcon(clock_icon())
    window = MedicationWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())









