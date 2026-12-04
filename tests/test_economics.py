import numpy as np
import pandas as pd
import pytest

from src.credit.economics import decision_table, optimal_threshold, sensitivity_grid


# ---------- optimal_threshold ----------

@pytest.mark.parametrize(
    "margin, lgd, expected",
    [
        (0.05, 0.75, 0.0625),          # 0.05 / 0.80
        (0.05, 0.60, 0.05 / 0.65),
        (0.10, 0.90, 0.10),            # 0.10 / 1.00
        (0.08, 0.75, 0.08 / 0.83),
    ],
    ids=["basis", "lgd-rendah", "lgd-maksimum", "margin-tinggi"],
)
def test_optimal_threshold_values(margin, lgd, expected):
    assert optimal_threshold(margin, lgd) == pytest.approx(expected)


def test_threshold_naik_saat_margin_naik():
    """Margin lebih besar -> penolakan salah lebih mahal -> ambang lebih longgar."""
    assert optimal_threshold(0.08, 0.75) > optimal_threshold(0.05, 0.75)


def test_threshold_turun_saat_lgd_naik():
    """LGD lebih besar -> penerimaan salah lebih mahal -> ambang lebih ketat."""
    assert optimal_threshold(0.05, 0.90) < optimal_threshold(0.05, 0.60)


def test_elastisitas_simetris():
    """Kesalahan relatif yang sama di m dan L menggeser ambang sebesar yang sama.

    Elastisitas PD* terhadap m adalah +L/(m+L); terhadap L adalah -L/(m+L).
    Besarnya identik, jadi tidak ada satu asumsi yang lebih menentukan.
    """
    m, lgd, h = 0.05, 0.75, 1e-6
    base = optimal_threshold(m, lgd)
    el_m = (optimal_threshold(m + h, lgd) - base) / h * m / base
    el_l = (optimal_threshold(m, lgd + h) - base) / h * lgd / base
    assert el_m == pytest.approx(-el_l, rel=1e-4)
    assert el_m == pytest.approx(lgd / (m + lgd), rel=1e-4)


@pytest.mark.parametrize(
    "margin, lgd",
    [(0.0, 0.75), (-0.05, 0.75), (0.05, 0.0), (0.05, -0.1), (0.05, 1.5)],
    ids=["margin-nol", "margin-negatif", "lgd-nol", "lgd-negatif", "lgd-lebih-dari-satu"],
)
def test_optimal_threshold_menolak_masukan_tak_sah(margin, lgd):
    with pytest.raises(ValueError):
        optimal_threshold(margin, lgd)


# ---------- decision_table ----------

@pytest.fixture
def toy():
    """Empat pemohon, eksposur seragam 100, supaya bisa dihitung tangan."""
    return {
        "y_true": np.array([0, 0, 1, 1]),
        "y_prob": np.array([0.01, 0.10, 0.20, 0.50]),
        "exposure": np.array([100.0, 100.0, 100.0, 100.0]),
        "margin": 0.05,
        "lgd": 0.75,
    }


def test_decision_table_ambang_longgar(toy):
    """t=0.15 menyetujui dua pemohon pertama; keduanya lancar.

    margin_earned  = 0.05 * 200 = 10
    realised_loss  = 0.75 * 0   = 0
    expected_loss  = 0.75 * (100*0.01 + 100*0.10) = 0.75 * 11 = 8.25
    """
    out = decision_table(thresholds=[0.15], **toy)
    row = out.loc[0.15]
    assert row["n_approved"] == 2
    assert row["approval_rate"] == pytest.approx(0.50)
    assert row["bad_rate"] == pytest.approx(0.0)
    assert row["exposure_total"] == pytest.approx(200.0)
    assert row["margin_earned"] == pytest.approx(10.0)
    assert row["realised_loss"] == pytest.approx(0.0)
    assert row["expected_loss"] == pytest.approx(8.25)
    assert row["net"] == pytest.approx(10.0)


def test_decision_table_ambang_terlalu_longgar(toy):
    """t=0.30 menyetujui tiga; yang ketiga gagal bayar.

    margin_earned  = 0.05 * 200 = 10
    realised_loss  = 0.75 * 100 = 75
    expected_loss  = 0.75 * (1 + 10 + 20) = 23.25
    net            = 10 - 75 = -65
    """
    out = decision_table(thresholds=[0.30], **toy)
    row = out.loc[0.30]
    assert row["n_approved"] == 3
    assert row["approval_rate"] == pytest.approx(0.75)
    assert row["bad_rate"] == pytest.approx(1 / 3)
    assert row["margin_earned"] == pytest.approx(10.0)
    assert row["realised_loss"] == pytest.approx(75.0)
    assert row["expected_loss"] == pytest.approx(23.25)
    assert row["net"] == pytest.approx(-65.0)


