from PySide6 import QtCore, QtWidgets


class PostCard(QtWidgets.QFrame):
    def __init__(self, post, author):
        super().__init__()
        self.setObjectName("PostCard")
        self.setFrameShape(QtWidgets.QFrame.NoFrame)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(12)

        avatar = QtWidgets.QLabel(self._initials(author))
        avatar.setObjectName("Avatar")
        avatar.setAlignment(QtCore.Qt.AlignCenter)
        avatar.setFixedSize(44, 44)

        author_block = QtWidgets.QVBoxLayout()
        author_block.setSpacing(2)
        name = QtWidgets.QLabel(author.get("name") or author.get("username") or "Student Startup Community")
        name.setObjectName("PostAuthor")
        meta = QtWidgets.QLabel(self._meta_line(post, author))
        meta.setObjectName("PostMeta")
        author_block.addWidget(name)
        author_block.addWidget(meta)

        header.addWidget(avatar)
        header.addLayout(author_block)
        header.addStretch()
        layout.addLayout(header)

        content = QtWidgets.QLabel(post.get("content", ""))
        content.setObjectName("PostContent")
        content.setWordWrap(True)
        content.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(content)

        actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(8)
        for label in ("Beğen", "Yorum", "Paylaş"):
            button = QtWidgets.QPushButton(label)
            button.setObjectName("GhostButton")
            button.setCursor(QtCore.Qt.PointingHandCursor)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)

    def _initials(self, author):
        source = author.get("name") or author.get("username") or "YH"
        parts = [part[0].upper() for part in source.split() if part]
        return "".join(parts[:2]) or "YH"

    def _meta_line(self, post, author):
        title = author.get("title") or author.get("industry") or "Topluluk üyesi"
        timestamp = post.get("timestamp") or "az önce"
        return f"{title} · {timestamp}"


class FeedView(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.layout = QtWidgets.QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(14)

        composer = QtWidgets.QFrame()
        composer.setObjectName("ComposerCard")
        composer_layout = QtWidgets.QHBoxLayout(composer)
        composer_layout.setContentsMargins(16, 14, 16, 14)
        composer_layout.setSpacing(12)

        prompt = QtWidgets.QLineEdit()
        prompt.setObjectName("ComposerInput")
        prompt.setPlaceholderText("Bugün ne paylaşmak istersin?")

        share_button = QtWidgets.QPushButton("Paylaş")
        share_button.setObjectName("PrimaryButton")
        share_button.setCursor(QtCore.Qt.PointingHandCursor)
        share_button.setFixedWidth(96)

        composer_layout.addWidget(prompt)
        composer_layout.addWidget(share_button)

        title_row = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Akış")
        title.setObjectName("SectionTitle")
        subtitle = QtWidgets.QLabel("Topluluktan son güncellemeler")
        subtitle.setObjectName("SectionSubtitle")
        title_stack = QtWidgets.QVBoxLayout()
        title_stack.setSpacing(2)
        title_stack.addWidget(title)
        title_stack.addWidget(subtitle)
        title_row.addLayout(title_stack)
        title_row.addStretch()

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setObjectName("FeedScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)

        self.content = QtWidgets.QWidget()
        self.content_layout = QtWidgets.QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(12)
        self.content_layout.addStretch()
        self.scroll.setWidget(self.content)

        self.layout.addWidget(composer)
        self.layout.addLayout(title_row)
        self.layout.addWidget(self.scroll)

    def set_posts(self, posts, users=None):
        while self.content_layout.count() > 0:
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        user_map = {user.get("id"): user for user in users or []}
        for p in posts:
            author = p.get("user") or user_map.get(p.get("user_id"), {})
            self.content_layout.addWidget(PostCard(p, author))

        if not posts:
            empty = QtWidgets.QLabel("Henüz paylaşım yok.")
            empty.setObjectName("EmptyState")
            empty.setAlignment(QtCore.Qt.AlignCenter)
            self.content_layout.addWidget(empty)

        self.content_layout.addStretch()
