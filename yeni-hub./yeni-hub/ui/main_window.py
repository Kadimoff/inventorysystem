import os
import json
from requests.exceptions import RequestException
from api_client.api import ApiClient
from ui.feed_view import FeedView
from ui.profile_view import ProfileView
from PySide6 import QtWidgets
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget
from PySide6.QtCore import Qt

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, api_client: ApiClient):
        super().__init__()
        self.setObjectName("MainWindow")
        self.setWindowTitle('yeni-hub')
        self.resize(1240, 780)
        self.api_client = api_client
        self.users = []

        shell = QWidget()
        shell.setObjectName("AppShell")
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(20, 16, 20, 20)
        shell_layout.setSpacing(14)

        shell_layout.addWidget(self._build_top_bar())

        self.left_panel = self._build_left_panel([])
        self.center_widget = FeedView()
        self.right_panel = ProfileView()

        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("MainSplitter")
        splitter.addWidget(self.left_panel)
        splitter.addWidget(self.center_widget)
        splitter.addWidget(self.right_panel)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([260, 700, 300])

        shell_layout.addWidget(splitter)
        self.setCentralWidget(shell)

        self.setStyleSheet("""
            QWidget#AppShell {
                background: #F4F6F8;
                color: #1F2933;
                font-family: Arial;
            }
            QFrame#TopBar, QFrame#SideCard, QFrame#PostCard, QFrame#ComposerCard {
                background: white;
                border: 1px solid #D9E2EC;
                border-radius: 8px;
            }
            QSplitter::handle {
                background: transparent;
                width: 14px;
            }
            QLabel#Brand {
                color: #0A66C2;
                font-size: 24px;
                font-weight: 800;
            }
            QLabel#TopSubtitle, QLabel#SectionSubtitle, QLabel#PostMeta, QLabel#ProfileTitle,
            QLabel#StatLabel, QLabel#NavHint, QLabel#SuggestionItem, QLabel#FieldCaption {
                color: #64748B;
                font-size: 12px;
            }
            QLabel#SectionTitle, QLabel#SideTitle {
                color: #1F2933;
                font-size: 16px;
                font-weight: 700;
            }
            QLabel#PanelTitle {
                color: #1F2933;
                font-size: 15px;
                font-weight: 700;
            }
            QLabel#ConnectionName, QLabel#PostAuthor, QLabel#ProfileName {
                color: #1F2933;
                font-weight: 700;
            }
            QLabel#PostContent {
                color: #334155;
                font-size: 14px;
                line-height: 20px;
            }
            QLabel#BodyText, QLabel#InfoValue {
                color: #334155;
                font-size: 13px;
                line-height: 18px;
            }
            QLabel#FieldCaption {
                font-weight: 700;
            }
            QLabel#Avatar, QLabel#LargeAvatar {
                background: #E8F2FF;
                border: 1px solid #B8D8F8;
                border-radius: 22px;
                color: #0A66C2;
                font-weight: 800;
            }
            QLabel#LargeAvatar {
                border-radius: 32px;
                font-size: 20px;
            }
            QLabel#StatusPill {
                background: #ECFDF5;
                border: 1px solid #BBF7D0;
                border-radius: 12px;
                color: #047857;
                font-size: 12px;
                padding: 4px 10px;
            }
            QLabel#RoleBadge {
                background: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 12px;
                color: #475569;
                font-size: 12px;
                font-weight: 700;
                padding: 4px 10px;
            }
            QLabel#StatNumber {
                color: #0A66C2;
                font-size: 20px;
                font-weight: 800;
            }
            QLabel#EmptyState {
                color: #64748B;
                font-size: 14px;
                padding: 32px;
            }
            QFrame#ConnectionRow {
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 7px;
            }
            QLabel#SkillChip {
                background: #EEF6FF;
                border: 1px solid #B8D8F8;
                border-radius: 7px;
                color: #0A66C2;
                font-size: 12px;
                font-weight: 700;
                padding: 7px 10px;
            }
            QLabel#SocialLink {
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 7px;
                color: #0A66C2;
                padding: 8px 10px;
            }
            QLineEdit#ComposerInput {
                background: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                min-height: 38px;
                padding: 0 12px;
                color: #1F2933;
            }
            QLineEdit#ComposerInput:focus {
                border: 1px solid #0A66C2;
                background: white;
            }
            QPushButton#PrimaryButton {
                background: #0A66C2;
                border: 1px solid #075AAB;
                border-radius: 7px;
                color: white;
                font-weight: 700;
                padding: 8px 12px;
            }
            QPushButton#PrimaryButton:hover {
                background: #075AAB;
            }
            QPushButton#GhostButton {
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 7px;
                color: #475569;
                padding: 7px 12px;
            }
            QPushButton#GhostButton:hover {
                background: #EEF6FF;
                color: #0A66C2;
            }
            QPushButton#NavButton {
                background: transparent;
                border: 1px solid transparent;
                border-radius: 7px;
                color: #475569;
                padding: 8px 11px;
                font-weight: 700;
            }
            QPushButton#NavButton:hover {
                background: #EEF6FF;
                color: #0A66C2;
                border: 1px solid #B8D8F8;
            }
            QScrollArea#FeedScroll {
                background: transparent;
                border: none;
            }
        """)

    def _build_top_bar(self):
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        layout = QHBoxLayout(top_bar)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(16)

        brand_stack = QVBoxLayout()
        brand_stack.setSpacing(1)
        brand = QLabel("yeni-hub")
        brand.setObjectName("Brand")
        subtitle = QLabel("Profesyonel topluluk paneli")
        subtitle.setObjectName("TopSubtitle")
        brand_stack.addWidget(brand)
        brand_stack.addWidget(subtitle)

        status = QLabel("API bağlı")
        status.setObjectName("StatusPill")

        layout.addLayout(brand_stack)
        layout.addStretch()
        for label in ("Akış", "Ağım", "İşler", "Mesajlar"):
            nav_button = QtWidgets.QPushButton(label)
            nav_button.setObjectName("NavButton")
            nav_button.setCursor(Qt.PointingHandCursor)
            layout.addWidget(nav_button)
        layout.addWidget(status)
        return top_bar

    def _build_left_panel(self, users):
        panel = QFrame()
        panel.setObjectName("SideCard")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        title = QLabel("Bağlantılar")
        title.setObjectName("PanelTitle")
        hint = QLabel("Ağındaki kişiler")
        hint.setObjectName("NavHint")
        layout.addWidget(title)
        layout.addWidget(hint)

        self.connections_layout = QVBoxLayout()
        self.connections_layout.setSpacing(8)
        layout.addLayout(self.connections_layout)
        layout.addStretch()
        self._set_connections(users)
        return panel

    def _set_connections(self, users):
        if not hasattr(self, "connections_layout"):
            return

        while self.connections_layout.count() > 0:
            item = self.connections_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for user in users or [{"name": "Alice", "title": "Engineer"}, {"name": "Bob", "title": "Designer"}]:
            row = QFrame()
            row.setObjectName("ConnectionRow")
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(12, 10, 12, 10)
            row_layout.setSpacing(2)

            name = QLabel(user.get("name") or user.get("username") or "Student Startup Community")
            name.setObjectName("ConnectionName")
            title = QLabel(user.get("title") or user.get("industry") or "Topluluk üyesi")
            title.setObjectName("NavHint")
            title.setWordWrap(True)
            row_layout.addWidget(name)
            row_layout.addWidget(title)
            self.connections_layout.addWidget(row)

    def load_content(self, username=None):
        try:
            try:
                self.users = [vars(user) for user in self.api_client.get_users()]
            except Exception:
                self.users = []

            posts = self.api_client.get_posts()
            if posts:
                self.center_widget.set_posts(posts, self.users)
            else:
                self.center_widget.set_posts([], self.users)
            self._set_connections(self.users)
            self.right_panel.set_profile(username, self.users)
        except RequestException as e:
            print(f"Failed to load posts from API: {e}. Loading from local data.")
            self.load_local_data(username)
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            self.center_widget.set_posts([{'content': 'Error loading data.', 'user': {'username': 'system'}}], [])
    
    def load_local_data(self, username=None):
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        data_path = os.path.join(base_dir, 'data', 'sample_data.json')
        try:
            with open(data_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            users = data.get('users', [])
            self.center_widget.set_posts(data.get('posts', []), users)
            self._set_connections(users)
            self.right_panel.set_profile(username, users)
        except FileNotFoundError:
            self.center_widget.set_posts([{'content': 'No local data file found.', 'user': {'username': 'system'}}], [])
        except Exception as e:
            print(f"Error loading local data: {e}")
            self.center_widget.set_posts([{'content': 'Error loading local data.', 'user': {'username': 'system'}}], [])
