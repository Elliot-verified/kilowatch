from pathlib import Path

import pytest

pytest.importorskip("streamlit", minversion="1.66")  # the Streamlit interface is optional
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_app_shows_example_comparison():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("You paid" in s.value and "33.61" in s.value for s in at.subheader)


def test_app_gas_bill_in_brooklyn():
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.selectbox(key="borough").set_value("brooklyn")
    at.selectbox(key="htype").set_value("sfa").run()
    at.segmented_control(key="kind").set_value("gas").run()
    at.number_input(key="amount_gas").set_value(310.0)
    at.number_input(key="usage_gas").set_value(140.0).run()
    assert not at.exception
    assert at.selectbox(key="gas_co_brooklyn").value == "ngrid"
    assert any("65.30" in s.value for s in at.subheader)


def test_app_explains_bad_input():
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.number_input(key="amount_electric").set_value(0.0).run()
    assert any("bill total" in i.value for i in at.info)
