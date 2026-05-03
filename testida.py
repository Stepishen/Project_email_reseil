import sys
import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QLineEdit, QPushButton, QListWidget,
    QDateTimeEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QCheckBox, QDialog, QFormLayout, QDialogButtonBox
)
from PyQt6.QtCore import QTimer, QDateTime, Qt, QSettings


# ---------- Диалог настроек SMTP ----------
class SMTPDialog(QDialog):
    def __init__(self, current_config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки SMTP")
        self.setMinimumWidth(350)

        layout = QFormLayout(self)

        self.server_edit = QLineEdit(current_config.get("server", ""))
        self.port_edit = QLineEdit(str(current_config.get("port", 587)))
        self.user_edit = QLineEdit(current_config.get("user", ""))
        self.password_edit = QLineEdit(current_config.get("password", ""))
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ssl_checkbox = QCheckBox("Использовать SSL")
        self.ssl_checkbox.setChecked(current_config.get("use_ssl", False))

        layout.addRow("SMTP-сервер:", self.server_edit)
        layout.addRow("Порт:", self.port_edit)
        layout.addRow("Пользователь:", self.user_edit)
        layout.addRow("Пароль:", self.password_edit)
        layout.addRow(self.ssl_checkbox)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def get_config(self):
        return {
            "server": self.server_edit.text().strip(),
            "port": int(self.port_edit.text().strip()),
            "user": self.user_edit.text().strip(),
            "password": self.password_edit.text(),
            "use_ssl": self.ssl_checkbox.isChecked()
        }


# ---------- Основное окно ----------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Почтовая рассылка")
        self.setGeometry(100, 100, 800, 650)

        # Хранилище заданий
        self.scheduled_jobs = []

        # Настройки SMTP загружаем через QSettings или используем значения по умолчанию
        self.settings = QSettings("MyCompany", "MailSender")
        self.smtp_config = {
            "server": self.settings.value("smtp/server", "smtp.gmail.com"),
            "port": int(self.settings.value("smtp/port", 587)),
            "user": self.settings.value("smtp/user", ""),
            "password": self.settings.value("smtp/password", ""),
            "use_ssl": self.settings.value("smtp/use_ssl", "false") == "true"
        }

        # --- Интерфейс ---
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Тема письма
        main_layout.addWidget(QLabel("Тема письма:"))
        self.subject_edit = QLineEdit()
        self.subject_edit.setPlaceholderText("Введите тему...")
        main_layout.addWidget(self.subject_edit)

        # Текст письма
        main_layout.addWidget(QLabel("Текст письма:"))
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("Введите текст сообщения...")
        main_layout.addWidget(self.text_edit)

        # Получатели
        main_layout.addWidget(QLabel("Получатели:"))
        recipient_layout = QHBoxLayout()
        self.recipient_input = QLineEdit()
        self.recipient_input.setPlaceholderText("email@example.com")
        recipient_layout.addWidget(self.recipient_input)
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self.add_recipient)
        recipient_layout.addWidget(add_btn)
        main_layout.addLayout(recipient_layout)

        self.recipient_list = QListWidget()
        main_layout.addWidget(self.recipient_list)
        del_recipient_btn = QPushButton("Удалить выбранного")
        del_recipient_btn.clicked.connect(self.delete_recipient)
        main_layout.addWidget(del_recipient_btn)

        # Выбор времени
        datetime_layout = QHBoxLayout()
        datetime_layout.addWidget(QLabel("Дата и время отправки:"))
        self.datetime_edit = QDateTimeEdit(QDateTime.currentDateTime())
        self.datetime_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        datetime_layout.addWidget(self.datetime_edit)
        main_layout.addLayout(datetime_layout)

        self.repeat_checkbox = QCheckBox("Повторять ежедневно")
        main_layout.addWidget(self.repeat_checkbox)

        # Кнопки управления
        schedule_btn = QPushButton("Запланировать отправку")
        schedule_btn.clicked.connect(self.schedule_email)
        main_layout.addWidget(schedule_btn)

        # Таблица заданий
        main_layout.addWidget(QLabel("Запланированные письма:"))
        self.job_table = QTableWidget(0, 4)
        self.job_table.setHorizontalHeaderLabels(["Время", "Получатели", "Текст (начало)", "Статус"])
        self.job_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        main_layout.addWidget(self.job_table)

        delete_job_btn = QPushButton("Удалить выбранное задание")
        delete_job_btn.clicked.connect(self.delete_job)
        main_layout.addWidget(delete_job_btn)

        # Кнопки отправки сейчас и настроек
        action_layout = QHBoxLayout()
        send_now_btn = QPushButton("Отправить сейчас")
        send_now_btn.clicked.connect(self.send_now)
        action_layout.addWidget(send_now_btn)

        smtp_settings_btn = QPushButton("Настройки SMTP")
        smtp_settings_btn.clicked.connect(self.open_smtp_settings)
        action_layout.addWidget(smtp_settings_btn)
        main_layout.addLayout(action_layout)

        # Таймер проверки расписания
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_scheduled)
        self.timer.start(60000)  # каждые 60 секунд

    # ==================== Вспомогательные функции ====================
    def is_valid_email(self, email: str) -> bool:
        """Примитивная проверка email."""
        return "@" in email and "." in email.split("@")[-1] if "@" in email else False

    def add_recipient(self):
        email = self.recipient_input.text().strip()
        if not self.is_valid_email(email):
            QMessageBox.warning(self, "Ошибка", "Некорректный email-адрес.")
            return
        # Проверка на дубликаты
        for i in range(self.recipient_list.count()):
            if self.recipient_list.item(i).text() == email:
                QMessageBox.information(self, "Внимание", "Такой получатель уже добавлен.")
                return
        self.recipient_list.addItem(email)
        self.recipient_input.clear()

    def delete_recipient(self):
        for item in self.recipient_list.selectedItems():
            self.recipient_list.takeItem(self.recipient_list.row(item))

    def schedule_email(self):
        recipients = [self.recipient_list.item(i).text() for i in range(self.recipient_list.count())]
        if not recipients:
            QMessageBox.warning(self, "Ошибка", "Добавьте хотя бы одного получателя.")
            return
        subject = self.subject_edit.text().strip()
        text = self.text_edit.toPlainText().strip()
        if not subject or not text:
            QMessageBox.warning(self, "Ошибка", "Тема и текст письма не могут быть пустыми.")
            return

        scheduled_time = self.datetime_edit.dateTime().toPyDateTime()
        # Приводим к локальному времени без микросекунд
        scheduled_time = scheduled_time.replace(second=0, microsecond=0)

        job = {
            "time": scheduled_time,
            "recipients": recipients.copy(),
            "subject": subject,
            "text": text,
            "repeat": self.repeat_checkbox.isChecked(),
            "sent": False
        }
        self.scheduled_jobs.append(job)
        self.update_table()
        QMessageBox.information(self, "Успех", "Письмо запланировано.")

    def delete_job(self):
        current_row = self.job_table.currentRow()
        if 0 <= current_row < len(self.scheduled_jobs):
            del self.scheduled_jobs[current_row]
            self.update_table()

    def update_table(self):
        self.job_table.setRowCount(len(self.scheduled_jobs))
        for row, job in enumerate(self.scheduled_jobs):
            time_str = job["time"].strftime("%d.%m.%Y %H:%M")
            recip_str = ", ".join(job["recipients"])
            text_preview = job["text"][:50] + ("..." if len(job["text"]) > 50 else "")
            status_str = "Отправлено" if job["sent"] else "Ожидает"
            self.job_table.setItem(row, 0, QTableWidgetItem(time_str))
            self.job_table.setItem(row, 1, QTableWidgetItem(recip_str))
            self.job_table.setItem(row, 2, QTableWidgetItem(text_preview))
            self.job_table.setItem(row, 3, QTableWidgetItem(status_str))

    # ==================== Отправка и расписание ====================
    def open_smtp_settings(self):
        dialog = SMTPDialog(self.smtp_config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_config = dialog.get_config()
            self.smtp_config.update(new_config)
            # Сохраняем в QSettings
            self.settings.setValue("smtp/server", new_config["server"])
            self.settings.setValue("smtp/port", new_config["port"])
            self.settings.setValue("smtp/user", new_config["user"])
            self.settings.setValue("smtp/password", new_config["password"])
            self.settings.setValue("smtp/use_ssl", "true" if new_config["use_ssl"] else "false")
            QMessageBox.information(self, "Настройки", "Настройки SMTP сохранены.")

    def send_now(self):
        """Немедленная отправка тестового письма."""
        recipients = [self.recipient_list.item(i).text() for i in range(self.recipient_list.count())]
        subject = self.subject_edit.text().strip()
        text = self.text_edit.toPlainText().strip()
        if not recipients or not subject or not text:
            QMessageBox.warning(self, "Ошибка", "Заполните тему, текст и получателей.")
            return
        job = {"recipients": recipients, "subject": subject, "text": text}
        self.send_email(job)

    def check_scheduled(self):
        """Вызывается таймером, отправляет письма, для которых наступило время."""
        now = datetime.datetime.now().replace(second=0, microsecond=0)
        for job in self.scheduled_jobs:
            if not job["sent"] and job["time"] <= now:
                self.send_email(job)
                if job["repeat"]:
                    # Создаём новое задание на следующий день
                    new_time = job["time"] + datetime.timedelta(days=1)
                    self.scheduled_jobs.append({
                        "time": new_time,
                        "recipients": job["recipients"],
                        "subject": job["subject"],
                        "text": job["text"],
                        "repeat": True,
                        "sent": False
                    })
                job["sent"] = True  # помечаем текущее как отправленное

        # Удаляем все отправленные задания (включая старые повторяющиеся)
        self.scheduled_jobs = [j for j in self.scheduled_jobs if not j["sent"]]
        self.update_table()

    def send_email(self, job):
        """
        Отправка email через SMTP.
        В случае ошибки выводится предупреждение.
        """
        # Проверяем заполненность настроек
        if not all([self.smtp_config["server"], self.smtp_config["user"], self.smtp_config["password"]]):
            QMessageBox.warning(self, "Ошибка", "Не заполнены настройки SMTP. Проверьте их в меню 'Настройки SMTP'.")
            return

        for recipient in job["recipients"]:
            try:
                msg = MIMEMultipart()
                msg["From"] = self.smtp_config["user"]
                msg["To"] = recipient
                msg["Subject"] = job["subject"]
                msg.attach(MIMEText(job["text"], "plain", "utf-8"))

                if self.smtp_config["use_ssl"]:
                    # SSL (обычно порт 465)
                    server = smtplib.SMTP_SSL(self.smtp_config["server"], self.smtp_config["port"])
                else:
                    # STARTTLS (обычно порт 587)
                    server = smtplib.SMTP(self.smtp_config["server"], self.smtp_config["port"])
                    server.starttls()

                server.login(self.smtp_config["user"], self.smtp_config["password"])
                server.sendmail(self.smtp_config["user"], recipient, msg.as_string())
                server.quit()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка отправки",
                                     f"Не удалось отправить письмо на {recipient}.\nОшибка: {str(e)}")
                return  # прерываем, чтобы не пытаться слать остальным при системной ошибке
        QMessageBox.information(self, "Отправка", f"Письмо успешно отправлено на {len(job['recipients'])} адрес(ов).")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())