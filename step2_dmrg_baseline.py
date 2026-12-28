import numpy as np
from pyblock2.driver.core import DMRGDriver, SymmetryTypes

HA_TO_EV = 27.211386245988

def run_dmrg_states(fcidump_file, bond_dims, noises, n_sweeps=20, n_threads=4):
    print(f"\n================ {fcidump_file} ================")
    driver = DMRGDriver(
        scratch="./tmp_dmrg",
        symm_type=SymmetryTypes.SU2,
        n_threads=n_threads,
    )
    driver.read_fcidump(filename=fcidump_file, pg="c1")

    # 1. Singlet manifold (2S = 0): S0, S1, S2
    driver.initialize_system(
        n_sites=driver.n_sites,
        n_elec=driver.n_elec,
        spin=0,
    )
    mpo = driver.get_qc_mpo(h1e=driver.h1e, g2e=driver.g2e, ecore=driver.ecore, iprint=0)
    ket = driver.get_random_mps(tag="SINGLET", bond_dim=bond_dims[0], nroots=3)
    e_singlets = driver.dmrg(
        mpo,
        ket,
        n_sweeps=n_sweeps,
        bond_dims=bond_dims,
        noises=noises,
        thrds=[1e-10] * len(bond_dims),
        iprint=1,
    )

    # 2. Triplet manifold (2S = 2): T1, T2
    driver.initialize_system(
        n_sites=driver.n_sites,
        n_elec=driver.n_elec,
        spin=2,
    )
    mpo_t = driver.get_qc_mpo(h1e=driver.h1e, g2e=driver.g2e, ecore=driver.ecore, iprint=0)
    ket_t = driver.get_random_mps(tag="TRIPLET", bond_dim=bond_dims[0], nroots=2)
    e_triplets = driver.dmrg(
        mpo_t,
        ket_t,
        n_sweeps=n_sweeps,
        bond_dims=bond_dims,
        noises=noises,
        thrds=[1e-10] * len(bond_dims),
        iprint=1,
    )

    e_s0 = e_singlets[0]
    print(f"\n--- Summary for {fcidump_file} ---")
    print(f"S0 (Ground): {e_s0:.8f} Ha")
    for idx, e in enumerate(e_singlets[1:], start=1):
        print(f"S0 -> S{idx}:    {(e - e_s0) * HA_TO_EV:.4f} eV  (E = {e:.8f} Ha)")
    for idx, e in enumerate(e_triplets, start=1):
        print(f"S0 -> T{idx}:    {(e - e_s0) * HA_TO_EV:.4f} eV  (E = {e:.8f} Ha)")

    driver.finalize()

if __name__ == "__main__":
    # Exact/near-exact DMRG for CAS(4,4) (fast, < 5 seconds)
    run_dmrg_states(
        "naphthalene_cas4_4.fcidump",
        bond_dims=[100, 200],
        noises=[1e-4, 1e-5, 0.0],
        n_sweeps=15,
    )

    # Near-exact DMRG for full pi-space CAS(10,10) (~10-30 seconds on 4 threads)
    run_dmrg_states(
        "naphthalene_cas10_10.fcidump",
        bond_dims=[250, 500, 500],
        noises=[1e-4, 1e-5, 0.0],
        n_sweeps=20,
    )