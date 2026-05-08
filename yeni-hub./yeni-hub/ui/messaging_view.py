from PySide6 import QtWidgets

class MessagingView(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(QtWidgets.QLabel('DM'))
        self.setLayout(layout)
