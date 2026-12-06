"""
Hydronium v1.0 - Automated Unit & End-to-End Test Suite
Run with: python -m unittest discover -s tests -v  (or pytest -v)
Validates:
- Exact mass balance closure (< 1e-6)
- Davies activity coefficient scaling & safe recovery curtailment
- Boron dynamic pH/temperature equilibrium (pKa(T))
- Complete SEC breakdown (Well + Pretreat + RO w/ & w/o ERD + Aux)
- Economics BOM, AACE Class 4 CAPEX, OPEX & LCOW
- ETL normalization (ug/L -> mg/L, Si -> SiO2, NO3-N -> NO3, <LD) & PSAD56 <-> WGS84 rescue
- Auditable Excel & White-Label PDF generation (ES & EN)
- End-to-end validation on Caplina datasets (2020, 2022, 2024) when present
"""
from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from hydronium_engine import (
    DesignConfig,
    WaterSample,
    compute_boron_rejection_and_permeate,
    compute_ion_balance,
    compute_scaling_at_recovery,
    estimate_plant_economics,
    export_batch_to_excel,
    export_design_to_excel,
    generate_whitelabel_pdf,
    get_membrane_by_id,
    ingest_lab_dataframe,
    load_cost_factors,
    load_membranes,
    load_norms,
    rescue_piezometry_datum,
    simulate_ro_plant,
)


class TestHydroniumEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.membranes = load_membranes()
        cls.norms = load_norms()
        cls.cost_factors = load_cost_factors()
        cls.bw30_400 = get_membrane_by_id("BW30-400", cls.membranes)

    def test_01_catalogs_loaded(self):
        self.assertEqual(len(self.membranes), 10)
        self.assertEqual(len(self.norms), 5)
        self.assertEqual(len(self.cost_factors["currencies"]), 6)

    def test_02_mass_balance_closure_and_quick_mode(self):
        w = WaterSample.from_quick_mode("Q-01", tds_mgL=1800.0, pH=7.5, temp_c=22.0, prof_m=50.0)
        ib = compute_ion_balance(w)
        self.assertLessEqual(abs(ib.cbe_pct), 5.0)
        cfg = DesignConfig(target_permeate_m3h=12.5, profile="standard", evaluate_seasonal=True)
        res = simulate_ro_plant(w, self.bw30_400, cfg, self.norms)
        self.assertLess(res.mass_balance_err, 1e-6)
        self.assertAlmostEqual(res.q_feed_m3h, res.q_permeate_m3h + res.q_concentrate_m3h, places=2)
        self.assertIsNotNone(res.seasonal_summary)
        self.assertGreater(res.seasonal_summary["p_feed_winter_bar"], res.seasonal_summary["p_feed_summer_bar"])
        self.assertGreaterEqual(res.seasonal_summary["tds_perm_summer_mgL"], res.seasonal_summary["tds_perm_winter_mgL"])

    def test_03_davies_scaling_and_recovery_curtailment(self):
        w_hard = WaterSample(
            well_id="SCALE-01", pH=7.8, Temp_C=20.0, TDS=2800.0,
            Ca=380.0, Mg=90.0, Na=420.0, Cl=550.0, SO4=1150.0, HCO3=210.0, SiO2=78.0, Sr=3.5, Ba=0.08
        )
        sc_high = compute_scaling_at_recovery(w_hard, 0.80, use_antiscalant=True)
        self.assertFalse(sc_high.within_limits)
        cfg = DesignConfig(target_permeate_m3h=10.0, profile="standard", use_antiscalant=True)
        res = simulate_ro_plant(w_hard, self.bw30_400, cfg, self.norms)
        self.assertLess(res.recovery_Y, 0.78)
        self.assertTrue(res.scaling.within_limits)

    def test_04_boron_ph_temperature_equilibrium(self):
        b_neutral = compute_boron_rejection_and_permeate(3.0, pH=7.2, temp_c=25.0, neutral_rejection_pct=52.0)
        b_alkaline = compute_boron_rejection_and_permeate(3.0, pH=10.2, temp_c=25.0, neutral_rejection_pct=52.0)
        b_hot = compute_boron_rejection_and_permeate(3.0, pH=7.2, temp_c=32.0, neutral_rejection_pct=52.0)
        self.assertGreater(b_alkaline["boron_rejection_pct"], b_neutral["boron_rejection_pct"] + 30.0)
        self.assertLess(b_alkaline["boron_permeate_mgL"], 0.30)
        self.assertGreater(b_hot["boron_permeate_mgL"], b_neutral["boron_permeate_mgL"])
        self.assertLess(b_hot["pKa_B"], b_neutral["pKa_B"])

    def test_05_sec_complete_and_erd_savings(self):
        w_brack = WaterSample(
            well_id="BRACK-ERD", pH=7.5, Temp_C=22.0, TDS=4200.0,
            Ca=310.0, Mg=120.0, Na=980.0, Cl=1650.0, SO4=850.0, HCO3=180.0, SiO2=45.0, Prof_m=70.0, Drawdown_m=15.0
        )
        cfg = DesignConfig(target_permeate_m3h=20.0, evaluate_erd=True)
        res = simulate_ro_plant(w_brack, self.bw30_400, cfg, self.norms)
        self.assertTrue(res.erd_active)
        self.assertGreater(res.sec_pozo_kwh_m3, 0.25)
        self.assertGreater(res.sec_erd_saved_kwh_m3, 0.05)
        self.assertLess(res.sec_total_con_erd_kwh_m3, res.sec_total_sin_erd_kwh_m3)
        expected_tot = round(res.sec_pozo_kwh_m3 + res.sec_pretrat_kwh_m3 + res.sec_ro_con_erd_kwh_m3 + res.sec_aux_kwh_m3, 3)
        self.assertAlmostEqual(res.sec_total_con_erd_kwh_m3, expected_tot, places=2)

    def test_06_economics_bom_and_conditional_modules(self):
        w_complex = WaterSample(
            well_id="COMPLEX-01", pH=4.3, Temp_C=24.0, TDS=4800.0,
            Ca=320.0, Mg=110.0, Na=1120.0, Cl=1850.0, SO4=980.0, HCO3=40.0,
            SiO2=45.0, B=4.5, As=0.05, Fe=0.40, Cl2=0.30, Prof_m=60.0
        )
        cfg = DesignConfig(target_permeate_m3h=15.0, norm_key="AGRO_EXPORT_SENSIBLE", evaluate_erd=True)
        res = simulate_ro_plant(w_complex, self.bw30_400, cfg, self.norms)
        econ = estimate_plant_economics(res, self.cost_factors, material_key="Duplex_2205", profile="conservative")
        codes = {b.code for b in econ.bom_items}
        for req_code in ["EQ-01", "EQ-03", "EQ-04", "EQ-05", "EQ-06", "EQ-09", "EQ-11", "EQ-12", "EQ-13", "EQ-14", "EQ-15"]:
            self.assertIn(req_code, codes)
        self.assertGreater(econ.suggested_sell_price_usd, econ.capex_total_usd)
        self.assertGreater(econ.lcow_usd_m3, econ.opex_total_usd_m3)

    def test_07_etl_conversions_and_psad56_rescue_demo(self):
        raw = pd.DataFrame([
            {"Analyte Symbol": "Unit Symbol", "Unnamed: 1": "ESTE", "Unnamed: 2": "NORTE", "Unnamed: 3": "IRHS", "B": "ug/L", "Si": "ug/L", "As": "ug/L", "NO3 (as N)": "mg/L", "Ca": "mg/L", "Mg": "mg/L", "Na": "mg/L", "Cl": "mg/L", "SO4": "mg/L", "HCO3": "mg/L"},
            {"Analyte Symbol": "T-01", "Unnamed: 1": 343047, "Unnamed: 2": 7986588, "Unnamed: 3": "101", "B": 1500, "Si": 20000, "As": "<10", "NO3 (as N)": 5.0, "Ca": 100, "Mg": 30, "Na": 200, "Cl": 300, "SO4": 200, "HCO3": 150},
        ])
        clean, audit = ingest_lab_dataframe(raw, "UnitTest")
        self.assertAlmostEqual(clean.loc[0, "B"], 1.5, places=3)
        self.assertAlmostEqual(clean.loc[0, "SiO2"], 20.0 * 2.1394, places=1)
        self.assertAlmostEqual(clean.loc[0, "As"], 0.005, places=4)
        self.assertAlmostEqual(clean.loc[0, "NO3"], 5.0 * 4.4268, places=2)
        self.assertEqual(audit["censored_ld_counts"].get("As"), 1)

        demo_lab = pd.read_excel(ROOT_DIR / "demo_data" / "demo_wells_lab.xlsx")
        demo_piezo = pd.read_excel(ROOT_DIR / "demo_data" / "demo_piezometry_psad56.xlsx")
        dl_clean, _ = ingest_lab_dataframe(demo_lab, "Demo")
        rescued, gsum = rescue_piezometry_datum(dl_clean, demo_piezo)
        self.assertEqual(gsum["matched_wells"], 6)
        self.assertEqual(gsum["pr_negative_sanitized"], 2)
        self.assertGreaterEqual(gsum["method_counts"].get("Rescate_PSAD56_a_WGS84", 0), 4)
        self.assertTrue((rescued["PR_Clean_m"] >= 0.0).all())

    def test_08_reporting_excel_and_pdf_bilingual(self):
        w = WaterSample(well_id="REP-01", TDS=2100.0, B=1.8, SiO2=48.0, Prof_m=55.0)
        for lang, unit_sys, curr in [("es", "metric", "PEN"), ("en", "imperial", "USD")]:
            cfg = DesignConfig(target_permeate_m3h=12.0, evaluate_seasonal=True, lang=lang)
            res = simulate_ro_plant(w, self.bw30_400, cfg, self.norms)
            econ = estimate_plant_economics(res, self.cost_factors, lang=lang)
            xlsx_bytes = export_design_to_excel(res, econ, self.cost_factors, currency_code=curr, unit_system=unit_sys, lang=lang)
            self.assertGreater(len(xlsx_bytes), 5000)
            wb = load_workbook(io.BytesIO(xlsx_bytes))
            self.assertEqual(len(wb.sheetnames), 4)

            pdf_bytes = generate_whitelabel_pdf(res, econ, self.cost_factors, currency_code=curr, unit_system=unit_sys, lang=lang, company_name="Hydronium WhiteLabel")
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))
            self.assertGreater(len(pdf_bytes), 3000)

        b_df = pd.DataFrame([{"Well_ID": "REP-01", "Status": "GREEN", "TDS_mgL": 2100.0, "SEC_Total_kWh_m3": 1.1}])
        b_xlsx = export_batch_to_excel(
            b_df,
            geo_summary={"status": "ok", "matched_wells": 1, "total_wells": 1, "match_rate_pct": 100.0, "depth_coverage_count": 1, "depth_coverage_pct": 100.0, "method_counts": {"Espacial_Directo": 1}, "pr_negative_sanitized": 0},
        )
        wb_b = load_workbook(io.BytesIO(b_xlsx))
        self.assertEqual(len(wb_b.sheetnames), 2)

    def test_09_caplina_real_datasets_if_present(self):
        """End-to-end verification on real Caplina 2020, 2022 and 2024 files when available."""
        search_roots = [ROOT_DIR.parent, ROOT_DIR]

        def _find(name):
            for r in search_roots:
                p = r / name
                if p.exists():
                    return p
            return None

        p2020 = _find("2020data.xlsx")
        p2022 = _find("data2022 (2).xlsx")
        ppiezo = _find("1_Isoprofundidades_actualizado_MATL.xlsx")
        ppanel = _find("Panel_Caplina_Limpio_2010_2024.xlsx")

        if p2020 and ppiezo:
            df20, a20 = ingest_lab_dataframe(pd.read_excel(p2020), "Caplina_2020")
            df20_g, g20 = rescue_piezometry_datum(df20, pd.read_excel(ppiezo))
            self.assertEqual(a20["rows_loaded"], 53)
            self.assertGreater(g20["matched_wells"], 20)
            self.assertGreaterEqual(g20["method_counts"].get("Rescate_PSAD56_a_WGS84", 0), 15)
            for _, row in df20_g.iterrows():
                ws = WaterSample(
                    well_id=str(row["Well_ID"]),
                    pH=7.5 if pd.isna(row.get("pH")) else float(row["pH"]),
                    TDS=1500.0 if pd.isna(row.get("TDS")) else float(row["TDS"]),
                    Ca=100.0 if pd.isna(row.get("Ca")) else float(row["Ca"]),
                    Mg=40.0 if pd.isna(row.get("Mg")) else float(row["Mg"]),
                    Na=250.0 if pd.isna(row.get("Na")) else float(row["Na"]),
                    Cl=350.0 if pd.isna(row.get("Cl")) else float(row["Cl"]),
                    SO4=250.0 if pd.isna(row.get("SO4")) else float(row["SO4"]),
                    HCO3=150.0 if pd.isna(row.get("HCO3")) else float(row["HCO3"]),
                    B=0.5 if pd.isna(row.get("B")) else float(row["B"]),
                    As=0.005 if pd.isna(row.get("As")) else float(row["As"]),
                    Fe=0.02 if pd.isna(row.get("Fe")) else float(row["Fe"]),
                    Prof_m=45.0 if pd.isna(row.get("Prof_m")) else float(row["Prof_m"]),
                    missing_params=a20["missing_critical_params"],
                )
                r = simulate_ro_plant(ws, self.bw30_400, DesignConfig(target_permeate_m3h=10.0), self.norms)
                self.assertLess(r.mass_balance_err, 1e-6)

        if p2022 and ppiezo:
            df22, a22 = ingest_lab_dataframe(pd.read_excel(p2022), "Caplina_2022")
            df22_g, g22 = rescue_piezometry_datum(df22, pd.read_excel(ppiezo))
            self.assertEqual(a22["rows_loaded"], 43)
            self.assertIn("Si -> SiO2 (* 2.1394)", a22["conversions_applied"])
            self.assertGreater(g22["matched_wells"], 15)
            for _, row in df22_g.iterrows():
                ws = WaterSample(
                    well_id=str(row["Well_ID"]),
                    pH=7.5 if pd.isna(row.get("pH")) else float(row["pH"]),
                    Temp_C=23.0 if pd.isna(row.get("Temp_C")) else float(row["Temp_C"]),
                    TDS=1500.0 if pd.isna(row.get("TDS")) else float(row["TDS"]),
                    Ca=100.0 if pd.isna(row.get("Ca")) else float(row["Ca"]),
                    Mg=40.0 if pd.isna(row.get("Mg")) else float(row["Mg"]),
                    Na=250.0 if pd.isna(row.get("Na")) else float(row["Na"]),
                    Cl=350.0 if pd.isna(row.get("Cl")) else float(row["Cl"]),
                    SO4=250.0 if pd.isna(row.get("SO4")) else float(row["SO4"]),
                    HCO3=150.0 if pd.isna(row.get("HCO3")) else float(row["HCO3"]),
                    SiO2=35.0 if pd.isna(row.get("SiO2")) else float(row["SiO2"]),
                    Ba=0.03 if pd.isna(row.get("Ba")) else float(row["Ba"]),
                    Sr=1.0 if pd.isna(row.get("Sr")) else float(row["Sr"]),
                    B=0.5 if pd.isna(row.get("B")) else float(row["B"]),
                    As=0.005 if pd.isna(row.get("As")) else float(row["As"]),
                    Prof_m=45.0 if pd.isna(row.get("Prof_m")) else float(row["Prof_m"]),
                    missing_params=a22["missing_critical_params"],
                )
                r = simulate_ro_plant(ws, self.bw30_400, DesignConfig(target_permeate_m3h=10.0), self.norms)
                self.assertLess(r.mass_balance_err, 1e-6)

        if ppanel:
            dfp = pd.read_excel(ppanel)
            df24 = dfp[dfp["Anio"] == 2024].dropna(subset=["STD_final_mgL"]).drop_duplicates(subset=["Well_ID"])
            self.assertGreater(len(df24), 50)
            for _, row in df24.iterrows():
                ws = WaterSample.from_quick_mode(
                    well_id=str(row["Well_ID"]),
                    tds_mgL=float(row["STD_final_mgL"]),
                    pH=7.5 if pd.isna(row.get("pH")) else float(row["pH"]),
                    temp_c=22.0 if pd.isna(row.get("Temp_C")) else float(row["Temp_C"]),
                    prof_m=45.0 if pd.isna(row.get("Prof_m")) else float(row["Prof_m"]),
                )
                r = simulate_ro_plant(ws, self.bw30_400, DesignConfig(target_permeate_m3h=10.0), self.norms)
                e = estimate_plant_economics(r, self.cost_factors)
                self.assertLess(r.mass_balance_err, 1e-6)
                self.assertGreater(e.capex_total_usd, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
