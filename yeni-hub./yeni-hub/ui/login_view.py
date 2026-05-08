from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Signal


class LoginView(QtWidgets.QWidget):
    login_success = Signal(str)

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.register_fields = {}
        self.setObjectName("LoginWindow")
        self.setWindowTitle('yeni-hub')
        self.resize(740, 780)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(42, 32, 42, 32)
        outer.setSpacing(16)

        brand = QtWidgets.QLabel("yeni-hub")
        brand.setObjectName("LoginBrand")
        tagline = QtWidgets.QLabel("Profesyonel profilini oluştur, bağlantılarını yönet")
        tagline.setObjectName("LoginTagline")

        card = QtWidgets.QFrame()
        card.setObjectName("LoginCard")
        card_layout = QtWidgets.QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(14)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("AuthTabs")
        self.tabs.addTab(self._build_login_tab(), "Giriş")
        self.tabs.addTab(self._build_register_tab(), "Kayıt Ol")
        card_layout.addWidget(self.tabs)

        outer.addWidget(brand, 0, QtCore.Qt.AlignHCenter)
        outer.addWidget(tagline, 0, QtCore.Qt.AlignHCenter)
        outer.addWidget(card)

        self.setStyleSheet("""
            QWidget#LoginWindow {
                background: #F4F6F8;
                font-family: Arial;
                color: #1F2933;
            }
            QLabel#LoginBrand {
                color: #0A66C2;
                font-size: 34px;
                font-weight: 800;
            }
            QLabel#LoginTagline {
                color: #607069;
                font-size: 14px;
            }
            QFrame#LoginCard {
                background: white;
                border: 1px solid #DCE6E1;
                border-radius: 8px;
            }
            QTabWidget::pane {
                border: none;
                margin-top: 12px;
            }
            QTabBar::tab {
                background: #F7F9FB;
                border: 1px solid #D9E2EC;
                border-radius: 7px;
                color: #52606D;
                min-width: 110px;
                padding: 9px 14px;
                margin-right: 8px;
            }
            QTabBar::tab:selected {
                background: #E8F2FF;
                color: #0A66C2;
                border: 1px solid #B8D8F8;
                font-weight: 700;
            }
            QLabel#LoginTitle {
                color: #17201C;
                font-size: 24px;
                font-weight: 700;
            }
            QLabel#LoginDescription, QLabel#FieldHint {
                color: #607069;
                font-size: 13px;
                line-height: 18px;
            }
            QLabel#FormSection {
                color: #17201C;
                font-size: 15px;
                font-weight: 700;
                margin-top: 8px;
            }
            QLabel#FieldLabel {
                color: #31433B;
                font-size: 12px;
                font-weight: 700;
            }
            QLineEdit#LoginInput, QTextEdit#ProfileTextarea {
                background: #F7F9FB;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 0 12px;
                color: #1F2933;
                font-size: 14px;
            }
            QLineEdit#LoginInput {
                min-height: 42px;
            }
            QTextEdit#ProfileTextarea {
                padding: 10px 12px;
            }
            QLineEdit#LoginInput:focus, QTextEdit#ProfileTextarea:focus {
                border: 1px solid #0A66C2;
                background: white;
            }
            QPushButton#PrimaryButton {
                background: #0A66C2;
                border: 1px solid #075AAB;
                border-radius: 7px;
                color: white;
                font-size: 14px;
                font-weight: 700;
                padding: 10px 14px;
            }
            QPushButton#PrimaryButton:hover {
                background: #075AAB;
            }
            QScrollArea {
                border: none;
                background: transparent;
            }
        """)

    def _build_login_tab(self):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        title = QtWidgets.QLabel("Hoş geldin")
        title.setObjectName("LoginTitle")
        description = QtWidgets.QLabel("Kullanıcı adın ve şifrenle profesyonel akışına dön.")
        description.setObjectName("LoginDescription")
        description.setWordWrap(True)

        self.username_input = QtWidgets.QLineEdit()
        self.username_input.setObjectName("LoginInput")
        self.username_input.setPlaceholderText('Kullanıcı adı')

        self.password_input = QtWidgets.QLineEdit()
        self.password_input.setObjectName("LoginInput")
        self.password_input.setPlaceholderText('Şifre')
        self.password_input.setEchoMode(QtWidgets.QLineEdit.Password)

        self.login_btn = QtWidgets.QPushButton('Giriş')
        self.login_btn.setObjectName("PrimaryButton")
        self.login_btn.setCursor(QtCore.Qt.PointingHandCursor)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addSpacing(8)
        layout.addWidget(self.username_input)
        layout.addWidget(self.password_input)
        layout.addWidget(self.login_btn)
        layout.addStretch()

        self.login_btn.clicked.connect(self.handle_login)
        self.username_input.returnPressed.connect(self.handle_login)
        self.password_input.returnPressed.connect(self.handle_login)
        return page

    def _build_register_tab(self):
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)

        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(12)

        title = QtWidgets.QLabel("Profesyonel profilini oluştur")
        title.setObjectName("LoginTitle")
        description = QtWidgets.QLabel("Temel bilgiler, iş deneyimi, yetenekler ve sosyal profiller tek kayıt formunda.")
        description.setObjectName("LoginDescription")
        description.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(description)

        layout.addWidget(self._section_label("Temel bilgiler"))
        self._add_field(layout, "username", "Kullanıcı adı *", "ornek: ayla")
        self._add_field(layout, "password", "Şifre *", "En az 6 karakter", password=True)
        self._add_field(layout, "name", "Ad Soyad *", "Ayla Demir")
        self._add_field(layout, "email", "E-posta *", "ayla@example.com")
        self._add_field(layout, "phone", "Telefon", "+994 ...")

        layout.addWidget(self._section_label("Profesyonel profil"))
        self._add_field(layout, "title", "Ünvan *", "Product Manager")
        self._add_field(layout, "company", "Şirket", "Yeni Labs")
        self._add_field(layout, "industry", "Sektör", "Teknoloji")
        self._add_field(layout, "location", "Konum", "Baku, Azerbaijan")
        self._add_field(layout, "website", "Web sitesi", "https://...")
        self._add_field(layout, "skills", "Yetenekler", "Python, Design, Growth")
        self._add_textarea(layout, "about", "Hakkında", "Kendini, deneyimini ve hedeflerini kısa anlat.")

        layout.addWidget(self._section_label("Sosyal profiller"))
        self._add_field(layout, "linkedin", "LinkedIn", "https://linkedin.com/in/...")
        self._add_field(layout, "github", "GitHub", "https://github.com/...")
        self._add_field(layout, "x_profile", "X / Twitter", "https://x.com/...")
        self._add_field(layout, "instagram", "Instagram", "https://instagram.com/...")

        hint = QtWidgets.QLabel("* Zorunlu alanlar")
        hint.setObjectName("FieldHint")
        self.register_btn = QtWidgets.QPushButton("Profili oluştur ve giriş yap")
        self.register_btn.setObjectName("PrimaryButton")
        self.register_btn.setCursor(QtCore.Qt.PointingHandCursor)

        layout.addWidget(hint)
        layout.addWidget(self.register_btn)
        layout.addStretch()

        self.register_btn.clicked.connect(self.handle_register)
        scroll.setWidget(page)
        return scroll

    def _section_label(self, text):
        label = QtWidgets.QLabel(text)
        label.setObjectName("FormSection")
        return label

    def _add_field(self, layout, key, label_text, placeholder, password=False):
        label = QtWidgets.QLabel(label_text)
        label.setObjectName("FieldLabel")
        field = QtWidgets.QLineEdit()
        field.setObjectName("LoginInput")
        field.setPlaceholderText(placeholder)
        if password:
            field.setEchoMode(QtWidgets.QLineEdit.Password)
        self.register_fields[key] = field
        layout.addWidget(label)
        layout.addWidget(field)

    def _add_textarea(self, layout, key, label_text, placeholder):
        label = QtWidgets.QLabel(label_text)
        label.setObjectName("FieldLabel")
        field = QtWidgets.QTextEdit()
        field.setObjectName("ProfileTextarea")
        field.setPlaceholderText(placeholder)
        field.setFixedHeight(92)
        self.register_fields[key] = field
        layout.addWidget(label)
        layout.addWidget(field)

    def handle_login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if not username or not password:
            QtWidgets.QMessageBox.warning(self, 'Uyarı', 'Kullanıcı adı ve şifre girin')
            return

        try:
            user = self.main_window.api_client.login(username, password)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                self,
                'Giriş başarısız',
                f'Kullanıcı adı veya şifre hatalı: {exc}'
            )
            return

        self.login_success.emit(user.username)
        self.close()

    def handle_register(self):
        profile = {}
        for key, field in self.register_fields.items():
            if isinstance(field, QtWidgets.QTextEdit):
                profile[key] = field.toPlainText().strip()
            else:
                profile[key] = field.text().strip()

        missing = [label for key, label in (
            ("username", "Kullanıcı adı"),
            ("password", "Şifre"),
            ("name", "Ad Soyad"),
            ("email", "E-posta"),
            ("title", "Ünvan"),
        ) if not profile.get(key)]

        if missing:
            QtWidgets.QMessageBox.warning(self, "Eksik bilgi", ", ".join(missing) + " gerekli.")
            return

        try:
            user = self.main_window.api_client.create_user(profile)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(
                self,
                "Kayıt oluşturulamadı",
                f"Kayıt sırasında sorun oluştu: {exc}"
            )
            return

        self.login_success.emit(user.username)
        self.close()
