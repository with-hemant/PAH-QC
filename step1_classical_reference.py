import numpy as np
from pyscf import gto, scf, dft, tddft, mcscf, symm
from pyscf.geomopt.geometric_solver import optimize
from pyscf.tools import fcidump

# 1. Planar D2h Naphthalene (in xy-plane, long axis = x, short axis = y)
# Approximate starting coordinates in Angstroms
naphthalene_xyz = """
C   0.000000   0.710000   0.000000
C   0.000000  -0.710000   0.000000
C   1.242000   1.404000   0.000000
C   1.242000  -1.404000   0.000000
C  -1.242000   1.404000   0.000000
C  -1.242000  -1.404000   0.000000
C   2.432000   0.708000   0.000000
C   2.432000  -0.708000   0.000000
C  -2.432000   0.708000   0.000000
C  -2.432000  -0.708000   0.000000
H   1.242000   2.492000   0.000000
H   1.242000  -2.492000   0.000000
H  -1.242000   2.492000   0.000000
H  -1.242000  -2.492000   0.000000
H   3.376000   1.245000   0.000000
H   3.376000  -1.245000   0.000000
H  -3.376000   1.245000   0.000000
H  -3.376000  -1.245000   0.000000
"""

mol = gto.M(atom=naphthalene_xyz, basis="def2-svp", symmetry="D2h", verbose=4)

# --- A. Classical Geometry Optimization (B3LYP) ---
mf_dft = dft.RKS(mol)
mf_dft.xc = "b3lyp"
mol_opt = optimize(mf_dft, maxsteps=50)
mol_opt.symmetry = "D2h"
mol_opt.build()

# Save optimized geometry for OpenMolcas / records
mol_opt.tofile("naphthalene_opt.xyz", format="xyz")

# --- B. TD-DFT Reference (S0 -> S1 and S0 -> T1) ---
mf_opt = dft.RKS(mol_opt)
mf_opt.xc = "b3lyp"
mf_opt.kernel()

td_singlet = tddft.TDDFT(mf_opt)
td_singlet.nstates = 4
td_singlet.singlet = True
td_singlet.kernel()
print("TD-DFT Singlet Excitations (eV):", td_singlet.e * 27.211386)

td_triplet = tddft.TDDFT(mf_opt)
td_triplet.nstates = 4
td_triplet.singlet = False
td_triplet.kernel()
print("TD-DFT Triplet Excitations (eV):", td_triplet.e * 27.211386)

# --- C. RHF & Automated Pi-Orbital Selection ---
mf_rhf = scf.RHF(mol_opt).run()

# In D2h (xy-plane), all p_z (pi) orbitals belong to B1u, B2g, B3g, Au
pi_irreps = {"B1u", "B2g", "B3g", "Au"}
orbsym = symm.label_orb_symm(mol_opt, mol_opt.irrep_name, mol_opt.symm_orb, mf_rhf.mo_coeff)

pi_indices = [i for i, irrep in enumerate(orbsym) if irrep in pi_irreps]
# Take the 5 highest occupied and 5 lowest virtual pi orbitals -> CAS(10,10)
nocc = mol_opt.nelectron // 2
occ_pi = [i for i in pi_indices if i < nocc][-5:]
vir_pi = [i for i in pi_indices if i >= nocc][:5]
cas10_list = occ_pi + vir_pi
cas4_list = occ_pi[-2:] + vir_pi[:2]  # HOMO-1, HOMO, LUMO, LUMO+1

print("CAS(10,10) 1-based MO indices:", [i + 1 for i in cas10_list])
print("CAS(4,4)   1-based MO indices:", [i + 1 for i in cas4_list])

# --- D. Export Active-Space Integrals (FCIDUMP) ---
def export_active_fcidump(mf, ncas, nelecas, mo_list, filename):
    mc = mcscf.CASCI(mf, ncas, nelecas)
    mo_sorted = mc.sort_mo([i + 1 for i in mo_list])  # 1-based indexing
    mc.mo_coeff = mo_sorted
    h1e, ecore = mc.get_h1eff()
    h2e = mc.get_h2eff()
    fcidump.from_integrals(
        filename, h1e, h2e, ncas, nelecas, nuc=ecore, ms=0
    )
    print(f"Exported {filename} (E_core = {ecore:.6f} Ha)")

export_active_fcidump(mf_rhf, 10, 10, cas10_list, "naphthalene_cas10_10.fcidump")
export_active_fcidump(mf_rhf, 4, 4, cas4_list, "naphthalene_cas4_4.fcidump")