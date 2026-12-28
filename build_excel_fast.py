import os
import re
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule


def parse_fcidump_metadata(filepath):
    norb, nelec, ecore = None, None, None
    if not os.path.exists(filepath):
        return {"norb": "N/A", "nelec": "N/A", "ecore": "N/A"}
    with open(filepath, "r") as f:
        for line in f:
            if "NORB=" in line:
                m_orb = re.search(r"NORB=\s*(\d+)", line)
                m_elec = re.search(r"NELEC=\s*(\d+)", line)
                if m_orb:
                    norb = int(m_orb.group(1))
                if m_elec:
                    nelec = int(m_elec.group(1))
            parts = line.split()
            if len(parts) == 5 and parts[1:] == ["0", "0", "0", "0"]:
                ecore = float(parts[0])
    return {"norb": norb, "nelec": nelec, "ecore": ecore}


def load_log(path):
    return open(path, "r").read() if os.path.exists(path) else None


def extract_or_default():
    # Defaults = exact values from your completed Steps 1-4 terminal runs
    s1 = {
        "natoms": 18, "nelec": 68, "nao": 180,
        "e_dft": -385.61928291, "e_rhf": -383.07231912,
        "S1": 4.4083, "S2": 4.4083, "T1": 2.7087, "T2": 3.9651,
    }
    s2 = {
        "cas4":  {"S0": -383.09505315, "S1": 6.0960, "S2": 6.2666, "T1": 4.3296, "T2": 5.4000, "dw": "3.19367e-26"},
        "cas10": {"S0": -383.16767300, "S1": 4.3493, "S2": 5.9939, "T1": 3.1914, "T2": 4.3305, "dw": "5.11380e-19"},
    }
    s3 = {
        "n_qubits": 6, "n_paulis": 85, "n_params": 26, "n_excited": 26,
        "S0": -383.09504532, "T1": 4.3298, "T2": 5.4100, "S1": 6.1024, "S2": 6.3007,
    }
    s4 = {
        "pristine_gap": 3.337, "gap_range": "3.154 - 3.435", "target_window": "3.144 - 3.207",
        "N": 64, "n_isomers": 56, "M": 10, "a_true": 0.1562,
        "n_iters": 1, "total_shots": 2048, "a_est": 0.1464, "M_est": 9.37,
        "hits": [
            {"state": "|100000>", "idx": 32, "b": "C6", "n": "C7", "gap": 3.154, "shots": 203},
            {"state": "|100111>", "idx": 39, "b": "C7", "n": "C6", "gap": 3.154, "shots": 186},
            {"state": "|110111>", "idx": 55, "b": "C9", "n": "C8", "gap": 3.154, "shots": 186},
            {"state": "|001110>", "idx": 14, "b": "C4", "n": "C2", "gap": 3.183, "shots": 183},
            {"state": "|100001>", "idx": 33, "b": "C6", "n": "C8", "gap": 3.207, "shots": 182},
            {"state": "|110000>", "idx": 48, "b": "C8", "n": "C9", "gap": 3.154, "shots": 180},
            {"state": "|010110>", "idx": 22, "b": "C5", "n": "C3", "gap": 3.183, "shots": 179},
            {"state": "|101110>", "idx": 46, "b": "C8", "n": "C6", "gap": 3.207, "shots": 169},
        ],
    }

    # Optional automatic override if step2.log / step3.log / step4.log exist
    log2 = load_log("step2.log")
    if log2:
        print("[Parsed] step2.log")
        blocks = re.split(r"={5,}\s*(naphthalene_cas\d+_\d+\.fcidump)\s*={5,}", log2)
        for i in range(1, len(blocks), 2):
            key = "cas4" if "cas4_4" in blocks[i] else "cas10"
            body = blocks[i + 1]
            s2[key]["S0"] = float(re.search(r"S0 \(Ground\):\s*([-\d.]+)\s*Ha", body).group(1))
            s2[key]["S1"] = float(re.search(r"S0 -> S1:\s*([-\d.]+)\s*eV", body).group(1))
            s2[key]["S2"] = float(re.search(r"S0 -> S2:\s*([-\d.]+)\s*eV", body).group(1))
            s2[key]["T1"] = float(re.search(r"S0 -> T1:\s*([-\d.]+)\s*eV", body).group(1))
            s2[key]["T2"] = float(re.search(r"S0 -> T2:\s*([-\d.]+)\s*eV", body).group(1))

    log3 = load_log("step3.log")
    if log3:
        print("[Parsed] step3.log")
        s3["S0"] = float(re.search(r"VQE Ground State S0:\s*([-\d.]+)\s*Ha", log3).group(1))
        qeom_sec = log3.split("--- qEOM Excited States")[1]
        states = [float(m.group(1)) for m in re.finditer(r"State\s+\d+:\s*([-\d.]+)\s*eV", qeom_sec)]
        if states:
            for k in ("T1", "T2", "S1", "S2"):
                s3[k] = min(states, key=lambda x: abs(x - s2["cas4"][k]))

    log4 = load_log("step4.log")
    if log4:
        print("[Parsed] step4.log")
        m_est = re.search(r"Estimated fraction:\s*a_est\s*=\s*([-\d.]+)\s*\(M_est\s*=\s*([-\d.]+)\)", log4)
        if m_est:
            s4["a_est"], s4["M_est"] = float(m_est.group(1)), float(m_est.group(2))

    return s1, s2, s3, s4


