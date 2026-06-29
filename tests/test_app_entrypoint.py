import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import app


def test_direct_python_command_rewrites_to_streamlit_run() -> None:
    command = app._streamlit_run_command(["--server.port", "8501"])

    assert command[:4] == [sys.executable, "-m", "streamlit", "run"]
    assert Path(command[4]).name == "app.py"
    assert command[-2:] == ["--server.port", "8501"]


def test_app_label_helpers_are_user_facing_chinese() -> None:
    assert app._risk_label("high") == "高风险"
    assert app._stance_label("misleading") == "误导/夸大"
    assert app._claim_type_label("statistic") == "数字/统计"


def test_clip_text_compacts_whitespace_and_limits_length() -> None:
    clipped = app._clip_text("  第一段\n\n第二段   第三段  ", 8)

    assert clipped == "第一段 第二段..."


def test_sidebar_drawer_uses_single_arrow_controls() -> None:
    source = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")

    assert '"vl-close-sidebar"' in source
    assert '"vl-open-sidebar"' in source
    assert '"‹"' in source
    assert '"›"' in source
    assert "sessionStorage" in source
    assert "localStorage.removeItem" in source
    assert "margin-left: -300px" not in source
    assert "button[kind=\"header\"]" in source
    assert 'div[data-testid="stSidebarHeader"]' in source
    assert "display: none !important;" in source
    assert "use_container_width" not in source