def test_decision_table_setujui_semua(toy):
    out = decision_table(thresholds=[1.0], **toy)
    row = out.loc[1.0]
    assert row["approval_rate"] == pytest.approx(1.0)
    assert row["bad_rate"] == pytest.approx(0.5)
    assert row["net"] == pytest.approx(10.0 - 150.0)


def test_decision_table_tak_ada_yang_disetujui(toy):
    """Ambang di bawah PD terendah: bad_rate tidak terdefinisi, bukan nol."""
    out = decision_table(thresholds=[0.005], **toy)
    row = out.loc[0.005]
    assert row["n_approved"] == 0
    assert row["approval_rate"] == pytest.approx(0.0)
    assert np.isnan(row["bad_rate"])
    assert row["net"] == pytest.approx(0.0)


def test_decision_table_eksposur_tak_seragam():
    """Pinjaman besar yang gagal bayar harus mendominasi kerugian.

    y_prob = [0.10, 0.20]; t = 0.25 menyetujui keduanya.
    Pemohon lancar eksposur 100, pemohon gagal bayar eksposur 1000.
    margin_earned = 0.05 * 100  = 5
    realised_loss = 0.75 * 1000 = 750
    """
    out = decision_table(
        y_true=np.array([0, 1]),
        y_prob=np.array([0.10, 0.20]),
        exposure=np.array([100.0, 1000.0]),
        thresholds=[0.25],
        margin=0.05,
        lgd=0.75,
    )
    row = out.loc[0.25]
    assert row["margin_earned"] == pytest.approx(5.0)
    assert row["realised_loss"] == pytest.approx(750.0)
    assert row["net"] == pytest.approx(-745.0)


def test_decision_table_monoton(toy):
    """Ambang lebih longgar tidak boleh menurunkan tingkat persetujuan."""
    out = decision_table(thresholds=[0.05, 0.15, 0.30, 1.0], **toy)
    assert out["approval_rate"].is_monotonic_increasing
    assert out["n_approved"].is_monotonic_increasing


def test_decision_table_banyak_ambang_berindeks_threshold(toy):
    out = decision_table(thresholds=[0.15, 0.30], **toy)
    assert out.index.name == "threshold"
    assert list(out.index) == [0.15, 0.30]


def test_decision_table_menolak_panjang_tak_sama():
    with pytest.raises(ValueError):
        decision_table(
            y_true=np.array([0, 1]),
            y_prob=np.array([0.1, 0.2, 0.3]),
            exposure=np.array([100.0, 100.0]),
            thresholds=[0.25],
            margin=0.05,
            lgd=0.75,
        )


# ---------- sensitivity_grid ----------

def test_sensitivity_grid_bentuknya(toy):
    out = sensitivity_grid(
        y_true=toy["y_true"],
        y_prob=toy["y_prob"],
        exposure=toy["exposure"],
        margins=[0.03, 0.05, 0.08],
        lgds=[0.60, 0.75, 0.90],
    )
    assert len(out) == 9
    for col in ["margin", "lgd", "pd_star", "approval_rate", "bad_rate", "net"]:
        assert col in out.columns


def test_sensitivity_grid_pd_star_cocok_dengan_rumusnya(toy):
    out = sensitivity_grid(
        y_true=toy["y_true"],
        y_prob=toy["y_prob"],
        exposure=toy["exposure"],
        margins=[0.05],
        lgds=[0.75],
    )
    assert out.iloc[0]["pd_star"] == pytest.approx(0.0625)
    # PD* 0.0625 hanya menyetujui pemohon pertama (0.01), bukan yang 0.10.
    assert out.iloc[0]["approval_rate"] == pytest.approx(0.25)



def test_decision_table_menolak_nan_di_y_prob(toy):
    """PD yang hilang akan diam-diam dihitung sebagai penolakan, jadi harus ditolak."""
    rusak = {**toy, "y_prob": np.array([0.01, np.nan, 0.20, 0.50])}
    with pytest.raises(ValueError, match="y_prob"):
        decision_table(thresholds=[0.30], **rusak)


def test_decision_table_menolak_nan_di_exposure(toy):
    """EAD yang hilang membuat seluruh kolom uang jadi NaN tanpa peringatan."""
    rusak = {**toy, "exposure": np.array([100.0, np.nan, 100.0, 100.0])}
    with pytest.raises(ValueError, match="exposure"):
        decision_table(thresholds=[0.30], **rusak)