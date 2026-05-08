from PySide6 import QtCore, QtWidgets


class ProfileView(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("RightPanel")
        self.detail_labels = {}
        self.social_layout = None
        self.skills_layout = None

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)

        content = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        profile_card = QtWidgets.QFrame()
        profile_card.setObjectName("SideCard")
        profile_layout = QtWidgets.QVBoxLayout(profile_card)
        profile_layout.setContentsMargins(16, 16, 16, 16)
        profile_layout.setSpacing(10)

        self.avatar = QtWidgets.QLabel("YH")
        self.avatar.setObjectName("LargeAvatar")
        self.avatar.setAlignment(QtCore.Qt.AlignCenter)
        self.avatar.setFixedSize(64, 64)

        self.name = QtWidgets.QLabel("Student Startup Community")
        self.name.setObjectName("ProfileName")
        self.name.setAlignment(QtCore.Qt.AlignCenter)
        self.name.setWordWrap(True)

        self.title = QtWidgets.QLabel("Topluluk üyesi")
        self.title.setObjectName("ProfileTitle")
        self.title.setAlignment(QtCore.Qt.AlignCenter)
        self.title.setWordWrap(True)

        self.role_badge = QtWidgets.QLabel("Üye")
        self.role_badge.setObjectName("RoleBadge")
        self.role_badge.setAlignment(QtCore.Qt.AlignCenter)

        profile_layout.addWidget(self.avatar, 0, QtCore.Qt.AlignHCenter)
        profile_layout.addWidget(self.name)
        profile_layout.addWidget(self.title)
        profile_layout.addWidget(self.role_badge, 0, QtCore.Qt.AlignHCenter)

        stats = QtWidgets.QHBoxLayout()
        self.connection_count = self._stat("0", "Bağlantı")
        self.profile_score = self._stat("0%", "Profil")
        stats.addLayout(self.connection_count)
        stats.addLayout(self.profile_score)
        profile_layout.addLayout(stats)

        details_card = self._card("Profil Bilgileri")
        details_layout = details_card.layout()
        for key, label in (
            ("company", "Şirket"),
            ("role", "Rol"),
            ("industry", "Sektör"),
            ("location", "Konum"),
            ("email", "E-posta"),
            ("phone", "Telefon"),
            ("website", "Web"),
        ):
            details_layout.addWidget(self._info_row(key, label))

        about_card = self._card("Hakkında")
        self.about = QtWidgets.QLabel("Profil bilgileri henüz eklenmedi.")
        self.about.setObjectName("BodyText")
        self.about.setWordWrap(True)
        self.about.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        about_card.layout().addWidget(self.about)

        skills_card = self._card("Yetenekler")
        self.skills_layout = QtWidgets.QVBoxLayout()
        self.skills_layout.setSpacing(6)
        skills_card.layout().addLayout(self.skills_layout)

        social_card = self._card("Sosyal Profiller")
        self.social_layout = QtWidgets.QVBoxLayout()
        self.social_layout.setSpacing(8)
        social_card.layout().addLayout(self.social_layout)

        layout.addWidget(profile_card)
        layout.addWidget(details_card)
        layout.addWidget(about_card)
        layout.addWidget(skills_card)
        layout.addWidget(social_card)
        layout.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.set_profile(None, [])

    def _card(self, title):
        card = QtWidgets.QFrame()
        card.setObjectName("SideCard")
        layout = QtWidgets.QVBoxLayout(card)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        heading = QtWidgets.QLabel(title)
        heading.setObjectName("SideTitle")
        layout.addWidget(heading)
        return card

    def _stat(self, value, label):
        stat = QtWidgets.QVBoxLayout()
        number = QtWidgets.QLabel(value)
        number.setObjectName("StatNumber")
        caption = QtWidgets.QLabel(label)
        caption.setObjectName("StatLabel")
        caption.setAlignment(QtCore.Qt.AlignCenter)
        number.setAlignment(QtCore.Qt.AlignCenter)
        stat.addWidget(number)
        stat.addWidget(caption)
        return stat

    def _info_row(self, key, title):
        row = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        label = QtWidgets.QLabel(title)
        label.setObjectName("FieldCaption")
        value = QtWidgets.QLabel("-")
        value.setObjectName("InfoValue")
        value.setWordWrap(True)
        value.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)

        self.detail_labels[key] = value
        layout.addWidget(label)
        layout.addWidget(value)
        return row

    def set_profile(self, username, users=None):
        user = None
        for candidate in users or []:
            if candidate.get("username") == username:
                user = candidate
                break

        if user is None and users:
            user = users[0]

        user = user or {}
        display_name = user.get("name") or username or "Student Startup Community"
        headline_parts = [part for part in (user.get("title"), user.get("company")) if part]
        title = " · ".join(headline_parts) or user.get("industry") or "Topluluk üyesi"
        initials = "".join(part[0].upper() for part in display_name.split() if part)[:2] or "YH"

        self.avatar.setText(initials)
        self.name.setText(display_name)
        self.title.setText(title)
        role = user.get("role") or "member"
        self.role_badge.setText("Admin" if role == "admin" else "Üye")

        for key, label in self.detail_labels.items():
            value = user.get(key) or "-"
            if key == "role" and value != "-":
                value = "Admin" if value == "admin" else "Üye"
            label.setText(value)

        self.about.setText(user.get("about") or "Profil bilgileri henüz eklenmedi.")
        self._set_skills(user.get("skills", ""))
        self._set_socials(user)
        self._set_stats(users or [], user)

    def _set_skills(self, skills):
        self._clear_layout(self.skills_layout)
        items = [item.strip() for item in skills.split(",") if item.strip()]
        if not items:
            empty = QtWidgets.QLabel("Henüz yetenek eklenmedi.")
            empty.setObjectName("SuggestionItem")
            empty.setWordWrap(True)
            self.skills_layout.addWidget(empty)
            return

        for item in items[:8]:
            chip = QtWidgets.QLabel(item)
            chip.setObjectName("SkillChip")
            chip.setWordWrap(True)
            self.skills_layout.addWidget(chip)

    def _set_socials(self, user):
        self._clear_layout(self.social_layout)
        socials = (
            ("LinkedIn", user.get("linkedin")),
            ("GitHub", user.get("github")),
            ("X / Twitter", user.get("x_profile")),
            ("Instagram", user.get("instagram")),
        )
        visible = [(name, url) for name, url in socials if url]

        if not visible:
            empty = QtWidgets.QLabel("Sosyal profil eklenmedi.")
            empty.setObjectName("SuggestionItem")
            empty.setWordWrap(True)
            self.social_layout.addWidget(empty)
            return

        for name, url in visible:
            link = QtWidgets.QLabel(f'<a href="{url}">{name}</a>')
            link.setObjectName("SocialLink")
            link.setOpenExternalLinks(True)
            link.setWordWrap(True)
            self.social_layout.addWidget(link)

    def _set_stats(self, users, user):
        connection_number = self.connection_count.itemAt(0).widget()
        profile_number = self.profile_score.itemAt(0).widget()
        connection_number.setText(str(max(len(users) - 1, 0)))

        fields = (
            "name", "email", "title", "company", "industry", "location",
            "website", "about", "skills", "linkedin", "github", "x_profile", "instagram", "role"
        )
        filled = sum(1 for field in fields if user.get(field))
        score = round((filled / len(fields)) * 100) if fields else 0
        profile_number.setText(f"{score}%")

    def _clear_layout(self, layout):
        while layout.count() > 0:
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