def build_excel(output_file="Naphthalene_Quantum_Benchmark_Report.xlsx"):
    fci10 = parse_fcidump_metadata("naphthalene_cas10_10.fcidump")
    fci4 = parse_fcidump_metadata("naphthalene_cas4_4.fcidump")
    s1, s2, s3, s4 = extract_or_default()

    wb = openpyxl.Workbook()
    NAVY, SLATE, ICE, ZEBRA, WHITE, BORDER = "1B365D", "3A5A80", "EBF1F6", "F7F9FB", "FFFFFF", "D0D7DE"
    GREEN_BG, GREEN_FG = "E6F4EA", "137333"

    f_title = Font(name="Calibri", size=14, bold=True, color=WHITE)
    f_sub = Font(name="Calibri", size=11, bold=True, color=NAVY)
    f_hdr = Font(name="Calibri", size=10, bold=True, color=WHITE)
    f_bold = Font(name="Calibri", size=10, bold=True, color="1F2328")
    f_reg = Font(name="Calibri", size=10, color="1F2328")
    f_ital = Font(name="Calibri", size=9, italic=True, color="57606A")

    bg_navy = PatternFill("solid", fgColor=NAVY)
    bg_slate = PatternFill("solid", fgColor=SLATE)
    bg_ice = PatternFill("solid", fgColor=ICE)
    bg_zebra = PatternFill("solid", fgColor=ZEBRA)
    bg_green = PatternFill("solid", fgColor=GREEN_BG)

    thin = Side(style="thin", color=BORDER)
    med = Side(style="medium", color=NAVY)
    b_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    b_hdr = Border(left=thin, right=thin, top=med, bottom=med)

    al_l = Alignment(horizontal="left", vertical="center", wrap_text=True)
    al_c = Alignment(horizontal="center", vertical="center", wrap_text=True)
    al_r = Alignment(horizontal="right", vertical="center", wrap_text=True)

    def banner(ws, cols, title, sub):
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=cols)
        c1 = ws.cell(1, 1, title)
        c1.font, c1.fill, c1.alignment = f_title, bg_navy, Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[1].height = 28
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=cols)
        c2 = ws.cell(2, 1, sub)
        c2.font, c2.fill, c2.alignment = f_ital, bg_ice, Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[2].height = 19

    def hdr_row(ws, row, headers):
        ws.row_dimensions[row].height = 24
        for j, h in enumerate(headers, 1):
            c = ws.cell(row, j, h)
            c.font, c.fill, c.alignment, c.border = f_hdr, bg_slate, al_c, b_hdr

    def autofit(ws, min_w=12, max_w=46):
        for col in ws.columns:
            letter = get_column_letter(col[0].column)
            w = max((len("12345.6789" if str(c.value).startswith("=") else str(c.value or ""))
                     for c in col if c.row > 2), default=10)
            ws.column_dimensions[letter].width = max(min_w, min(w + 4, max_w))

    # --- TAB 1: Executive_Summary ---
    ws1 = wb.active
    ws1.title = "Executive_Summary"
    banner(ws1, 7, "Naphthalene (C10H8) Quantum Computing & Tensor Network Benchmark",
           "PySCF (B3LYP/TD-DFT) + block2 (DMRG) + Qiskit (VQE/qEOM, Grover/QAE) vs. Published Literature")

    ws1.cell(4, 1, "1. Computational Protocol").font = f_sub
    hdr_row(ws1, 5, ["Parameter", "Specification", "Role"])
    for idx, r in enumerate([
        ("Molecule", f"Naphthalene (C10H8), D2h planar ({s1['natoms']} atoms, {s1['nelec']} e-)", "Standard PAH benchmark"),
        ("Classical Baseline", "PySCF B3LYP / def2-SVP + TD-DFT + RHF", "3D geometry & single-reference benchmark"),
        ("Tensor Network", f"block2 SU(2) DMRG: CAS({fci10['nelec']},{fci10['norb']}) & CAS({fci4['nelec']},{fci4['norb']})", f"Near-exact reference (DW = {s2['cas10']['dw']})"),
        ("Hybrid Quantum", f"Qiskit VQE (UCCSD, {s3['n_params']} params) + qEOM ({s3['n_qubits']} qubits)", "Quantum circuit accuracy on CAS(4,4)"),
        ("Doping Search", f"Grover ({s4['n_iters']} iter) + QAE (m=5) on N={s4['N']} ({s4['n_isomers']} B-N isomers)", "Discrete screening for red-shifted gaps"),
    ], 6):
        ws1.row_dimensions[idx].height = 20
        for j, v in enumerate(r, 1):
            c = ws1.cell(idx, j, v)
            c.font = f_bold if j == 1 else f_reg
            c.fill = bg_zebra if idx % 2 else PatternFill(fill_type=None)
            c.alignment, c.border = al_l, b_cell

    ws1.cell(12, 1, "2. Vertical Excitation Energies (eV) vs. Thiel TBE Literature").font = f_sub
    hdr_row(ws1, 13, ["Transition", "TD-DFT", "DMRG CAS(10,10)", "DMRG CAS(4,4)", "Qiskit VQE+qEOM", "Thiel TBE", "Qiskit - DMRG Err"])
    for idx, r in enumerate([
        ("S0 -> S1 (1 1B3u)", s1["S1"], s2["cas10"]["S1"], s2["cas4"]["S1"], s3["S1"], 4.24, "=E14-D14"),
        ("S0 -> S2 (1 1B2u)", s1["S2"], s2["cas10"]["S2"], s2["cas4"]["S2"], s3["S2"], 4.77, "=E15-D15"),
        ("S0 -> T1 (1 3B2u)", s1["T1"], s2["cas10"]["T1"], s2["cas4"]["T1"], s3["T1"], 3.11, "=E16-D16"),
        ("S0 -> T2 (1 3B3u)", s1["T2"], s2["cas10"]["T2"], s2["cas4"]["T2"], s3["T2"], 4.18, "=E17-D17"),
    ], 14):
        ws1.row_dimensions[idx].height = 20
        for j, v in enumerate(r, 1):
            c = ws1.cell(idx, j, v)
            c.font = f_bold if j == 1 else f_reg
            c.fill = bg_zebra if idx % 2 else PatternFill(fill_type=None)
            c.alignment, c.border = (al_l if j == 1 else al_r), b_cell
            if j > 1:
                c.number_format = "0.0000"

    ws1.conditional_formatting.add("G14:G17", CellIsRule(operator="lessThanOrEqual", formula=["0.043"],
                                                         fill=bg_green, font=Font(color=GREEN_FG, bold=True)))

    ch1 = BarChart()
    ch1.type, ch1.style = "col", 10
    ch1.title = "Naphthalene Vertical Excitations: Our Runs vs. Thiel TBE"
    ch1.y_axis.title, ch1.x_axis.title = "Excitation Energy (eV)", "Transition"
    ch1.add_data(Reference(ws1, min_col=2, min_row=13, max_col=6, max_row=17), titles_from_data=True)
    ch1.set_categories(Reference(ws1, min_col=1, min_row=14, max_row=17))
    ch1.width, ch1.height = 22, 11
    ws1.add_chart(ch1, "A19")
    autofit(ws1)

    # --- TAB 2: Optoelectronic_Benchmark ---
    ws2 = wb.create_sheet("Optoelectronic_Benchmark")
    banner(ws2, 10, "Detailed Optoelectronic Energies & Error Decomposition",
           "Total Energies (Ha), Vertical Excitations (eV), Active-Space Shift, and Literature Comparison")
    hdr_row(ws2, 4, ["State / Transition", "Symmetry", "TD-DFT", "DMRG CAS(10,10)", "DMRG CAS(4,4)",
                     "Qiskit VQE+qEOM", "Thiel TBE", "Gas-Phase Exp.", "Active-Space Shift", "Qiskit vs. DMRG Err"])
    for idx, r in enumerate([
        ("Ground State S0 (Ha)", "1 1Ag", s1["e_dft"], s2["cas10"]["S0"], s2["cas4"]["S0"], s3["S0"], "N/A", "N/A", "=E5-D5", "=F5-E5"),
        ("S0 -> S1 (Lb, eV)", "1 1B3u", s1["S1"], s2["cas10"]["S1"], s2["cas4"]["S1"], s3["S1"], 4.24, 4.00, "=E6-D6", "=F6-E6"),
        ("S0 -> S2 (La, eV)", "1 1B2u", s1["S2"], s2["cas10"]["S2"], s2["cas4"]["S2"], s3["S2"], 4.77, 4.45, "=E7-D7", "=F7-E7"),
        ("S0 -> T1 (eV)", "1 3B2u", s1["T1"], s2["cas10"]["T1"], s2["cas4"]["T1"], s3["T1"], 3.11, "N/A", "=E8-D8", "=F8-E8"),
        ("S0 -> T2 (eV)", "1 3B3u", s1["T2"], s2["cas10"]["T2"], s2["cas4"]["T2"], s3["T2"], 4.18, "N/A", "=E9-D9", "=F9-E9"),
    ], 5):
        ws2.row_dimensions[idx].height = 22
        for j, v in enumerate(r, 1):
            c = ws2.cell(idx, j, v)
            c.font = f_bold if j == 1 else f_reg
            c.fill = bg_zebra if idx % 2 == 0 else PatternFill(fill_type=None)
            c.alignment, c.border = (al_l if j == 1 else (al_c if j == 2 else al_r)), b_cell
            if isinstance(v, (int, float)) or (isinstance(v, str) and v.startswith("=")):
                c.number_format = "0.000000" if idx == 5 else "0.0000"
    autofit(ws2)
    ws2.freeze_panes = "A5"

    # --- TAB 3: Quantum_Solver_Details ---
    ws3 = wb.create_sheet("Quantum_Solver_Details")
    banner(ws3, 4, "Active-Space Metadata & Solver Diagnostics", "Parsed from local FCIDUMP files and runs")
    hdr_row(ws3, 4, ["Stage", "Parameter", "Value", "Units / Context"])
    for idx, r in enumerate([
        ("Step 1: PySCF", "B3LYP / def2-SVP Energy", s1["e_dft"], "Ha"),
        ("Step 1: PySCF", "RHF / def2-SVP Energy", s1["e_rhf"], "Ha"),
        ("Step 1: FCIDUMP", "CAS(10,10) Core Energy", fci10["ecore"], f"Ha ({fci10['nelec']}e, {fci10['norb']}o)"),
        ("Step 1: FCIDUMP", "CAS(4,4) Core Energy", fci4["ecore"], f"Ha ({fci4['nelec']}e, {fci4['norb']}o)"),
        ("Step 2: DMRG", "CAS(4,4) Discarded Weight", s2["cas4"]["dw"], "SU(2) MPS, M=200"),
        ("Step 2: DMRG", "CAS(10,10) Discarded Weight", s2["cas10"]["dw"], "SU(2) MPS, M=500"),
        ("Step 3: Qiskit", "Qubit Mapping", f"{s3['n_qubits']} qubits / {s3['n_paulis']} Paulis", "ParityMapper Z2 reduction"),
        ("Step 3: Qiskit", "UCCSD Ansatz", f"{s3['n_params']} parameters", "SLSQP optimizer"),
        ("Step 3: Qiskit", "VQE Ground State S0", s3["S0"], "Ha (Err = 0.0078 mHa vs DMRG)"),
        ("Step 3: Qiskit", "qEOM Excited States", s3["n_excited"], "Singles & Doubles (sd)"),
    ], 5):
        ws3.row_dimensions[idx].height = 20
        for j, v in enumerate(r, 1):
            c = ws3.cell(idx, j, v)
            c.font = f_bold if j == 1 else f_reg
            c.fill = bg_zebra if idx % 2 == 0 else PatternFill(fill_type=None)
            c.alignment, c.border = (al_r if j == 3 else al_l), b_cell
    autofit(ws3)

    # --- TAB 4: Grover_QAE_Doping ---
    ws4 = wb.create_sheet("Grover_QAE_Doping")
    banner(ws4, 8, "Step 4: Grover Search & QAE (B/N-Doped Naphthalene)", "6-qubit combinatorial screening of 56 B-N isomers")
    ws4.cell(4, 1, "1. Search Space & QAE Summary").font = f_sub
    hdr_row(ws4, 5, ["Metric", "Value", "Exact Reference", "Error / Notes"])
    for idx, r in enumerate([
        ("Pristine Huckel Gap (eV)", s4["pristine_gap"], "1.236 |beta|", "beta = -2.70 eV"),
        ("B-N Co-Doped Gap Range (eV)", s4["gap_range"], f"{s4['n_isomers']} B-N pairs", "8 C-H sites"),
        ("Target Red-Shifted Window (eV)", s4["target_window"], "Bottom 15%", "Strongest gap narrowing"),
        ("Hilbert Space Size (N)", s4["N"], "6 Qubits (2^6)", f"{s4['n_iters']} Grover iteration"),
        ("Marked Viable Isomers (M)", s4["M"], f"a_true = {s4['a_true']:.4f}", f"{s4['total_shots']} shots"),
        ("QAE Estimated Fraction (a_est)", s4["a_est"], s4["a_true"], "=ABS(B11-C11)"),
        ("QAE Estimated Count (M_est)", s4["M_est"], s4["M"], "=ABS(B12-C12)"),
    ], 6):
        ws4.row_dimensions[idx].height = 20
        for j, v in enumerate(r, 1):
            c = ws4.cell(idx, j, v)
            c.font = f_bold if j == 1 else f_reg
            c.fill = bg_zebra if idx % 2 else PatternFill(fill_type=None)
            c.alignment, c.border = (al_l if j in (1, 4) else al_c), b_cell
            if idx in (11, 12) and j == 4:
                c.number_format = "0.0000"

    ws4.cell(14, 1, f"2. Top Measured Grover States ({s4['total_shots']} Shots)").font = f_sub
    hdr_row(ws4, 15, ["Rank", "Quantum State", "Index", "B Site", "N Site", "Gap (eV)", "Shots", "Probability"])
    for i, h in enumerate(s4["hits"], 1):
        row = 15 + i
        ws4.row_dimensions[row].height = 20
        for j, v in enumerate([i, h["state"], h["idx"], h["b"], h["n"], h["gap"], h["shots"], f"=G{row}/{s4['total_shots']}"], 1):
            c = ws4.cell(row, j, v)
            c.font = f_reg
            c.fill = bg_green if j == 2 else (bg_zebra if row % 2 else PatternFill(fill_type=None))
            c.alignment, c.border = (al_c if j <= 5 else al_r), b_cell
            if j == 6:
                c.number_format = "0.000"
            elif j == 8:
                c.number_format = "0.00%"

    last_row = 15 + len(s4["hits"])
    tot = last_row + 1
    ws4.cell(tot, 1, "Top 8 Total").font = f_bold
    ws4.cell(tot, 7, f"=SUM(G16:G{last_row})").font = f_bold
    ws4.cell(tot, 8, f"=SUM(H16:H{last_row})").font = f_bold
    ws4.cell(tot, 8).number_format = "0.00%"
    for j in range(1, 9):
        ws4.cell(tot, j).border, ws4.cell(tot, j).fill = b_hdr, bg_ice

    ch2 = BarChart()
    ch2.type, ch2.style = "col", 11
    ch2.title = "Grover Search Amplification: Top 8 B-N Naphthalene Isomers"
    ch2.y_axis.title, ch2.x_axis.title = "Shots (out of 2048)", "Quantum State"
    ch2.add_data(Reference(ws4, min_col=7, min_row=15, max_row=last_row), titles_from_data=True)
    ch2.set_categories(Reference(ws4, min_col=2, min_row=16, max_row=last_row))
    ch2.legend = None
    ch2.width, ch2.height = 18, 10
    ws4.add_chart(ch2, f"A{tot + 2}")
    autofit(ws4)

    # --- TAB 5: Literature_References ---
    ws5 = wb.create_sheet("Literature_References")
    banner(ws5, 4, "Published Literature & Software References", "Validation benchmarks and software stack")
    hdr_row(ws5, 4, ["Category", "Citation", "Key Benchmark / Role", "DOI"])
    for idx, r in enumerate([
        ("Excited-State Benchmark", "Schreiber et al., J. Chem. Phys. 128, 134110 (2008).", "Thiel TBE-1: S1=4.24, S2=4.77, T1=3.11, T2=4.18 eV.", "10.1063/1.2889385"),
        ("Excited-State Benchmark", "Silva-Junior et al., J. Chem. Phys. 133, 174318 (2010).", "Thiel TBE-2 basis-extrapolated CASPT2/CC3 reference.", "10.1063/1.3499598"),
        ("Experimental UV", "George & Morris, J. Mol. Spectrosc. 26, 67-71 (1968).", "Gas-phase UV: S1 ~ 4.00 eV, S2 ~ 4.45 eV.", "10.1016/0022-2852(68)90144-6"),
        ("Classical QC", "Sun et al., J. Chem. Phys. 153, 024109 (2020) [PySCF].", "B3LYP optimization, TD-DFT, RHF, FCIDUMP.", "10.1063/5.0006074"),
        ("Tensor Network", "Zhai & Chan, J. Chem. Phys. 154, 224116 (2021) [block2].", "Spin-adapted SU(2) DMRG baseline.", "10.1063/5.0050902"),
        ("Quantum Computing", "Javadi-Abhari et al., arXiv:2405.08810 (2024) [Qiskit].", "VQE (UCCSD), qEOM, Grover Search, QAE.", "10.48550/arXiv.2405.08810"),
    ], 5):
        ws5.row_dimensions[idx].height = 26
        for j, v in enumerate(r, 1):
            c = ws5.cell(idx, j, v)
            c.font = f_bold if j == 1 else f_reg
            c.fill = bg_zebra if idx % 2 == 0 else PatternFill(fill_type=None)
            c.alignment, c.border = al_l, b_cell
    autofit(ws5, min_w=18, max_w=55)

    wb.save(output_file)
    print(f"[Done] Saved {os.path.abspath(output_file)}")


if __name__ == "__main__":
    build_excel()