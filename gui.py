import sys
from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QGroupBox,
    QTextEdit,
    QMessageBox,
)
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout
from pathlib import Path
import tomllib
import argparse

from hpc_nb_cli import set_logger, get_status, connect, disconnect


def load_config():
    """
    Load config with priority:
    1. config.toml next to this .py file
    2. ~/.hpc_jupyter_launcher_config.toml
    """
    candidates = [
        Path(__file__).parent / "config.toml",
        Path.home() / ".hpc_jupyter_launcher_config.toml",
    ]

    for path in candidates:
        if path.exists():
            try:
                with path.open("rb") as f:
                    cfg = tomllib.load(f)
                print(f"Loaded config from {path}")
                return cfg
            except Exception as e:
                print(f"Failed to load {path}: {e}")

    return {}


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        set_logger(self.log)
        self.setWindowTitle("HPC Jupyter Manager")
        self.resize(700, 600)

        main_layout = QVBoxLayout()

        # ---------- HPC ----------
        hpc_group = QGroupBox("[hpc]")
        hpc_layout = QFormLayout()

        self.host_edit = QLineEdit("")
        self.user_edit = QLineEdit("")
        self.key_edit = QLineEdit(r"")
        key_layout = QHBoxLayout()
        key_layout.addWidget(self.key_edit)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self.browse_key)
        key_layout.addWidget(browse_btn)

        hpc_layout.addRow("Host", self.host_edit)
        hpc_layout.addRow("User", self.user_edit)
        hpc_layout.addRow("SSH Key", key_layout)

        hpc_group.setLayout(hpc_layout)

        # ---------- SLURM (2 columns) ----------
        slurm_group = QGroupBox("[slurm]")
        slurm_layout = QGridLayout()

        self.partition_edit = QLineEdit("")
        self.time_edit = QLineEdit("")
        self.mem_edit = QLineEdit("")
        self.cpus_edit = QLineEdit("")
        self.conda_edit = QLineEdit("")
        self.port_edit = QLineEdit("")

        slurm_layout.addWidget(QGroupBoxLabel("Partition"), 0, 0)
        slurm_layout.addWidget(self.partition_edit, 0, 1)
        slurm_layout.addWidget(QGroupBoxLabel("Time"), 0, 2)
        slurm_layout.addWidget(self.time_edit, 0, 3)

        slurm_layout.addWidget(QGroupBoxLabel("Memory"), 1, 0)
        slurm_layout.addWidget(self.mem_edit, 1, 1)
        slurm_layout.addWidget(QGroupBoxLabel("CPUs"), 1, 2)
        slurm_layout.addWidget(self.cpus_edit, 1, 3)

        slurm_layout.addWidget(QGroupBoxLabel("Conda"), 2, 0)
        slurm_layout.addWidget(self.conda_edit, 2, 1)
        slurm_layout.addWidget(QGroupBoxLabel("Port"), 2, 2)
        slurm_layout.addWidget(self.port_edit, 2, 3)

        slurm_group.setLayout(slurm_layout)

        # ---------- LOG ----------
        log_group = QGroupBox("[log]")
        log_layout = QVBoxLayout()

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("Logs will appear here...")

        log_layout.addWidget(self.log_view)
        log_group.setLayout(log_layout)

        # ---------- BUTTONS ----------
        btn_layout = QHBoxLayout()

        self.start_btn = QPushButton("▶ Start")
        self.status_btn = QPushButton("ℹ Status")
        self.stop_btn = QPushButton("⏹ Stop")

        self.start_btn.clicked.connect(self.start)
        self.status_btn.clicked.connect(self.status)
        self.stop_btn.clicked.connect(self.stop)

        btn_layout.addWidget(self.start_btn)
        btn_layout.addWidget(self.status_btn)
        btn_layout.addWidget(self.stop_btn)

        # ---------- COMPOSE ----------
        main_layout.addWidget(hpc_group)
        main_layout.addWidget(slurm_group)
        main_layout.addWidget(log_group, stretch=1)  # ⭐ log 吃空间
        main_layout.addLayout(btn_layout)

        self.setLayout(main_layout)
        cfg = load_config()
        self.apply_config(cfg)

    # ---------- LOG ----------
    def log(self, msg):
        self.log_view.append(str(msg))

    # ---------- ACTIONS ----------
    def start(self):
        args = self.build_args()
        self.log("=== START ===")
        connect(args)

    def status(self):
        args = self.build_args()
        self.log("=== STATUS ===")
        get_status(args)

    def stop(self):
        args = self.build_args()
        self.log("=== STOP ===")
        disconnect(args)

    def browse_key(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select SSH Private Key", "", "All Files (*)"
        )
        if path:
            self.key_edit.setText(path)
            self.log(f"SSH key selected: {path}")

    def build_args(self):
        return argparse.Namespace(
            host=self.host_edit.text(),
            user=self.user_edit.text(),
            key=self.key_edit.text(),
            partition=self.partition_edit.text(),
            time=self.time_edit.text(),
            mem=self.mem_edit.text(),
            cpus=int(self.cpus_edit.text()),
            conda=self.conda_edit.text(),
            port=int(self.port_edit.text()),
        )

    def apply_config(self, cfg: dict):
        hpc = cfg.get("hpc", {})
        slurm = cfg.get("slurm", {})

        # --- HPC ---
        self.host_edit.setText(hpc.get("host", self.host_edit.text()))
        self.user_edit.setText(hpc.get("user", self.user_edit.text()))
        self.key_edit.setText(hpc.get("key", self.key_edit.text()))

        # --- SLURM ---
        self.partition_edit.setText(slurm.get("partition", self.partition_edit.text()))
        self.time_edit.setText(slurm.get("time", self.time_edit.text()))
        self.mem_edit.setText(slurm.get("mem", self.mem_edit.text()))
        self.cpus_edit.setText(str(slurm.get("cpus", self.cpus_edit.text())))
        self.conda_edit.setText(slurm.get("conda", self.conda_edit.text()))
        self.port_edit.setText(str(slurm.get("port", self.port_edit.text())))

        self.log("Config loaded")


class QGroupBoxLabel(QPushButton):
    """简单 label，用于 grid 对齐（不响应点击）"""
    def __init__(self, text):
        super().__init__(text)
        self.setEnabled(False)
        self.setStyleSheet("text-align: right; border: none;")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
