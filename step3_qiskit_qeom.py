import numpy as np
from qiskit.primitives import StatevectorEstimator
from qiskit_algorithms import VQE, NumPyEigensolver
from qiskit_algorithms.optimizers import SLSQP
from qiskit_nature.second_q.formats.fcidump import FCIDump
from qiskit_nature.second_q.formats.fcidump_translator import fcidump_to_problem
from qiskit_nature.second_q.mappers import ParityMapper
from qiskit_nature.second_q.circuit.library import HartreeFock, UCCSD
from qiskit_nature.second_q.algorithms import GroundStateEigensolver, QEOM

HA_TO_EV = 27.211386245988

# 1. Load CAS(4,4) FCIDUMP
fcidump = FCIDump.from_file("naphthalene_cas4_4.fcidump")
problem = fcidump_to_problem(fcidump)

# 2. Map to 6 qubits using ParityMapper (2-qubit Z2 symmetry reduction)
mapper = ParityMapper(num_particles=problem.num_particles)
qubit_op = mapper.map(problem.hamiltonian.second_q_op())
print(f"Mapped CAS(4,4) to {qubit_op.num_qubits} qubits ({len(qubit_op)} Pauli terms)")

# 3. Exact Diagonalization sanity check (should match DMRG CAS(4,4) exactly)
np_solver = NumPyEigensolver(k=6)
exact_res = np_solver.compute_eigenvalues(qubit_op)
ecore = problem.nuclear_repulsion_energy
exact_energies = np.sort(np.real(exact_res.eigenvalues)) + ecore
print("\n--- Exact Qubit Hamiltonian Check (vs DMRG CAS(4,4)) ---")
print(f"Ground S0: {exact_energies[0]:.8f} Ha  (DMRG: -383.09505315 Ha)")
for i, e in enumerate(exact_energies[1:], start=1):
    print(f"Excited {i}: {(e - exact_energies[0]) * HA_TO_EV:.4f} eV  (E = {e:.8f} Ha)")

# 4. Hybrid VQE Ground State (UCCSD ansatz)
init_state = HartreeFock(
    num_spatial_orbitals=problem.num_spatial_orbitals,
    num_particles=problem.num_particles,
    qubit_mapper=mapper,
)
ansatz = UCCSD(
    num_spatial_orbitals=problem.num_spatial_orbitals,
    num_particles=problem.num_particles,
    qubit_mapper=mapper,
    initial_state=init_state,
)
print(f"\nUCCSD Ansatz: {ansatz.num_qubits} qubits, {ansatz.num_parameters} parameters")

estimator = StatevectorEstimator()
optimizer = SLSQP(maxiter=200)
vqe = VQE(estimator, ansatz, optimizer)
vqe.initial_point = np.zeros(ansatz.num_parameters)

gse = GroundStateEigensolver(mapper, vqe)
vqe_res = gse.solve(problem)
e_vqe_s0 = vqe_res.total_energies[0]
print(f"\nVQE Ground State S0: {e_vqe_s0:.8f} Ha")
print(f"VQE vs DMRG Error:   {(e_vqe_s0 - (-383.09505315)) * 1000:.4f} mHa")

# 5. qEOM Excited States (Singlets & Triplets)
qeom = QEOM(gse, estimator, excitations="sd")
qeom_res = qeom.solve(problem)

print("\n--- qEOM Excited States (CAS(4,4)) ---")
qeom_energies = qeom_res.total_energies
for i, e in enumerate(qeom_energies):
    if i == 0:
        print(f"State 0 (S0): {e:.8f} Ha")
    else:
        print(f"State {i}:      {(e - qeom_energies[0]) * HA_TO_EV:.4f} eV  (E = {e:.8f} Ha)")